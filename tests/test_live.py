# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""The live game engine: lobbies, phases, scoring, ranking, awards, multiplayer."""
import unittest
from unittest import mock

from quiz import config, live
from quiz.game import score_for


class Clock:
    """Controllable time.time() so scores and timers are exact."""

    def __init__(self, start=10_000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def bank_questions(n=2, seconds=15):
    out = []
    for i in range(n):
        out.append({"id": 100 + i, "text": f"Q{i + 1}?", "correct": f"right{i}",
                    "wrong": [f"wrong{i}a", f"wrong{i}b"], "seconds": seconds})
    return out


class Base(unittest.TestCase):
    def setUp(self):
        live._lobbies.clear()
        self.clock = Clock()
        patcher = mock.patch.object(live.time, "time", self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def lobby(self, code):
        return live._lobbies[code]

    def idx(self, code, right=True):
        """Index of the right (or a wrong) choice of the current question."""
        lb = self.lobby(code)
        q = lb.questions[lb.q_index]
        for i, c in enumerate(q["choices"]):
            if (c == q["correct"]) == right:
                return i

    def start(self, names=("Ava", "Ben"), n=2, **kw):
        host = live.host_new(**kw)
        tokens = {}
        for name in names:
            tokens[name] = live.join(host["code"], name)["player_token"]
        live.start_game(host["code"], host["host_token"], bank_questions(n))
        return host, tokens


class LobbyTests(Base):
    def test_host_then_join_appears_in_state(self):
        host = live.host_new()
        self.assertRegex(host["code"], r"^[A-Z0-9]{6}$")
        p1 = live.join(host["code"], "Sam")
        p2 = live.join(host["code"].lower(), " Jules ")  # case/space insensitive
        st = live.state(host["code"])
        self.assertEqual(st["status"], "lobby")
        self.assertEqual(sorted(p["name"] for p in st["players"]), ["Jules", "Sam"])
        self.assertNotEqual(p1["player_token"], p2["player_token"])

    def test_wrong_or_missing_code_is_rejected(self):
        live.host_new()
        for bad in ("ZZZZZZ", None, ""):
            with self.assertRaises(live.LiveError):
                live.state(bad)
        with self.assertRaises(live.LiveError):
            live.join("ZZZZZZ", "Sam")
        with self.assertRaises(live.LiveError):
            live.join(None, "")

    def test_duplicate_name_in_same_lobby_rejected(self):
        host = live.host_new()
        live.join(host["code"], "Sam")
        with self.assertRaises(live.LiveError):
            live.join(host["code"], "sam")

    def test_many_lobbies_run_at_once_and_stay_separate(self):
        a, b = live.host_new(), live.host_new()
        self.assertNotEqual(a["code"], b["code"])
        live.join(a["code"], "Sam")
        live.join(b["code"], "Jules")
        live.join(b["code"], "Kai")
        self.assertEqual([p["name"] for p in live.state(a["code"])["players"]], ["Sam"])
        self.assertEqual(len(live.state(b["code"])["players"]), 2)
        live.start_game(b["code"], b["host_token"], bank_questions())
        self.assertEqual(live.state(a["code"])["status"], "lobby")     # untouched
        self.assertEqual(live.state(b["code"])["status"], "playing")
        self.assertEqual(len(live.snapshot_all()), 2)

    def test_a_player_token_only_works_in_its_own_lobby(self):
        a, b = live.host_new(), live.host_new()
        tok = live.join(a["code"], "Sam")["player_token"]
        with self.assertRaises(live.LiveError):
            live.set_avatar(b["code"], tok, "cap")

    def test_lobby_cap_and_pruning(self):
        with mock.patch.object(config, "MAX_LOBBIES", 2):
            first = live.host_new()
            live.host_new()
            with self.assertRaises(live.LiveError):
                live.host_new()
            self.lobby(first["code"]).created -= config.LOBBY_LIFETIME + 1   # expired
            third = live.host_new()                      # expired one is pruned
            self.assertIn(third["code"], live._lobbies)
            self.assertNotIn(first["code"], live._lobbies)

    def test_expired_lobby_cannot_be_joined(self):
        host = live.host_new()
        self.lobby(host["code"]).created -= config.LOBBY_LIFETIME + 1
        with self.assertRaises(live.LiveError):
            live.join(host["code"], "Late")

    def test_player_cap(self):
        host = live.host_new()
        with mock.patch.object(config, "MAX_PLAYERS", 2):
            live.join(host["code"], "A1")
            live.join(host["code"], "B2")
            with self.assertRaises(live.LiveError):
                live.join(host["code"], "C3")

    def test_avatar_pick_requires_a_real_outfit_and_membership(self):
        host = live.host_new()
        p = live.join(host["code"], "Sam")
        live.set_avatar(host["code"], p["player_token"], "cap")
        self.assertEqual(live.state(host["code"])["players"][0]["outfit"], "cap")
        with self.assertRaises(live.LiveError):
            live.set_avatar(host["code"], p["player_token"], "nope")
        with self.assertRaises(live.LiveError):
            live.set_avatar(host["code"], "not-a-token", "cap")

    def test_host_can_remove_a_player_only_before_the_game_starts(self):
        host = live.host_new()
        live.join(host["code"], "Sam")
        live.join(host["code"], "Jules")
        with self.assertRaises(live.LiveError):
            live.kick(host["code"], "wrong-token", "Sam")
        live.kick(host["code"], host["host_token"], "sam")
        self.assertEqual([p["name"] for p in live.state(host["code"])["players"]], ["Jules"])
        with self.assertRaises(live.LiveError):
            live.kick(host["code"], host["host_token"], "Nobody")
        live.start_game(host["code"], host["host_token"], bank_questions())
        with self.assertRaises(live.LiveError):
            live.kick(host["code"], host["host_token"], "Jules")

    def test_no_joining_after_start_but_a_logged_in_player_can_return(self):
        host = live.host_new()
        first = live.join(host["code"], "Ava", user_id=7)
        live.start_game(host["code"], host["host_token"], bank_questions())
        with self.assertRaises(live.LiveError):
            live.join(host["code"], "Late")
        back = live.join(host["code"], "whatever", user_id=7)       # refresh / new tab
        self.assertEqual(back["player_token"], first["player_token"])
        self.assertTrue(back["rejoined"])

    def test_only_the_host_controls_the_game(self):
        host = live.host_new()
        live.join(host["code"], "Sam")
        for call in (lambda: live.start_game(host["code"], "bad", bank_questions()),
                     lambda: live.end_game(host["code"], "bad"),
                     lambda: live.next_question(host["code"], "bad"),
                     lambda: live.delete_game(host["code"], "bad")):
            with self.assertRaises(live.LiveError):
                call()

    def test_start_needs_a_player_and_questions(self):
        host = live.host_new()
        with self.assertRaises(live.LiveError):
            live.start_game(host["code"], host["host_token"], bank_questions())
        live.join(host["code"], "Ava")
        with self.assertRaises(live.LiveError):
            live.start_game(host["code"], host["host_token"], [])

    def test_shuffle_and_limit(self):
        host = live.host_new()
        live.join(host["code"], "Ava")
        live.start_game(host["code"], host["host_token"], bank_questions(6), shuffle=True,
                        limit=3)
        self.assertEqual(live.state(host["code"])["question"]["total"], 3)
        host2 = live.host_new()
        live.join(host2["code"], "Ava")
        with self.assertRaises(live.LiveError):
            live.start_game(host2["code"], host2["host_token"], bank_questions(), limit=0)

    def test_delete_removes_only_that_lobby(self):
        a, b = live.host_new(), live.host_new()
        live.delete_game(a["code"], a["host_token"])
        with self.assertRaises(live.LiveError):
            live.state(a["code"])
        self.assertEqual(live.state(b["code"])["status"], "lobby")

    def test_local_ip_returns_something_ipv4_shaped(self):
        self.assertRegex(live.local_ip(), r"^\d{1,3}(\.\d{1,3}){3}$")


class PhaseTests(Base):
    def test_question_hides_the_answer_then_reveal_shows_it(self):
        host, tok = self.start()
        st = live.state(host["code"])
        self.assertEqual((st["status"], st["phase"]), ("playing", "question"))
        self.assertNotIn("correct", repr(st["question"]))
        self.assertNotIn("correct_index", st["question"])
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        live.next_question(host["code"], host["host_token"])        # host: show answer
        st = live.state(host["code"])
        self.assertEqual(st["phase"], "reveal")
        q = st["question"]
        self.assertEqual(q["correct"], "right0")
        self.assertEqual(q["choices"][q["correct_index"]], "right0")
        self.assertEqual(sum(q["counts"]), 1)

    def test_everyone_answering_reveals_on_its_own(self):
        host, tok = self.start()
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        self.assertEqual(live.state(host["code"])["phase"], "question")
        live.answer(host["code"], tok["Ben"], self.idx(host["code"], right=False))
        self.assertEqual(live.state(host["code"])["phase"], "reveal")

    def test_timer_running_out_reveals_on_its_own(self):
        host, tok = self.start()
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        self.clock.advance(15 + config.ANSWER_GRACE + 0.1)
        st = live.state(host["code"])
        self.assertEqual(st["phase"], "reveal")
        self.assertEqual(st["question"]["counts"].count(1), 1)      # Ben never answered

    def test_answers_are_closed_after_the_reveal(self):
        host, tok = self.start()
        live.next_question(host["code"], host["host_token"])
        with self.assertRaises(live.LiveError):
            live.answer(host["code"], tok["Ava"], 0)

    def test_one_answer_per_question_and_choice_must_exist(self):
        host, tok = self.start(names=("Ava", "Ben", "Cy"))
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        with self.assertRaises(live.LiveError):
            live.answer(host["code"], tok["Ava"], 0)
        for bad in (3, -1, True, "0", None):
            with self.assertRaises(live.LiveError):
                live.answer(host["code"], tok["Ben"], bad)

    def test_a_right_answer_just_after_the_timer_is_late_and_scores_zero(self):
        host, tok = self.start()
        self.clock.advance(15.5)                                    # inside the grace second
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        self.assertEqual(live.player_state(host["code"], tok["Ava"])["you"]["score"], 0)
        self.assertEqual(self.lobby(host["code"]).players[tok["Ava"]]["correct"], 1)

    def test_host_button_walks_question_reveal_next_and_end(self):
        host, tok = self.start(n=2)
        seen = []
        for _ in range(4):
            st = live.next_question(host["code"], host["host_token"])
            seen.append((st["status"], st["phase"],
                         st["question"]["index"] if st["question"] else None))
        self.assertEqual(seen, [("playing", "reveal", 0), ("playing", "question", 1),
                                ("playing", "reveal", 1), ("ended", None, None)])
        with self.assertRaises(live.LiveError):
            live.next_question(host["code"], host["host_token"])

    def test_scores_follow_the_speed_formula(self):
        host, tok = self.start()
        self.clock.advance(4)
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        self.assertEqual(live.player_state(host["code"], tok["Ava"])["you"]["score"],
                         score_for(15, 4))


class RankingTests(Base):
    def test_standard_competition_ranking_for_ties(self):
        host, tok = self.start(names=("Ava", "Ben", "Cy", "Di"), n=1)
        self.clock.advance(3)
        for who in ("Ava", "Ben"):                                  # same time, same score
            live.answer(host["code"], tok[who], self.idx(host["code"]))
        self.clock.advance(3)
        live.answer(host["code"], tok["Cy"], self.idx(host["code"]))
        live.answer(host["code"], tok["Di"], self.idx(host["code"], right=False))
        rows = live.state(host["code"])["leaderboard"]
        self.assertEqual([(r["name"], r["rank"]) for r in rows],
                         [("Ava", 1), ("Ben", 1), ("Cy", 3), ("Di", 4)])

    def test_leaderboard_shows_how_far_players_moved(self):
        host, tok = self.start(names=("Ava", "Ben"), n=2)
        self.clock.advance(2)
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))      # Ava leads
        live.answer(host["code"], tok["Ben"], self.idx(host["code"], right=False))
        live.next_question(host["code"], host["host_token"])               # question 2
        self.clock.advance(1)
        live.answer(host["code"], tok["Ben"], self.idx(host["code"]))      # Ben, faster
        live.answer(host["code"], tok["Ava"], self.idx(host["code"], right=False))
        lb = {r["name"]: r for r in live.state(host["code"])["leaderboard"]}
        self.assertEqual((lb["Ben"]["rank"], lb["Ben"]["delta"]), (1, 1))     # up one
        self.assertEqual((lb["Ava"]["rank"], lb["Ava"]["delta"]), (2, -1))    # down one
        you = live.player_state(host["code"], tok["Ben"])["you"]
        self.assertEqual((you["rank"], you["of"], you["moved"]), (1, 2, 1))

    def test_final_results_carry_stats_and_never_leak_tokens(self):
        host, tok = self.start(n=1)
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        live.answer(host["code"], tok["Ben"], self.idx(host["code"], right=False))
        res = live.next_question(host["code"], host["host_token"])   # all answered: the
        self.assertEqual(res["status"], "ended")                      # reveal is already up
        first, second = res["results"]
        self.assertEqual((first["name"], first["rank"], first["correct"]), ("Ava", 1, 1))
        self.assertEqual((second["name"], second["correct"], second["accuracy"]),
                         ("Ben", 0, 0.0))
        self.assertNotIn("token", repr(res))
        self.assertNotIn("user_id", repr(res))


