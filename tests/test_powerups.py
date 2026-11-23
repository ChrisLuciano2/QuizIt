# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Power-ups in the live web game: pricing, rules, off-by-default, and the class switch."""
import threading
import unittest
from http.server import ThreadingHTTPServer

from quiz import bank, config, db, live, powerups
from quiz.game import FREEZE_SECONDS, score_for
from quiz.server import make_handler
from test_http import Client
from test_live import Base


def questions(n=3, wrong=3, seconds=15):
    return [{"id": 200 + i, "text": f"Q{i + 1}?", "correct": f"right{i}",
             "wrong": [f"wrong{i}{c}" for c in "abc"[:wrong]], "seconds": seconds}
            for i in range(n)]


class Game(Base):
    """A started game with power-ups on."""

    def start_game(self, names=("Ava", "Ben", "Cy"), n=3, wrong=3, on=True):
        host = live.host_new(powerups_on=on)
        tok = {nm: live.join(host["code"], nm)["player_token"] for nm in names}
        live.start_game(host["code"], host["host_token"], questions(n, wrong))
        self.host, self.tok, self.code = host, tok, host["code"]
        return host, tok

    def player(self, name):
        return self.lobby(self.code).players[self.tok[name]]

    def you(self, name):
        return live.player_state(self.code, self.tok[name])["you"]

    def pstate(self, name):
        return live.player_state(self.code, self.tok[name])

    def give(self, name, score):
        self.player(name)["score"] = score

    def answer(self, name, right=True, after=0.0):
        self.clock.advance(after)
        live.answer(self.code, self.tok[name], self.idx(self.code, right))

    def next(self):
        return live.next_question(self.code, self.host["host_token"])

    def correct_index(self):
        return self.idx(self.code, True)


class OffByDefaultTests(Game):
    def test_default_lobby_has_no_power_ups_and_the_engine_refuses(self):
        host = live.host_new()                                   # no class, no switch
        tok = live.join(host["code"], "Ava")["player_token"]
        live.start_game(host["code"], host["host_token"], questions())
        self.assertFalse(live.state(host["code"])["powerups"])
        self.assertIsNone(live.player_state(host["code"], tok)["you"]["shop"])
        self.lobby(host["code"]).players[tok]["score"] = 5000     # plenty of points
        for kind in config.POWERUP_BASE_PRICES:
            with self.assertRaises(live.LiveError) as cm:
                live.buy(host["code"], tok, kind)
            self.assertIn("turned off", str(cm.exception))
        self.assertEqual(self.lobby(host["code"]).players[tok]["score"], 5000)   # nothing charged

    def test_config_default_is_off(self):
        self.assertFalse(config.POWERUPS_DEFAULT)

    def test_snapshot_reports_the_setting(self):
        a, b = live.host_new(), live.host_new(powerups_on=True)
        by = {lb["code"]: lb["powerups"] for lb in live.snapshot_all()}
        self.assertEqual(by, {a["code"]: False, b["code"]: True})


