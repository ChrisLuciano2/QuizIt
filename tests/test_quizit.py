import random
import unittest

from quiz import auth, config, db, leaderboard, outfits, powerups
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
        self.assertEqual((roles[a], roles[b]), ("admin", "player"))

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


if __name__ == "__main__":
    unittest.main()