class AwardTests(Base):
    def setUp(self):
        super().setUp()
        self.host, self.tok = self.start(names=("Ava", "Ben", "Cy"), n=4)

    def play(self, plan):
        """plan: per question, {name: (elapsed seconds, right?)}."""
        code = self.host["code"]
        for qi, answers in enumerate(plan):
            start = self.clock.now
            for name, (elapsed, right) in sorted(answers.items(), key=lambda kv: kv[1][0]):
                self.clock.now = start + elapsed
                live.answer(code, self.tok[name], self.idx(code, right))
            self.clock.now = start + 20          # everything is revealed by now
            live.next_question(code, self.host["host_token"])   # (reveal or next)
            if live.state(code)["phase"] == "reveal":
                live.next_question(code, self.host["host_token"])

    def test_mvp_sharpshooter_speedster_and_streak_go_to_the_right_players(self):
        # Ava: 4 right at 4s.  Ben: 3 right at 1s then wrong.  Cy: 2 right at 2s then wrong.
        self.play([{"Ava": (4, True), "Ben": (1, True), "Cy": (2, True)},
                   {"Ava": (4, True), "Ben": (1, True), "Cy": (2, True)},
                   {"Ava": (4, True), "Ben": (1, True), "Cy": (2, False)},
                   {"Ava": (4, True), "Ben": (1, False), "Cy": (2, False)}])
        res = live.state(self.host["code"])
        self.assertEqual(res["status"], "ended")
        won = {a["key"]: a["name"] for a in res["awards"]}
        self.assertEqual(won, {"mvp": "Ava", "sharpshooter": "Ava",
                               "speedster": "Ben", "streak": "Ava"})
        titles = {a["key"]: a["title"] for a in res["awards"]}
        self.assertEqual(titles["mvp"], "MVP")
        by = {r["name"]: r for r in res["results"]}
        self.assertEqual(sorted(by["Ava"]["awards"]), ["mvp", "sharpshooter", "streak"])
        self.assertEqual(by["Ben"]["awards"], ["speedster"])
        self.assertEqual(by["Cy"]["awards"], [])
        self.assertEqual(by["Ava"]["best_streak"], 4)
        self.assertEqual(by["Ben"]["avg_correct_seconds"], 1.0)

    def test_a_missed_question_breaks_the_streak(self):
        self.play([{"Ava": (2, True), "Ben": (2, True), "Cy": (2, True)},
                   {"Ava": (2, True), "Ben": (2, True), "Cy": (2, True)},
                   {"Ben": (2, True), "Cy": (2, True)},                  # Ava skips
                   {"Ava": (2, True), "Ben": (2, True), "Cy": (2, True)}])
        by = {r["name"]: r for r in live.state(self.host["code"])["results"]}
        self.assertEqual(by["Ava"]["best_streak"], 2)
        self.assertEqual(by["Ben"]["best_streak"], 4)