class PricingTests(Game):
    def test_price_follows_rank_leader_pays_most(self):
        self.start_game()
        self.give("Ava", 1000); self.give("Ben", 500); self.give("Cy", 0)
        prices = {n: {k: v["price"] for k, v in self.you(n)["shop"].items()} for n in self.tok}
        for kind, base in config.POWERUP_BASE_PRICES.items():
            self.assertEqual(prices["Ava"][kind], powerups.price(kind, 0, 3))
            self.assertEqual(prices["Ben"][kind], powerups.price(kind, 1, 3))
            self.assertEqual(prices["Cy"][kind], powerups.price(kind, 2, 3))
            self.assertGreater(prices["Ava"][kind], prices["Ben"][kind])
            self.assertGreater(prices["Ben"][kind], prices["Cy"][kind])
        self.assertEqual(prices["Ava"]["fifty_fifty"], 230)       # 1.5 x 150, half-up to 10
        self.assertEqual(prices["Cy"]["fifty_fifty"], 90)         # 0.6 x 150

    def test_tied_players_share_the_better_rank(self):
        self.start_game()
        for n in self.tok:
            self.give(n, 400)
        shops = [self.you(n)["shop"]["time_freeze"]["price"] for n in self.tok]
        self.assertEqual(set(shops), {powerups.price("time_freeze", 0, 3)})

    def test_a_solo_player_pays_the_base_price(self):
        self.start_game(names=("Ava",))
        self.give("Ava", 1000)
        self.assertEqual(self.you("Ava")["shop"]["double_points"]["price"],
                         config.POWERUP_BASE_PRICES["double_points"])

    def test_buying_spends_score_and_it_costs_rank(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 1000); self.give("Ben", 950)
        price = self.you("Ava")["shop"]["double_points"]["price"]
        out = live.buy(self.code, self.tok["Ava"], "double_points")
        self.assertEqual((out["price"], out["score"], out["applies"]), (price, 1000 - price, "now"))
        self.assertEqual(self.player("Ava")["spent"], price)
        rows = live.state(self.code)["leaderboard"]
        self.assertEqual(rows[0]["name"], "Ben")                   # buying dropped Ava to second

    def test_not_enough_points_unknown_kind_and_repeat_purchases(self):
        self.start_game()
        self.give("Ava", 60)
        for kind in ("fifty_fifty", "time_freeze", "double_points"):
            with self.assertRaises(live.LiveError) as cm:
                live.buy(self.code, self.tok["Ava"], kind)
        self.assertIn("points", str(cm.exception))
        self.assertEqual(self.player("Ava")["score"], 60)
        with self.assertRaises(live.LiveError):
            live.buy(self.code, self.tok["Ava"], "invisibility")
        self.give("Ava", 5000)
        live.buy(self.code, self.tok["Ava"], "double_points")
        with self.assertRaises(live.LiveError) as cm:
            live.buy(self.code, self.tok["Ava"], "double_points")
        self.assertIn("already", str(cm.exception))
        self.assertEqual(self.you("Ava")["shop"]["double_points"]["reason"], "ready")

    def test_shop_marks_what_cannot_be_bought_and_why(self):
        self.start_game()
        self.give("Ava", 100)                       # leader: pays 230 / 150 / 380
        shop = self.you("Ava")["shop"]
        self.assertEqual({k: v["reason"] for k, v in shop.items()},
                         {"fifty_fifty": "points", "time_freeze": "points", "double_points": "points"})
        self.give("Ava", 150)                       # exactly the leader's time-freeze price
        shop = self.you("Ava")["shop"]
        self.assertIsNone(shop["time_freeze"]["reason"])
        self.assertEqual(shop["fifty_fifty"]["reason"], "points")


