# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Admin tools, quizzes, saved scores and multiplayer over real HTTP."""
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from unittest import mock

from quiz import bank, db, live, scores
from quiz.server import make_handler
from test_http import Client


class World(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(":memory:")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.conn))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.admin = cls.signup("admin_one", "student")       # first account = admin
        cls.teacher = cls.signup("teach_a", "teacher")
        cls.rival = cls.signup("teach_b", "teacher")
        cls.kid1 = cls.signup("kid_one", "student")
        cls.kid2 = cls.signup("kid_two", "student")
        cls.guest = Client(cls.port)
        cls.uid = {n: cls.conn.execute("SELECT id FROM users WHERE name = ?", (n,)).fetchone()[0]
                   for n in ("admin_one", "teach_a", "teach_b", "kid_one", "kid_two")}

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

    def qids(self, n=3):
        return [q["id"] for q in bank.list_all(self.conn)][:n]


class QuizTests(World):
    def test_build_edit_start_delete(self):
        ids = self.qids(3)
        st, made = self.teacher.call("POST", "/api/quizzes", {"name": " Week 1 ", "question_ids": ids})
        self.assertEqual(st, 200, made)
        quiz = made["quiz"]
        self.assertEqual((quiz["name"], quiz["question_ids"]), ("Week 1", ids))
        # edit: rename, reorder, drop one
        st, up = self.teacher.call("POST", "/api/quizzes/update", {
            "id": quiz["id"], "name": "Week 1 (short)", "question_ids": [ids[2], ids[0]]})
        self.assertEqual((st, up["quiz"]["question_ids"]), (200, [ids[2], ids[0]]))
        listed = self.teacher.call("GET", "/api/quizzes")[1]["quizzes"]
        self.assertEqual([q["name"] for q in listed], ["Week 1 (short)"])
        # start it: plays those questions in that order, and remembers the quiz name
        st, host = self.teacher.call("POST", "/api/live/host", {})
        code, ht = host["code"], host["host_token"]
        self.guest.call("POST", "/api/live/join", {"code": code, "name": "Gus"})
        st, started = self.teacher.call("POST", "/api/live/start", {
            "code": code, "host_token": ht, "quiz_id": quiz["id"]})
        self.assertEqual(st, 200, started)
        self.assertEqual((started["quiz"], started["question"]["total"]), ("Week 1 (short)", 2))
        first = bank.get(self.conn, ids[2])
        self.assertEqual(started["question"]["text"], first["text"])
        # delete
        self.assertEqual(self.teacher.call("POST", "/api/quizzes/delete", {"id": quiz["id"]})[0], 200)
        self.assertEqual(self.teacher.call("GET", "/api/quizzes")[1]["quizzes"], [])
        self.assertEqual(self.teacher.call("POST", "/api/quizzes/delete", {"id": quiz["id"]})[0], 400)

    def test_validation(self):
        ids = self.qids(2)
        bad = [{"name": "", "question_ids": ids}, {"name": "x" * 61, "question_ids": ids},
               {"name": "Ok", "question_ids": []}, {"name": "Ok", "question_ids": "1"},
               {"name": "Ok", "question_ids": [999999]}, {"name": "Ok", "question_ids": [True]},
               {"name": "Ok"}]
        for body in bad:
            self.assertEqual(self.teacher.call("POST", "/api/quizzes", body)[0], 400, body)
        st, made = self.teacher.call("POST", "/api/quizzes",
                                     {"name": "Dup", "question_ids": [ids[0], ids[0], ids[1]]})
        self.assertEqual(made["quiz"]["question_ids"], ids)          # repeats dropped
        self.teacher.call("POST", "/api/quizzes/delete", {"id": made["quiz"]["id"]})

    def test_access(self):
        body = {"name": "Mine", "question_ids": self.qids(1)}
        self.assertEqual(self.kid1.call("POST", "/api/quizzes", body)[0], 403)
        self.assertEqual(self.guest.call("POST", "/api/quizzes", body)[0], 401)
        self.assertEqual(self.kid1.call("GET", "/api/quizzes")[0], 403)
        st, made = self.teacher.call("POST", "/api/quizzes", body)
        qid = made["quiz"]["id"]
        # another teacher can't see, edit, delete or start it: same "not found"
        self.assertEqual(self.rival.call("GET", "/api/quizzes")[1]["quizzes"], [])
        for path in ("/api/quizzes/update", "/api/quizzes/delete"):
            st, err = self.rival.call("POST", path, {"id": qid, **body})
            self.assertEqual((st, err["error"]), (400, "Quiz not found."))
        st, host = self.rival.call("POST", "/api/live/host", {})
        self.guest.call("POST", "/api/live/join", {"code": host["code"], "name": "Gus"})
        self.assertEqual(self.rival.call("POST", "/api/live/start", {
            "code": host["code"], "host_token": host["host_token"], "quiz_id": qid})[0], 400)
        # a guest host can't use a quiz at all
        st, host = self.guest.call("POST", "/api/live/host", {})
        self.guest.call("POST", "/api/live/join", {"code": host["code"], "name": "Gus"})
        self.assertEqual(self.guest.call("POST", "/api/live/start", {
            "code": host["code"], "host_token": host["host_token"], "quiz_id": qid})[0], 403)
        # the admin sees and manages every quiz
        listed = self.admin.call("GET", "/api/quizzes")[1]["quizzes"]
        self.assertIn(qid, [q["id"] for q in listed])
        self.assertEqual(self.admin.call("POST", "/api/quizzes/delete", {"id": qid})[0], 200)

    def test_deleting_a_bank_question_removes_it_from_quizzes(self):
        st, a = self.teacher.call("POST", "/api/questions", {
            "text": "Temp A?", "correct": "x", "wrong": ["y"]})
        st, b = self.teacher.call("POST", "/api/questions", {
            "text": "Temp B?", "correct": "x", "wrong": ["y"]})
        ida, idb = a["question"]["id"], b["question"]["id"]
        st, quiz = self.teacher.call("POST", "/api/quizzes", {"name": "T", "question_ids": [ida, idb]})
        self.teacher.call("POST", "/api/questions/delete", {"id": ida})
        got = self.teacher.call("GET", "/api/quizzes")[1]["quizzes"]
        self.assertEqual(next(q for q in got if q["id"] == quiz["quiz"]["id"])["question_ids"], [idb])
        self.teacher.call("POST", "/api/questions/delete", {"id": idb})
        st, host = self.teacher.call("POST", "/api/live/host", {})
        self.guest.call("POST", "/api/live/join", {"code": host["code"], "name": "Gus"})
        st, err = self.teacher.call("POST", "/api/live/start", {
            "code": host["code"], "host_token": host["host_token"], "quiz_id": quiz["quiz"]["id"]})
        self.assertEqual(st, 400)
        self.assertIn("no questions left", err["error"])
        self.teacher.call("POST", "/api/quizzes/delete", {"id": quiz["quiz"]["id"]})


