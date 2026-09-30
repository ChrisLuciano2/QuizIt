"""The guest-facing live lobby: host, join, avatar pick, end with results."""
import unittest

from quiz import live


class LiveLobbyTests(unittest.TestCase):
    def setUp(self):
        live._lobby = None  # each test starts with no lobby, regardless of order

    def test_host_then_join_appears_in_state(self):
        host = live.host_new()
        self.assertRegex(host["code"], r"^[A-Z0-9]{6}$")
        p1 = live.join(host["code"], "Sam")
        p2 = live.join(host["code"].lower(), " Jules ")  # case/space insensitive
        st = live.state(host["code"])
        self.assertEqual(st["status"], "lobby")
        names = sorted(p["name"] for p in st["players"])
        self.assertEqual(names, ["Jules", "Sam"])
        self.assertNotEqual(p1["player_token"], p2["player_token"])

    def test_wrong_or_missing_code_is_rejected(self):
        live.host_new()
        with self.assertRaises(live.LiveError):
            live.join("ZZZZZZ", "Sam")
        with self.assertRaises(live.LiveError):
            live.state("ZZZZZZ")
        with self.assertRaises(live.LiveError):
            live.join(None, "")  # blank name path too

    def test_duplicate_name_in_same_lobby_rejected(self):
        host = live.host_new()
        live.join(host["code"], "Sam")
        with self.assertRaises(live.LiveError):
            live.join(host["code"], "sam")  # case-insensitive collision

    def test_hosting_again_replaces_the_old_lobby(self):
        first = live.host_new()
        live.join(first["code"], "Sam")
        second = live.host_new()
        self.assertNotEqual(first["code"], second["code"])
        with self.assertRaises(live.LiveError):
            live.state(first["code"])  # old code is gone

    def test_avatar_pick_requires_a_real_outfit_and_membership(self):
        host = live.host_new()
        p = live.join(host["code"], "Sam")
        live.set_avatar(host["code"], p["player_token"], "cap")
        self.assertEqual(live.state(host["code"])["players"][0]["outfit"], "cap")
        with self.assertRaises(live.LiveError):
            live.set_avatar(host["code"], p["player_token"], "not_a_real_outfit")
        with self.assertRaises(live.LiveError):
            live.set_avatar(host["code"], "not-a-real-token", "cap")

    def test_only_the_host_can_end_the_game(self):
        host = live.host_new()
        live.join(host["code"], "Sam")
        with self.assertRaises(live.LiveError):
            live.end_game(host["code"], "wrong-token")
        result = live.end_game(host["code"], host["host_token"])
        self.assertEqual(result["status"], "ended")

    def test_ending_assigns_demo_scores_and_ranks_results(self):
        host = live.host_new()
        live.join(host["code"], "Sam")
        live.join(host["code"], "Jules")
        result = live.end_game(host["code"], host["host_token"])
        self.assertEqual(len(result["results"]), 2)
        scores = [p["score"] for p in result["results"]]
        self.assertTrue(all(400 <= s <= 1000 for s in scores))
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(result["results"][0]["rank"], 1)

    def test_cannot_join_after_the_game_ends(self):
        host = live.host_new()
        live.end_game(host["code"], host["host_token"])
        with self.assertRaises(live.LiveError):
            live.join(host["code"], "Late")

    def test_local_ip_returns_something_ipv4_shaped(self):
        ip = live.local_ip()
        self.assertRegex(ip, r"^\d{1,3}(\.\d{1,3}){3}$")


if __name__ == "__main__":
    unittest.main()
