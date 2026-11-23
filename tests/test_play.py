# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Question bank, 2-4 choice rule, admin overview and a full game over real HTTP."""
import threading
import unittest
from http.server import ThreadingHTTPServer

from quiz import bank, config, db, live
from quiz.question import Question
from quiz.server import make_handler
from test_http import Client


class ChoiceRuleTests(unittest.TestCase):
    def test_limits_are_two_to_four(self):
        self.assertEqual((config.MIN_CHOICES, config.MAX_CHOICES), (2, 4))

    def test_hand_written_questions_get_two_three_or_four_choices(self):
        for n_wrong in (1, 2, 3):
            q = Question("q", "A", wrong=["b", "c", "d"][:n_wrong])
            q.build()
            self.assertEqual(q.status, "approved")
            self.assertEqual(len(q.choices), n_wrong + 1)
            self.assertIn("A", q.choices)

    def test_five_choices_or_one_choice_is_rejected(self):
        too_many = Question("q", "A", wrong=["b", "c", "d", "e"])
        too_many.build()
        self.assertEqual(too_many.status, "needs_review")
        self.assertFalse(too_many.playable())
        self.assertIn("2 to 4", too_many.audit[0]["reason"])
        dup = Question("q", "A", wrong=["a"])    # same as the correct answer
        dup.build()
        self.assertEqual(dup.status, "needs_review")


class BankTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        bank.seed(self.conn)

    def test_starter_bank_is_seeded_once_and_mixes_sizes(self):
        qs = bank.list_all(self.conn)
        self.assertEqual(len(qs), len(bank.STARTER))
        self.assertTrue(all(2 <= q["choices"] <= 4 for q in qs))
        self.assertEqual({q["choices"] for q in qs}, {2, 3, 4})
        for q in qs:
            bank.delete(self.conn, q["id"])
        bank.seed(self.conn)                      # deleting all stays deleted
        self.assertEqual(bank.list_all(self.conn), [])

    def test_create_edit_delete(self):
        q = bank.create(self.conn, " Largest ocean? ", "Pacific", ["Atlantic", "Indian"])
        self.assertEqual((q["text"], q["choices"]), ("Largest ocean?", 3))
        q = bank.update(self.conn, q["id"], "Largest ocean?", "Pacific", ["Atlantic"])
        self.assertEqual(q["choices"], 2)
        bank.delete(self.conn, q["id"])
        with self.assertRaises(bank.BankError):
            bank.get(self.conn, q["id"])

    def test_bad_questions_are_refused(self):
        bad = [("", "A", ["b"]), ("q", "", ["b"]), ("q", "A", []),
               ("q", "A", ["b", "c", "d", "e"]), ("q", "A", ["a"]),
               ("q", "A", ["b", "B"]), ("q" * 201, "A", ["b"]), ("q", "A", "b")]
        for text, correct, wrong in bad:
            with self.assertRaises(bank.BankError, msg=(text[:5], correct, wrong)):
                bank.create(self.conn, text, correct, wrong)

    def test_pick_uses_the_whole_bank_or_given_ids(self):
        self.assertEqual(len(bank.pick(self.conn)), len(bank.STARTER))
        one = bank.list_all(self.conn)[0]["id"]
        self.assertEqual([q["id"] for q in bank.pick(self.conn, [one])], [one])
        with self.assertRaises(bank.BankError):
            bank.pick(self.conn, [9999])


class PlayApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(":memory:")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.conn))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.admin = cls.signup("owner", "student")    # first account = admin
        cls.teacher = cls.signup("teach", "teacher")
        cls.student = cls.signup("stud", "student")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    @classmethod
    def signup(cls, name, role):
        c = Client(cls.port)
        st, body = c.call("POST", "/api/register",
                          {"name": name, "password": "secret1", "role": role})
        assert st == 200, body
        return c

    def setUp(self):
        live._lobbies.clear()

    def test_first_account_is_admin_and_sees_the_overview(self):
        self.assertEqual(self.admin.call("GET", "/api/me")[1]["user"]["role"], "admin")
        st, ov = self.admin.call("GET", "/api/admin/overview")
        self.assertEqual(st, 200)
        self.assertEqual(ov["users"], {"admin": 1, "student": 1, "teacher": 1})
        self.assertEqual(ov["questions"], len(bank.STARTER))
        self.assertEqual(ov["lobbies"], [])
        live.host_new()
        lobbies = self.admin.call("GET", "/api/admin/overview")[1]["lobbies"]
        self.assertEqual([lb["status"] for lb in lobbies], ["lobby"])

    def test_admin_overview_is_admin_only(self):
        self.assertEqual(Client(self.port).call("GET", "/api/admin/overview")[0], 401)
        self.assertEqual(self.teacher.call("GET", "/api/admin/overview")[0], 403)
        self.assertEqual(self.student.call("GET", "/api/admin/overview")[0], 403)

    def test_bank_routes_need_teacher_or_admin(self):
        self.assertEqual(Client(self.port).call("GET", "/api/questions")[0], 401)
        self.assertEqual(self.student.call("GET", "/api/questions")[0], 403)
        self.assertEqual(self.student.call(
            "POST", "/api/questions", {"text": "q", "correct": "a", "wrong": ["b"]})[0], 403)
        for who in (self.teacher, self.admin):
            st, body = who.call("GET", "/api/questions")
            self.assertEqual(st, 200)
            self.assertEqual((body["min_choices"], body["max_choices"]), (2, 4))

    def test_build_edit_delete_over_http_and_two_to_four_rule(self):
        t = self.teacher
        st, made = t.call("POST", "/api/questions",
                          {"text": "Largest ocean?", "correct": "Pacific",
                           "wrong": ["Atlantic", "Indian"]})
        self.assertEqual(st, 200)
        qid = made["question"]["id"]
        self.assertEqual(made["question"]["choices"], 3)
        st, up = t.call("POST", "/api/questions/update",
                        {"id": qid, "text": "Largest ocean?", "correct": "Pacific",
                         "wrong": ["Atlantic"]})
        self.assertEqual((st, up["question"]["choices"]), (200, 2))
        # 5 choices and 1 choice are refused
        self.assertEqual(t.call("POST", "/api/questions/update", {
            "id": qid, "text": "q", "correct": "a", "wrong": ["b", "c", "d", "e"]})[0], 400)
        self.assertEqual(t.call("POST", "/api/questions/update", {
            "id": qid, "text": "q", "correct": "a", "wrong": []})[0], 400)
        self.assertEqual(t.call("POST", "/api/questions/delete", {"id": qid})[0], 200)
        ids = [q["id"] for q in t.call("GET", "/api/questions")[1]["questions"]]
        self.assertNotIn(qid, ids)
        self.assertEqual(t.call("POST", "/api/questions/delete", {"id": qid})[0], 400)

    def test_full_game_over_http(self):
        anon = Client(self.port)
        st, host = anon.call("POST", "/api/live/host", {})
        code, ht = host["code"], host["host_token"]
        st, p1 = anon.call("POST", "/api/live/join", {"code": code, "name": "Ava"})
        self.assertEqual(st, 200)
        # cannot start with a wrong host token, or answer before start
        self.assertEqual(anon.call("POST", "/api/live/start",
                                   {"code": code, "host_token": "x"})[0], 400)
        self.assertEqual(anon.call("POST", "/api/live/answer", {
            "code": code, "player_token": p1["player_token"], "choice": 0})[0], 400)
        one = self.conn.execute("SELECT id FROM questions ORDER BY id LIMIT 1").fetchone()[0]
        st, started = anon.call("POST", "/api/live/start",
                                {"code": code, "host_token": ht, "ids": [one]})
        self.assertEqual((st, started["status"]), (200, "playing"))
        st, state = anon.call("GET", f"/api/live/state?code={code}")
        self.assertEqual(state["question"]["total"], 1)
        self.assertNotIn("correct", state["question"])
        correct = self.conn.execute("SELECT correct FROM questions WHERE id=?",
                                    (one,)).fetchone()[0]
        idx = state["question"]["choices"].index(correct)
        st, ans = anon.call("POST", "/api/live/answer", {
            "code": code, "player_token": p1["player_token"], "choice": idx})
        self.assertEqual(st, 200)
        self.assertTrue(ans["locked"])
        # the only player answered, so the reveal is already up; next ends the game
        self.assertEqual(anon.call("GET", f"/api/live/state?code={code}")[1]["phase"], "reveal")
        st, done = anon.call("POST", "/api/live/next", {"code": code, "host_token": ht})
        self.assertEqual(done["status"], "ended")
        self.assertGreater(done["results"][0]["score"], 0)
        # delete game
        self.assertEqual(anon.call("POST", "/api/live/delete",
                                   {"code": code, "host_token": ht})[0], 200)
        self.assertEqual(anon.call("GET", f"/api/live/state?code={code}")[0], 400)


if __name__ == "__main__":
    unittest.main()