class AwardRulesTests(unittest.TestCase):
    def row(self, name, score, answered, correct, streak, avg):
        return {"name": name, "score": score, "answered": answered, "correct": correct,
                "accuracy": round(correct / answered, 4) if answered else None,
                "best_streak": streak, "avg_correct_seconds": avg}

    def test_nothing_is_awarded_for_a_zero_score(self):
        self.assertEqual(live.awards([self.row("A", 0, 3, 0, 0, None)]), [])
        self.assertEqual(live.awards([]), [])

    def test_a_solo_player_only_gets_mvp(self):
        got = live.awards([self.row("A", 900, 3, 3, 3, 2.0)])
        self.assertEqual([a["key"] for a in got], ["mvp"])

    def test_accuracy_and_speed_need_a_minimum_of_answers(self):
        rows = [self.row("A", 900, 2, 2, 2, 1.0), self.row("B", 800, 2, 1, 1, 3.0)]
        keys = [a["key"] for a in live.awards(rows)]
        self.assertEqual(keys, ["mvp", "speedster"])      # 2 answers < 3 for sharpshooter

    def test_award_titles_are_attached(self):
        got = live.awards([self.row("A", 900, 3, 3, 3, 2.0), self.row("B", 100, 3, 1, 1, 9.0)])
        self.assertTrue(all(a["title"] for a in got))