class BuyingWindowTests(Game):
    def test_only_while_playing(self):
        host = live.host_new(powerups_on=True)
        tok = live.join(host["code"], "Ava")["player_token"]
        with self.assertRaises(live.LiveError):
            live.buy(host["code"], tok, "double_points")
        live.start_game(host["code"], host["host_token"], questions(1))
        self.lobby(host["code"]).players[tok]["score"] = 3000
        live.buy(host["code"], tok, "double_points")                # fine during the question
        live.end_game(host["code"], host["host_token"])
        with self.assertRaises(live.LiveError):
            live.buy(host["code"], tok, "time_freeze")

    def test_not_after_answering_and_for_the_next_question_during_the_reveal(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        self.answer("Ava")
        with self.assertRaises(live.LiveError) as cm:
            live.buy(self.code, self.tok["Ava"], "double_points")
        self.assertIn("after the reveal", str(cm.exception))
        self.assertIsNone(self.you("Ava")["shop"])
        self.answer("Ben", right=False)                              # reveal starts by itself
        self.assertEqual(live.state(self.code)["phase"], "reveal")
        self.assertEqual(self.you("Ava")["shop"]["double_points"]["when"], "next")
        out = live.buy(self.code, self.tok["Ava"], "double_points")
        self.assertEqual(out["applies"], "next")

    def test_nothing_to_buy_for_after_the_last_question(self):
        self.start_game(n=1)
        self.give("Ava", 3000)
        self.answer("Ava"); self.answer("Ben"); self.answer("Cy")
        self.assertEqual(live.state(self.code)["phase"], "reveal")
        with self.assertRaises(live.LiveError) as cm:
            live.buy(self.code, self.tok["Ava"], "double_points")
        self.assertIn("last question", str(cm.exception))
        self.assertIsNone(self.you("Ava")["shop"])

    def test_power_ups_last_one_question(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "time_freeze")
        self.assertEqual(self.you("Ava")["active"], ["time_freeze"])
        self.answer("Ava"); self.answer("Ben")
        self.assertEqual(self.you("Ava")["active"], [])              # used up at the reveal
        self.assertEqual(self.you("Ava")["hidden"], [])

    def test_the_log_names_who_used_what(self):
        self.start_game()
        self.give("Ava", 3000); self.give("Ben", 3000)
        live.buy(self.code, self.tok["Ava"], "fifty_fifty")
        live.buy(self.code, self.tok["Ben"], "double_points")
        log = live.state(self.code)["question"]["powerups"]
        self.assertEqual(sorted((e["name"], e["kind"]) for e in log),
                         [("Ava", "fifty_fifty"), ("Ben", "double_points")])


class FiftyFiftyTests(Game):
    def test_hides_two_wrong_answers_and_never_the_right_one(self):
        for _ in range(25):                                         # shuffled every time
            live._lobbies.clear()
            self.start_game(names=("Ava", "Ben"))
            self.give("Ava", 3000)
            live.buy(self.code, self.tok["Ava"], "fifty_fifty")
            you = self.you("Ava")
            right = self.correct_index()
            self.assertEqual(len(you["hidden"]), 2)
            self.assertNotIn(right, you["hidden"])
            self.assertEqual(self.you("Ben")["hidden"], [])         # only the buyer
            self.assertEqual(len(live.state(self.code)["question"]["choices"]), 4)  # others see all

    def test_a_hidden_answer_cannot_be_picked_but_the_right_one_can(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "fifty_fifty")
        hidden = self.you("Ava")["hidden"][0]
        with self.assertRaises(live.LiveError) as cm:
            live.answer(self.code, self.tok["Ava"], hidden)
        self.assertIn("50/50", str(cm.exception))
        self.assertNotIn(self.tok["Ava"], self.lobby(self.code).answered)   # not locked in
        live.answer(self.code, self.tok["Ava"], self.correct_index())

    def test_three_choices_leave_two_and_two_choices_are_refused_without_charging(self):
        self.start_game(names=("Ava", "Ben"), wrong=2)
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "fifty_fifty")
        self.assertEqual(len(self.you("Ava")["hidden"]), 1)
        live._lobbies.clear()
        self.start_game(names=("Ava", "Ben"), wrong=1)
        self.give("Ava", 3000)
        with self.assertRaises(live.LiveError) as cm:
            live.buy(self.code, self.tok["Ava"], "fifty_fifty")
        self.assertIn("two choices", str(cm.exception))
        self.assertEqual(self.player("Ava")["score"], 3000)
        self.assertEqual(self.you("Ava")["shop"]["fifty_fifty"]["reason"], "two_choices")

    def test_bought_in_the_reveal_it_applies_to_the_next_question(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        self.answer("Ava"); self.answer("Ben")
        live.buy(self.code, self.tok["Ava"], "fifty_fifty")          # during the reveal
        self.assertEqual(self.you("Ava")["hidden"], [])              # not on the old question
        self.next()                                                  # question 2 begins
        you = self.you("Ava")
        self.assertEqual(len(you["hidden"]), 2)
        self.assertNotIn(self.correct_index(), you["hidden"])
        self.assertEqual(self.you("Ben")["hidden"], [])

    def test_the_reveal_back_to_all_four_choices(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "fifty_fifty")
        self.answer("Ava"); self.answer("Ben")
        self.assertEqual(self.you("Ava")["hidden"], [])
        self.assertEqual(len(live.state(self.code)["question"]["counts"]), 4)


class TimeFreezeTests(Game):
    def test_adds_five_seconds_for_the_buyer_only(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        self.assertEqual(self.pstate("Ava")["question"]["seconds"], 15)
        live.buy(self.code, self.tok["Ava"], "time_freeze")
        self.assertEqual(self.pstate("Ava")["question"]["seconds"], 15 + FREEZE_SECONDS)
        self.assertEqual(self.pstate("Ben")["question"]["seconds"], 15)            # Ben's own clock
        self.assertEqual(live.state(self.code)["question"]["seconds"], 15 + FREEZE_SECONDS)   # host waits

    def test_the_game_waits_for_the_frozen_player(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "time_freeze")
        self.clock.advance(15 + config.ANSWER_GRACE + 2)               # past the normal deadline
        self.assertEqual(live.state(self.code)["phase"], "question")
        self.clock.advance(5)
        self.assertEqual(live.state(self.code)["phase"], "reveal")

    def test_frozen_answer_is_on_time_and_scores_by_the_longer_clock(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000); self.give("Ben", 3000)
        live.buy(self.code, self.tok["Ava"], "time_freeze")
        a0, b0 = self.player("Ava")["score"], self.player("Ben")["score"]
        self.clock.advance(17)                                          # 2 s after Ben's timer
        live.answer(self.code, self.tok["Ava"], self.correct_index())
        live.answer(self.code, self.tok["Ben"], self.correct_index())
        self.assertEqual(self.player("Ava")["score"] - a0, score_for(15 + FREEZE_SECONDS, 17))
        self.assertGreater(self.player("Ava")["score"] - a0, 0)
        self.assertEqual(self.player("Ben")["score"] - b0, 0)           # late for Ben, no points
        self.assertTrue(self.player("Ben")["last"]["late"])
        self.assertFalse(self.player("Ava")["last"]["late"])

    def test_bought_in_the_reveal_it_starts_with_the_next_question(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        self.answer("Ava"); self.answer("Ben")
        live.buy(self.code, self.tok["Ava"], "time_freeze")
        self.assertEqual(live.state(self.code)["question"].get("seconds"), 15)  # nothing yet
        self.next()
        self.assertEqual(live.state(self.code)["question"]["seconds"], 15 + FREEZE_SECONDS)
        self.assertEqual(self.pstate("Ava")["question"]["seconds"], 15 + FREEZE_SECONDS)
        self.assertEqual(self.pstate("Ben")["question"]["seconds"], 15)


class DoublePointsTests(Game):
    def test_doubles_the_next_right_answer_once(self):
        self.start_game(names=("Ava", "Ben"), n=3)
        self.give("Ava", 3000); self.give("Ben", 3000)
        live.buy(self.code, self.tok["Ava"], "double_points")
        a0, b0 = self.player("Ava")["score"], self.player("Ben")["score"]
        self.clock.advance(3)
        live.answer(self.code, self.tok["Ava"], self.correct_index())
        live.answer(self.code, self.tok["Ben"], self.correct_index())
        self.assertEqual(self.player("Ava")["score"] - a0, 2 * score_for(15, 3))
        self.assertEqual(self.player("Ben")["score"] - b0, score_for(15, 3))
        self.assertTrue(self.player("Ava")["last"]["doubled"])
        self.assertFalse(self.player("Ben")["last"]["doubled"])
        # next question: no longer doubled
        self.next()
        a1 = self.player("Ava")["score"]
        self.clock.advance(3)
        live.answer(self.code, self.tok["Ava"], self.correct_index())
        self.assertEqual(self.player("Ava")["score"] - a1, score_for(15, 3))

    def test_a_wrong_answer_wastes_it_with_no_refund(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "double_points")
        after_buy = self.player("Ava")["score"]
        self.answer("Ava", right=False); self.answer("Ben")
        self.assertEqual(self.player("Ava")["score"], after_buy)
        self.assertEqual(self.you("Ava")["active"], [])

    def test_a_late_right_answer_scores_nothing_even_doubled(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "double_points")
        before = self.player("Ava")["score"]
        self.clock.advance(15.5)
        live.answer(self.code, self.tok["Ava"], self.correct_index())
        self.assertEqual(self.player("Ava")["score"], before)

    def test_bought_in_the_reveal_it_doubles_the_next_question(self):
        self.start_game(names=("Ava", "Ben"))
        self.give("Ava", 3000)
        self.answer("Ava", right=False); self.answer("Ben", right=False)
        live.buy(self.code, self.tok["Ava"], "double_points")
        self.next()
        before = self.player("Ava")["score"]
        self.clock.advance(2)
        live.answer(self.code, self.tok["Ava"], self.correct_index())
        self.assertEqual(self.player("Ava")["score"] - before, 2 * score_for(15, 2))

    def test_spending_shows_up_in_the_final_saved_scores(self):
        seen = []
        self.start_game(names=("Ava", "Ben"), n=1)
        self.give("Ava", 3000)
        live.buy(self.code, self.tok["Ava"], "double_points")
        self.answer("Ava"); self.answer("Ben")
        res = live.next_question(self.code, self.host["host_token"], finisher=seen.append)
        ava = next(r for r in res["results"] if r["name"] == "Ava")
        saved = next(r for r in seen[0]["rows"] if r["name"] == "Ava")
        self.assertEqual(ava["score"], saved["score"])


class ClassSwitchOverHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(":memory:")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.conn))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.first = cls.signup("first_x", "student")
        cls.teacher = cls.signup("teach_x", "teacher")
        cls.rival = cls.signup("teach_y", "teacher")
        cls.kid = cls.signup("kid_x", "student")
        cls.guest = Client(cls.port)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    @classmethod
    def signup(cls, name, role):
        c = Client(cls.port)
        assert c.call("POST", "/api/register", {"name": name, "password": "secret1", "role": role})[0] == 200
        return c

    def setUp(self):
        live._lobbies.clear()

    def class_game(self, on):
        st, made = self.teacher.call("POST", "/api/classes", {"name": "Pow"})
        cid, code = made["class"]["id"], made["class"]["code"]
        self.kid.call("POST", "/api/classes/join", {"code": code})
        if on:
            self.assertEqual(self.teacher.call("POST", "/api/classes/powerups",
                                               {"id": cid, "enabled": True})[0], 200)
        st, host = self.teacher.call("POST", "/api/live/host", {"class_id": cid})
        self.assertEqual(st, 200)
        return cid, host

    def play_first_question(self, host, who=None):
        """kid (logged in) and a guest join, start, both answer the first question right."""
        lobby, ht = host["code"], host["host_token"]
        st, j1 = self.kid.call("POST", "/api/live/join", {"code": lobby, "name": "Kid"})
        st, j2 = self.guest.call("POST", "/api/live/join", {"code": lobby, "name": "Gus"})
        self.teacher.call("POST", "/api/live/start", {"code": lobby, "host_token": ht})
        state = self.guest.call("GET", f"/api/live/state?code={lobby}")[1]
        correct = {q["text"]: q["correct"] for q in bank.list_all(self.conn)}[state["question"]["text"]]
        return lobby, ht, j1["player_token"], j2["player_token"], state["question"]["choices"].index(correct)

    def test_new_classes_start_with_power_ups_off_and_buying_is_refused(self):
        cid, host = self.class_game(on=False)
        self.assertFalse(host["class"]["powerups"])
        lobby, ht, kt, gt, right = self.play_first_question(host)
        self.assertFalse(self.guest.call("GET", f"/api/live/state?code={lobby}")[1]["powerups"])
        st, err = self.kid.call("POST", "/api/live/buy", {"code": lobby, "player_token": kt,
                                                         "kind": "double_points"})
        self.assertEqual(st, 400)
        self.assertIn("turned off", err["error"])
        st, me = self.kid.call("POST", "/api/live/me", {"code": lobby, "player_token": kt})
        self.assertIsNone(me["you"]["shop"])

    def test_the_teacher_switch_turns_them_on_for_that_class_only(self):
        cid, host = self.class_game(on=True)
        self.assertTrue(host["class"]["powerups"])
        lobby, ht, kt, gt, right = self.play_first_question(host)
        self.assertTrue(self.guest.call("GET", f"/api/live/state?code={lobby}")[1]["powerups"])
        # a guest game hosted at the same time still has them off
        st, gh = self.guest.call("POST", "/api/live/host", {})
        self.assertFalse(self.guest.call("GET", f"/api/live/state?code={gh['code']}")[1]["powerups"])
        # only the class's own teacher can flip the switch
        cid2 = self.teacher.call("GET", "/api/classes")[1]["classes"][0]["id"]
        self.assertEqual(self.rival.call("POST", "/api/classes/powerups",
                                         {"id": cid2, "enabled": False})[0], 400)

    def test_full_purchase_flow_over_http(self):
        cid, host = self.class_game(on=True)
        lobby, ht, kt, gt, right = self.play_first_question(host)
        # both answer question 1 right; the kid is faster and leads
        self.assertEqual(self.kid.call("POST", "/api/live/answer",
                                       {"code": lobby, "player_token": kt, "choice": right})[0], 200)
        self.assertEqual(self.guest.call("POST", "/api/live/answer",
                                         {"code": lobby, "player_token": gt, "choice": right})[0], 200)
        st, me = self.kid.call("POST", "/api/live/me", {"code": lobby, "player_token": kt})
        self.assertEqual(me["phase"], "reveal")
        shop = me["you"]["shop"]
        self.assertEqual(set(shop), set(config.POWERUP_BASE_PRICES))
        self.assertTrue(all(v["when"] == "next" for v in shop.values()))
        before = me["you"]["score"]
        st, bought = self.kid.call("POST", "/api/live/buy", {"code": lobby, "player_token": kt,
                                                            "kind": "double_points"})
        self.assertEqual(st, 200, bought)
        self.assertEqual((bought["applies"], bought["score"]), ("next", before - bought["price"]))
        st, me = self.kid.call("POST", "/api/live/me", {"code": lobby, "player_token": kt})
        self.assertEqual(me["you"]["active"], ["double_points"])
        self.assertEqual(me["you"]["shop"]["double_points"]["reason"], "ready")
        # bad requests
        for body in ({"kind": "nope"}, {"kind": None}, {"kind": "double_points"}):
            self.assertEqual(self.kid.call("POST", "/api/live/buy",
                                           {"code": lobby, "player_token": kt, **body})[0], 400)
        self.assertEqual(self.kid.call("POST", "/api/live/buy", {
            "code": lobby, "player_token": "forged", "kind": "double_points"})[0], 400)
        # the host moves on; the doubled question shows up in the host's log
        self.teacher.call("POST", "/api/live/next", {"code": lobby, "host_token": ht})
        st, state = self.guest.call("GET", f"/api/live/state?code={lobby}")
        self.assertEqual([(e["name"], e["kind"]) for e in state["question"]["powerups"]],
                         [("Kid", "double_points")])


if __name__ == "__main__":
    unittest.main()