class SavedScoresTests(World):
    def play_class_game(self):
        """A teacher hosts for a class: two members (one logged in each) and a guest play."""
        st, made = self.teacher.call("POST", "/api/classes", {"name": "Bio"})
        cid, code = made["class"]["id"], made["class"]["code"]
        self.kid1.call("POST", "/api/classes/join", {"code": code})
        st, host = self.teacher.call("POST", "/api/live/host", {"class_id": cid})
        lobby, ht = host["code"], host["host_token"]
        toks = {}
        for who, name in ((self.kid1, "Kid1"), (self.kid2, "Kid2"), (self.guest, "Gus")):
            st, j = who.call("POST", "/api/live/join", {"code": lobby, "name": name})
            self.assertEqual(st, 200, j)
            toks[name] = (who, j["player_token"])
        self.assertEqual(self.teacher.call("POST", "/api/live/start", {
            "code": lobby, "host_token": ht, "ids": self.qids(2)})[0], 200)
        plan = {"Kid1": True, "Kid2": False, "Gus": True}          # who answers right
        for _ in range(2):
            state = self.guest.call("GET", f"/api/live/state?code={lobby}")[1]
            texts = {q["text"]: q for q in bank.list_all(self.conn)}
            correct = texts[state["question"]["text"]]["correct"]
            choices = state["question"]["choices"]
            right_i = choices.index(correct)
            wrong_i = next(i for i in range(len(choices)) if i != right_i)
            for name, (who, tok) in toks.items():
                who.call("POST", "/api/live/answer", {
                    "code": lobby, "player_token": tok,
                    "choice": right_i if plan[name] else wrong_i})
            st, res = self.teacher.call("POST", "/api/live/next", {"code": lobby, "host_token": ht})
        self.assertEqual(res["status"], "ended")
        return cid, res

    def test_scores_are_saved_banked_and_visible(self):
        cid, res = self.play_class_game()
        g = self.conn.execute("SELECT * FROM live_games ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual((g["class_id"], g["players"], g["question_count"]), (cid, 3, 2))
        self.assertEqual(g["host_user_id"], self.uid["teach_a"])
        rows = self.conn.execute("SELECT * FROM live_scores WHERE game_id = ? ORDER BY rank, id",
                                 (g["id"],)).fetchall()
        self.assertEqual([r["name"] for r in rows][-1], "Kid2")                  # wrong both
        self.assertEqual(rows[-1]["score"], 0)
        self.assertEqual(rows[0]["awards"].split(",")[0], "mvp")
        by = {r["name"]: r for r in rows}
        self.assertIsNone(by["Gus"]["user_id"])                                 # guest: name only
        self.assertEqual(by["Kid1"]["user_id"], self.uid["kid_one"])
        # banked to the accounts: points, lifetime and a games row for the class report
        me = self.kid1.call("GET", "/api/me")[1]["user"]
        earned = self.conn.execute("SELECT SUM(score) FROM live_scores WHERE user_id = ?",
                                   (self.uid["kid_one"],)).fetchone()[0]    # all of their games
        self.assertEqual((me["points"], me["lifetime"]), (earned, earned))
        self.assertGreater(by["Kid1"]["score"], 0)
        k1 = self.conn.execute("SELECT class_id, score FROM games WHERE user_id = ? AND class_id = ?",
                               (self.uid["kid_one"], cid)).fetchone()
        self.assertEqual(k1["score"], by["Kid1"]["score"])
        k2 = self.conn.execute("SELECT class_id FROM games WHERE user_id = ?",
                               (self.uid["kid_two"],)).fetchone()
        self.assertIsNone(k2["class_id"])                      # not a member: no class link
        rep = self.teacher.call("GET", f"/api/classes/{cid}/report")[1]
        self.assertEqual(rep["students"][0]["name"], "kid_one")
        self.assertEqual(rep["students"][0]["games"], 1)
        top = self.guest.call("GET", "/api/leaderboard")[1]["rows"]
        self.assertIn("kid_one", [r["name"] for r in top])

    def test_game_history_detail_and_csv(self):
        cid, res = self.play_class_game()
        st, listed = self.teacher.call("GET", "/api/games")
        self.assertEqual(st, 200)
        g = listed["games"][0]
        self.assertEqual((g["players"], g["questions"], g["class"], g["host"]),
                         (3, 2, "Bio", "teach_a"))
        self.assertIn(g["winner"], ("Kid1", "Gus"))
        st, detail = self.teacher.call("GET", f"/api/games/{g['id']}")
        self.assertEqual(len(detail["scores"]), 3)
        self.assertEqual(detail["scores"][0]["rank"], 1)
        self.assertTrue(detail["scores"][0]["account"] in (True, False))
        st, csv_text = self.teacher.call("GET", f"/api/games/{g['id']}.csv")
        self.assertTrue(csv_text.startswith("rank,player,score,answered,correct,best_streak"))
        self.assertIn("Kid2", csv_text)
        # access: admin sees it, the hosting teacher's rival, students and guests don't
        self.assertEqual(self.admin.call("GET", f"/api/games/{g['id']}")[0], 200)
        self.assertEqual(self.rival.call("GET", f"/api/games/{g['id']}")[0], 400)
        self.assertEqual(self.rival.call("GET", "/api/games")[1]["games"], [])
        self.assertEqual(self.kid1.call("GET", "/api/games")[0], 403)
        self.assertEqual(self.kid1.call("GET", f"/api/games/{g['id']}")[0], 403)
        self.assertEqual(self.guest.call("GET", "/api/games")[0], 401)
        self.assertEqual(self.teacher.call("GET", "/api/games/999999")[0], 400)

    def test_a_failing_save_does_not_break_the_game(self):
        st, host = self.teacher.call("POST", "/api/live/host", {})
        lobby, ht = host["code"], host["host_token"]
        st, j = self.guest.call("POST", "/api/live/join", {"code": lobby, "name": "Gus"})
        self.teacher.call("POST", "/api/live/start", {"code": lobby, "host_token": ht,
                                                      "ids": self.qids(1)})
        self.guest.call("POST", "/api/live/answer", {"code": lobby,
                                                     "player_token": j["player_token"], "choice": 0})
        with mock.patch.object(scores, "save_game", side_effect=RuntimeError("disk full")):
            st, res = self.teacher.call("POST", "/api/live/next", {"code": lobby, "host_token": ht})
        self.assertEqual((st, res["status"]), (200, "ended"))

    def test_a_logged_in_player_in_a_guest_lobby_still_banks_their_score(self):
        before = self.kid2.call("GET", "/api/me")[1]["user"]["points"]
        st, host = self.guest.call("POST", "/api/live/host", {})
        lobby, ht = host["code"], host["host_token"]
        st, j = self.kid2.call("POST", "/api/live/join", {"code": lobby, "name": "Kid2"})
        self.assertFalse(j["counts_for_class"])
        self.guest.call("POST", "/api/live/start", {"code": lobby, "host_token": ht,
                                                    "ids": self.qids(1)})
        state = self.guest.call("GET", f"/api/live/state?code={lobby}")[1]
        correct = {q["text"]: q["correct"] for q in bank.list_all(self.conn)}[state["question"]["text"]]
        self.kid2.call("POST", "/api/live/answer", {
            "code": lobby, "player_token": j["player_token"],
            "choice": state["question"]["choices"].index(correct)})
        self.guest.call("POST", "/api/live/next", {"code": lobby, "host_token": ht})
        after = self.kid2.call("GET", "/api/me")[1]["user"]["points"]
        self.assertGreater(after, before)
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) FROM responses WHERE user_id = ?", (self.uid["kid_two"],)).fetchone()[0], 0)