class FinisherTests(Base):
    def finish(self, finisher):
        host, tok = self.start(n=1)
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        live.answer(host["code"], tok["Ben"], self.idx(host["code"], right=False))
        live.next_question(host["code"], host["host_token"], finisher=finisher)
        return host

    def test_finisher_runs_once_with_the_final_standings(self):
        seen = []
        host = self.finish(seen.append)
        self.assertEqual(len(seen), 1)
        s = seen[0]
        self.assertEqual((s["players"], s["question_count"], s["class_id"]), (2, 1, None))
        self.assertEqual([r["name"] for r in s["rows"]], ["Ava", "Ben"])
        self.assertIn("mvp", s["rows"][0]["awards"])
        live.end_game(host["code"], host["host_token"], finisher=seen.append)   # already over
        self.assertEqual(len(seen), 1)

    def test_a_failing_finisher_never_breaks_the_game(self):
        def boom(_):
            raise RuntimeError("disk full")
        host = self.finish(boom)
        self.assertEqual(live.state(host["code"])["status"], "ended")

    def test_a_lobby_that_never_played_saves_nothing(self):
        seen = []
        host = live.host_new()
        live.join(host["code"], "Ava")
        live.end_game(host["code"], host["host_token"], finisher=seen.append)
        self.assertEqual(seen, [])

    def test_ending_early_saves_the_scores_so_far(self):
        seen = []
        host, tok = self.start(n=3)
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        live.end_game(host["code"], host["host_token"], finisher=seen.append)
        self.assertEqual(len(seen), 1)
        self.assertGreater(seen[0]["rows"][0]["score"], 0)

    def test_admin_can_end_any_lobby_without_the_host_token(self):
        seen = []
        host, tok = self.start()
        live.force_end(host["code"], seen.append)
        self.assertEqual(live.state(host["code"])["status"], "ended")
        self.assertEqual(len(seen), 1)
        live.force_delete(host["code"])
        with self.assertRaises(live.LiveError):
            live.state(host["code"])

    def test_ending_without_play_gives_real_zero_scores_and_demo_only_if_asked(self):
        host = live.host_new()
        live.join(host["code"], "Sam")
        res = live.end_game(host["code"], host["host_token"])
        self.assertEqual(res["results"][0]["score"], 0)
        host = live.host_new()
        live.join(host["code"], "Sam")
        res = live.end_game(host["code"], host["host_token"], demo_scores=True)
        self.assertTrue(400 <= res["results"][0]["score"] <= 1000)


