# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
import random
import unittest

from quiz import auth, classes, config, db, leaderboard, outfits, powerups
from quiz.game import Game
from quiz.inputs import InputSource
from quiz.verify import Verdict
from quiz.player import Player
from quiz.question import Question


class PricingTests(unittest.TestCase):
    def test_leader_pays_more_than_last(self):
        lead = powerups.price("fifty_fifty", 0, 4)
        last = powerups.price("fifty_fifty", 3, 4)
        self.assertEqual(lead, 230)   # 150 * 1.5 = 225, half-up to 230
        self.assertEqual(last, 90)    # 150 * 0.6
        self.assertGreater(lead, last)

    def test_solo_pays_base(self):
        self.assertEqual(powerups.price("time_freeze", 0, 1), 100)

    def test_buy_charges_and_queues(self):
        a, b = Player("a"), Player("b")
        a.score, b.score = 1000, 0
        paid = powerups.buy(a, "double_points", [a, b])
        self.assertEqual(paid, 380)   # leader: 250 * 1.5 = 375 -> 380
        self.assertEqual(a.score, 620)
        self.assertIn("double_points", a.active)

    def test_buy_needs_points(self):
        a = Player("a")
        with self.assertRaises(ValueError):
            powerups.buy(a, "fifty_fifty", [a])

    def test_fifty_fifty_keeps_correct_and_one_wrong(self):
        q = Question("q", "right")
        q.choices = ["x", "right", "y", "z"]
        keep = powerups.apply_fifty_fifty(q)
        self.assertEqual(len(keep), 2)
        self.assertIn(1, keep)


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")

    def test_register_login_session(self):
        uid = auth.register(self.conn, "chris", "secret1")
        self.assertEqual(auth.login(self.conn, "CHRIS", "secret1"), uid)
        token = auth.start_session(self.conn, uid)
        self.assertEqual(auth.user_for_token(self.conn, token)["name"], "chris")
        auth.end_session(self.conn, token)
        self.assertIsNone(auth.user_for_token(self.conn, token))

    def test_first_user_is_admin_second_is_player(self):
        a = auth.register(self.conn, "owner", "secret1")
        b = auth.register(self.conn, "guest", "secret1")
        roles = {r["id"]: r["role"] for r in
                 self.conn.execute("SELECT id, role FROM users")}
        self.assertEqual((roles[a], roles[b]), ("admin", "student"))

    def test_rejects_bad_input(self):
        auth.register(self.conn, "chris", "secret1")
        for name, pw in [("chris", "secret1"), ("a", "secret1"),
                         ("ok_name", "123")]:
            with self.assertRaises(auth.AuthError):
                auth.register(self.conn, name, pw)
        with self.assertRaises(auth.AuthError):
            auth.login(self.conn, "chris", "wrong")
        with self.assertRaises(auth.AuthError):
            auth.login(self.conn, "nobody", "secret1")


class ShopTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.uid = auth.register(self.conn, "chris", "secret1")

    def points(self):
        return self.conn.execute("SELECT points, lifetime FROM users "
                                 "WHERE id = ?", (self.uid,)).fetchone()

    def test_bank_and_leaderboard(self):
        other = auth.register(self.conn, "sam", "secret1")
        leaderboard.bank_score(self.conn, self.uid, 700)
        leaderboard.bank_score(self.conn, other, 900)
        top = leaderboard.top(self.conn)
        self.assertEqual([r["name"] for r in top], ["sam", "chris"])

    def test_spending_does_not_lower_rank(self):
        leaderboard.bank_score(self.conn, self.uid, 800)
        outfits.open_box(self.conn, self.uid)
        p = self.points()
        self.assertLess(p["points"], 800)
        self.assertEqual(p["lifetime"], 800)

    def test_gacha_needs_points(self):
        with self.assertRaises(ValueError):
            outfits.open_box(self.conn, self.uid)

    def test_gacha_grants_outfit_and_equip(self):
        leaderboard.bank_score(self.conn, self.uid, 5000)
        res = outfits.open_box(self.conn, self.uid, random.Random(1))
        self.assertIn(res["outfit"], outfits.OUTFITS)
        outfits.equip(self.conn, self.uid, res["outfit"])
        with self.assertRaises(ValueError):
            outfits.equip(self.conn, self.uid, "not_owned_outfit")

    def test_duplicate_refunds(self):
        leaderboard.bank_score(self.conn, self.uid, 5000)
        # Force every roll to the same outfit.
        original = outfits.roll
        outfits.roll = lambda rng=None: "cap"
        try:
            first = outfits.open_box(self.conn, self.uid)
            second = outfits.open_box(self.conn, self.uid)
        finally:
            outfits.roll = original
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(second["refund"], outfits.DUPLICATE_REFUND["rare"])
        self.assertEqual(self.points()["points"],
                         5000 - 2 * config.GACHA_COST + 250)

    def test_roll_odds_roughly_match(self):
        rng = random.Random(7)
        rarities = [outfits.OUTFITS[outfits.roll(rng)]["rarity"]
                    for _ in range(4000)]
        self.assertAlmostEqual(rarities.count("common") / 4000, 0.70, delta=0.04)
        self.assertGreater(rarities.count("legendary"), 0)


class ClassTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        auth.register(self.conn, "owner", "secret1")          # admin
        self.t = self._user(auth.register(self.conn, "teach", "secret1", "teacher"))
        self.s1 = self._user(auth.register(self.conn, "stud_a", "secret1"))
        self.s2 = self._user(auth.register(self.conn, "stud_b", "secret1"))
        self.cls = classes.create_class(self.conn, self.t, "Math 101")

    def _user(self, uid):
        return self.conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()

    def test_signup_roles(self):
        self.assertEqual(self.t["role"], "teacher")
        with self.assertRaises(auth.AuthError):
            auth.register(self.conn, "sneaky", "secret1", "admin")

    def test_code_format_and_case_insensitive_join(self):
        self.assertRegex(self.cls["code"], r"^MAT-[A-Z0-9]{3}$")
        got = classes.join(self.conn, self.s1, " " + self.cls["code"].lower() + " ")
        self.assertEqual(got["name"], "Math 101")

    def test_only_teachers_create_and_only_students_join(self):
        with self.assertRaises(classes.ClassError):
            classes.create_class(self.conn, self.s1, "Nope")
        with self.assertRaises(classes.ClassError):
            classes.join(self.conn, self.t, self.cls["code"])
        with self.assertRaises(classes.ClassError):
            classes.join(self.conn, self.s1, "ZZZ-999")

    def test_join_twice_is_harmless_and_multiple_classes_allowed(self):
        other = classes.create_class(self.conn, self.t, "Art")
        for _ in range(2):
            classes.join(self.conn, self.s1, self.cls["code"])
        classes.join(self.conn, self.s1, other["code"])
        self.assertEqual(len(classes.list_for(self.conn, self.s1)), 2)
        self.assertEqual(classes.list_for(self.conn, self.t)[0]["students"] in (0, 1), True)

    def test_preview_shows_privacy_note(self):
        p = classes.preview(self.conn, self.cls["code"])
        self.assertEqual(p["teacher"], "teach")
        self.assertIn("teacher will see", p["note"])

    def test_report_only_counts_this_class_and_includes_zero_games(self):
        other = classes.create_class(self.conn, self.t, "Art")
        for s in (self.s1, self.s2):
            classes.join(self.conn, s, self.cls["code"])
        leaderboard.bank_score(self.conn, self.s1["id"], 800, self.cls["id"])
        leaderboard.bank_score(self.conn, self.s1["id"], 400, self.cls["id"])
        leaderboard.bank_score(self.conn, self.s1["id"], 999, other["id"])   # other class
        leaderboard.bank_score(self.conn, self.s2["id"], 0, self.cls["id"])  # played, scored 0
        rows = {r["name"]: r for r in classes.report(self.conn, self.t, self.cls["id"])["students"]}
        self.assertEqual((rows["stud_a"]["games"], rows["stud_a"]["total"],
                          rows["stud_a"]["best"], rows["stud_a"]["average"]), (2, 1200, 800, 600))
        self.assertEqual(rows["stud_b"]["games"], 1)
        csv_text = classes.report_csv(self.conn, self.t, self.cls["id"])
        self.assertTrue(csv_text.startswith("student,games,total,best,average,last_played"))

    def test_new_class_has_power_ups_off(self):
        self.assertFalse(classes.powerups_enabled(self.conn, self.cls["id"]))
        self.assertFalse(classes.list_for(self.conn, self.t)[0]["powerups_enabled"])
        self.assertFalse(classes.powerups_enabled(self.conn, None))      # no class
        self.assertFalse(classes.powerups_enabled(self.conn, 99999))     # unknown class

    def test_teachers_only_see_their_own_classes(self):
        rival = self._user(auth.register(self.conn, "rival", "secret1", "teacher"))
        for fn in (lambda: classes.report(self.conn, rival, self.cls["id"]),
                   lambda: classes.set_powerups(self.conn, rival, self.cls["id"], False)):
            with self.assertRaises(classes.ClassError):
                fn()
        with self.assertRaises(classes.ClassError):
            classes.report(self.conn, self.s1, self.cls["id"])   # students can't either

    def test_powerup_switch_is_enforced_by_the_engine(self):
        class Gen:
            def generate(self, q, c, n=3, minimum=None): return ["x", "y", "z", "w", "v"][:n]

        class Checker:
            def check(self, q, c, cand): return Verdict(True, "fine")

        class Buyer(InputSource):
            def get_answer(self, p, q, shown): return q.choices.index(q.correct)
            def get_purchases(self, p, g): return ["double_points"] if p.score >= 300 else []

        def play(enabled):
            classes.set_powerups(self.conn, self.t, self.cls["id"], enabled)
            p = Player("stud_a", self.s1["id"])
            Game([Question("q1", "A"), Question("q2", "B")], [p], Gen(), Buyer(),
                 self.conn, self.cls["id"], verifier=Checker()).run()
            return p.score

        on, off = play(True), play(False)
        self.assertLess(off, 2100)          # no double points: at most 2 x 1000
        self.assertGreater(on, off)         # bought double points on question 2
        with self.assertRaises(ValueError):  # and buy() itself refuses when off
            p = Player("x"); p.score = 999
            powerups.buy(p, "fifty_fifty", [p], enabled=False)


if __name__ == "__main__":
    unittest.main()