class AdminTests(World):
    def make_user(self, name, role="student"):
        c = self.signup(name, role)
        return c, self.conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()[0]

    def test_only_the_admin_gets_in(self):
        for who, code in ((self.teacher, 403), (self.kid1, 403), (self.guest, 401)):
            for path in ("/api/admin/users", "/api/admin/lobbies", "/api/admin/settings",
                         "/api/admin/overview"):
                self.assertEqual(who.call("GET", path)[0], code, path)
            self.assertEqual(who.call("POST", "/api/admin/users/delete", {"id": 1})[0], code)
        st, users = self.admin.call("GET", "/api/admin/users")
        self.assertEqual(st, 200)
        roles = {u["name"]: u["role"] for u in users["users"]}
        self.assertEqual(roles["admin_one"], "admin")
        self.assertEqual(roles["teach_a"], "teacher")
        self.assertNotIn("pw_hash", repr(users))
        self.assertNotIn("salt", repr(users))

    def test_change_role(self):
        c, uid = self.make_user("role_kid")
        self.assertEqual(self.admin.call("POST", "/api/admin/users/role",
                                         {"id": uid, "role": "teacher"})[0], 200)
        self.assertEqual(c.call("GET", "/api/me")[1]["user"]["role"], "teacher")
        self.assertEqual(self.admin.call("POST", "/api/admin/users/role",
                                         {"id": uid, "role": "admin"})[0], 400)
        self.assertEqual(self.admin.call("POST", "/api/admin/users/role",
                                         {"id": self.uid["admin_one"], "role": "student"})[0], 400)
        c.call("POST", "/api/classes", {"name": "Mine"})
        st, err = self.admin.call("POST", "/api/admin/users/role", {"id": uid, "role": "student"})
        self.assertEqual(st, 400)                    # still teaches a class
        self.assertIn("classes", err["error"])

    def test_reset_password_logs_them_out(self):
        c, uid = self.make_user("pw_kid")
        self.assertEqual(self.admin.call("POST", "/api/admin/users/reset",
                                         {"id": uid, "password": "abc"})[0], 400)
        self.assertEqual(self.admin.call("POST", "/api/admin/users/reset",
                                         {"id": uid, "password": "newpass9"})[0], 200)
        self.assertIsNone(c.call("GET", "/api/me")[1]["user"])            # old session is gone
        fresh = Client(self.port)
        self.assertEqual(fresh.call("POST", "/api/login", {"name": "pw_kid", "password": "secret1"})[0], 400)
        self.assertEqual(fresh.call("POST", "/api/login", {"name": "pw_kid", "password": "newpass9"})[0], 200)

    def test_delete_user_removes_everything_tied_to_them(self):
        c, uid = self.make_user("gone_kid")
        st, made = self.teacher.call("POST", "/api/classes", {"name": "Gone"})
        c.call("POST", "/api/classes/join", {"code": made["class"]["code"]})
        self.conn.execute("INSERT INTO games (user_id, score, played) VALUES (?, 5, 1)", (uid,))
        self.conn.commit()
        self.assertEqual(self.admin.call("POST", "/api/admin/users/delete", {"id": uid})[0], 200)
        for table in ("users", "sessions", "inventory", "class_members", "games", "responses"):
            col = "id" if table == "users" else "user_id"
            self.assertEqual(self.conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {col} = ?", (uid,)).fetchone()[0], 0, table)
        self.assertEqual(self.admin.call("POST", "/api/admin/users/delete", {"id": uid})[0], 400)

    def test_cannot_delete_the_admin_yourself_or_a_teacher_with_classes(self):
        self.assertEqual(self.admin.call("POST", "/api/admin/users/delete",
                                         {"id": self.uid["admin_one"]})[0], 400)
        c, uid = self.make_user("has_class", "teacher")
        c.call("POST", "/api/classes", {"name": "Keep"})
        st, err = self.admin.call("POST", "/api/admin/users/delete", {"id": uid})
        self.assertEqual(st, 400)
        self.assertIn("classes", err["error"])
        self.assertEqual(self.admin.call("POST", "/api/admin/users/delete", {"id": "x"})[0], 400)

    def test_deleting_a_host_keeps_the_saved_games(self):
        c, uid = self.make_user("old_host", "teacher")
        st, host = c.call("POST", "/api/live/host", {})
        j = self.guest.call("POST", "/api/live/join", {"code": host["code"], "name": "Gus"})[1]
        c.call("POST", "/api/live/start", {"code": host["code"], "host_token": host["host_token"],
                                           "ids": self.qids(1)})
        c.call("POST", "/api/live/end", {"code": host["code"], "host_token": host["host_token"]})
        self.assertEqual(self.admin.call("POST", "/api/admin/users/delete", {"id": uid})[0], 200)
        self.assertIsNone(self.conn.execute(
            "SELECT host_user_id FROM live_games ORDER BY id DESC LIMIT 1").fetchone()[0])

    def test_lobbies_can_be_listed_ended_and_deleted_by_the_admin(self):
        st, a = self.guest.call("POST", "/api/live/host", {})
        st, b = self.teacher.call("POST", "/api/live/host", {})
        self.guest.call("POST", "/api/live/join", {"code": a["code"], "name": "Gus"})
        lobbies = self.admin.call("GET", "/api/admin/lobbies")[1]["lobbies"]
        self.assertEqual({lb["code"] for lb in lobbies}, {a["code"], b["code"]})
        self.assertNotIn("host_token", repr(lobbies))
        self.assertEqual(self.admin.call("POST", "/api/admin/lobbies/end", {"code": a["code"]})[0], 200)
        self.assertEqual(self.guest.call("GET", f"/api/live/state?code={a['code']}")[1]["status"], "ended")
        self.assertEqual(self.admin.call("POST", "/api/admin/lobbies/delete", {"code": b["code"]})[0], 200)
        self.assertEqual(self.guest.call("GET", f"/api/live/state?code={b['code']}")[0], 400)
        self.assertEqual(self.admin.call("POST", "/api/admin/lobbies/end", {"code": "NOPE00"})[0], 400)
        self.assertEqual(self.teacher.call("POST", "/api/admin/lobbies/end", {"code": a["code"]})[0], 403)

    def test_host_lock_setting(self):
        self.assertFalse(self.guest.call("GET", "/api/settings")[1]["host_requires_login"])
        self.assertEqual(self.guest.call("POST", "/api/live/host", {})[0], 200)
        self.assertEqual(self.admin.call("POST", "/api/admin/settings",
                                         {"host_requires_login": "yes"})[0], 400)
        self.assertEqual(self.admin.call("POST", "/api/admin/settings",
                                         {"host_requires_login": True})[0], 200)
        try:
            self.assertTrue(self.guest.call("GET", "/api/settings")[1]["host_requires_login"])
            self.assertEqual(self.guest.call("POST", "/api/live/host", {})[0], 403)
            self.assertEqual(self.kid1.call("POST", "/api/live/host", {})[0], 403)
            self.assertEqual(self.teacher.call("POST", "/api/live/host", {})[0], 200)
            self.assertEqual(self.admin.call("POST", "/api/live/host", {})[0], 200)
            # players can still join a lobby a staff member opened
            st, host = self.teacher.call("POST", "/api/live/host", {})
            self.assertEqual(self.guest.call("POST", "/api/live/join",
                                             {"code": host["code"], "name": "Gus"})[0], 200)
        finally:
            self.admin.call("POST", "/api/admin/settings", {"host_requires_login": False})
        self.assertEqual(self.guest.call("POST", "/api/live/host", {})[0], 200)

    def test_overview_counts_the_new_things(self):
        ov = self.admin.call("GET", "/api/admin/overview")[1]
        for key in ("lobbies", "live_games_saved", "quizzes", "host_requires_login", "users"):
            self.assertIn(key, ov)


class MultiplayerTests(World):
    def test_two_games_at_once_with_player_views(self):
        st, a = self.teacher.call("POST", "/api/live/host", {})
        st, b = self.rival.call("POST", "/api/live/host", {})
        ja = self.kid1.call("POST", "/api/live/join", {"code": a["code"], "name": "Kid1"})[1]
        jb = self.kid2.call("POST", "/api/live/join", {"code": b["code"], "name": "Kid2"})[1]
        self.teacher.call("POST", "/api/live/start", {"code": a["code"], "host_token": a["host_token"],
                                                      "ids": self.qids(2)})
        self.assertEqual(self.guest.call("GET", f"/api/live/state?code={b['code']}")[1]["status"], "lobby")
        st, me = self.kid1.call("POST", "/api/live/me", {"code": a["code"],
                                                          "player_token": ja["player_token"]})
        self.assertEqual((st, me["you"]["rank"], me["you"]["of"], me["status"]), (200, 1, 1, "playing"))
        self.assertNotIn("correct_index", me["question"])
        self.assertEqual(self.kid2.call("POST", "/api/live/me", {
            "code": a["code"], "player_token": jb["player_token"]})[0], 400)     # wrong lobby

    def test_host_can_remove_a_player_over_http(self):
        st, host = self.teacher.call("POST", "/api/live/host", {})
        self.guest.call("POST", "/api/live/join", {"code": host["code"], "name": "Rude"})
        self.assertEqual(self.guest.call("POST", "/api/live/kick", {
            "code": host["code"], "host_token": "bad", "name": "Rude"})[0], 400)
        st, res = self.teacher.call("POST", "/api/live/kick", {
            "code": host["code"], "host_token": host["host_token"], "name": "Rude"})
        self.assertEqual((st, res["players"]), (200, []))

    def test_thirty_phones_play_at_once(self):
        st, host = self.teacher.call("POST", "/api/live/host", {})
        lobby, ht = host["code"], host["host_token"]
        clients = []
        for i in range(30):
            c = Client(self.port)
            st, j = c.call("POST", "/api/live/join", {"code": lobby, "name": f"P{i:02d}"})
            self.assertEqual(st, 200, j)
            clients.append((c, j["player_token"], i))
        self.assertEqual(self.teacher.call("POST", "/api/live/start", {
            "code": lobby, "host_token": ht, "ids": self.qids(1)})[0], 200)
        state = self.guest.call("GET", f"/api/live/state?code={lobby}")[1]
        correct = {q["text"]: q["correct"] for q in bank.list_all(self.conn)}[state["question"]["text"]]
        right = state["question"]["choices"].index(correct)
        wrong = next(i for i in range(len(state["question"]["choices"])) if i != right)

        def play(item):
            c, tok, i = item
            sts = [c.call("POST", "/api/live/answer", {
                "code": lobby, "player_token": tok, "choice": right if i % 3 else wrong})[0]]
            for _ in range(3):
                sts.append(c.call("POST", "/api/live/me", {"code": lobby, "player_token": tok})[0])
            return sts
        with ThreadPoolExecutor(max_workers=15) as ex:
            results = list(ex.map(play, clients))
        self.assertTrue(all(s in (200, 400) for r in results for s in r))
        self.assertEqual(sum(r[0] == 200 for r in results), 30)             # every answer landed
        st, end = self.teacher.call("POST", "/api/live/next", {"code": lobby, "host_token": ht})
        self.assertEqual(end["status"], "ended")
        self.assertEqual(len(end["results"]), 30)
        self.assertEqual(sum(1 for r in end["results"] if r["correct"]), 20)


class SchemaTests(unittest.TestCase):
    def test_new_tables_exist_and_a_second_connect_is_harmless(self):
        import os
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "x.db")
        for _ in range(2):
            conn = db.connect(path)
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            conn.close()
        self.assertTrue({"settings", "quizzes", "quiz_questions", "live_games",
                         "live_scores"} <= names)


if __name__ == "__main__":
    unittest.main()