class PlayerStateTests(Base):
    def test_a_player_sees_their_result_only_after_the_reveal(self):
        host, tok = self.start(names=("Ava", "Ben", "Cy"))
        live.answer(host["code"], tok["Ava"], self.idx(host["code"]))
        me = live.player_state(host["code"], tok["Ava"])
        self.assertTrue(me["you"]["answered"])
        self.assertIsNone(me["you"]["result"])             # not yet: the round is still open
        live.next_question(host["code"], host["host_token"])
        me = live.player_state(host["code"], tok["Ava"])["you"]
        self.assertTrue(me["result"]["right"])
        self.assertGreater(me["result"]["earned"], 0)
        slow = live.player_state(host["code"], tok["Ben"])["you"]
        self.assertFalse(slow["result"]["answered"])       # never answered
        self.assertEqual(slow["streak"], 0)

    def test_unknown_player_is_refused(self):
        host, _ = self.start()
        with self.assertRaises(live.LiveError):
            live.player_state(host["code"], "nope")


class RecorderTests(Base):
    def test_only_class_members_of_a_class_lobby_are_recorded(self):
        seen = []
        host = live.host_new(class_id=3)
        a = live.join(host["code"], "Ava", user_id=1, class_member=True)["player_token"]
        b = live.join(host["code"], "Ben", user_id=2, class_member=False)["player_token"]
        c = live.join(host["code"], "Cy")["player_token"]
        live.start_game(host["code"], host["host_token"], bank_questions())
        for tok in (a, b, c):
            live.answer(host["code"], tok, self.idx(host["code"]), recorder=seen.append)
        self.assertEqual(len(seen), 1)
        self.assertEqual((seen[0]["user_id"], seen[0]["class_id"]), (1, 3))

    def test_a_class_member_flag_is_ignored_in_a_guest_lobby(self):
        seen = []
        host = live.host_new()
        a = live.join(host["code"], "Ava", user_id=1, class_member=True)["player_token"]
        live.start_game(host["code"], host["host_token"], bank_questions())
        live.answer(host["code"], a, self.idx(host["code"]), recorder=seen.append)
        self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()
