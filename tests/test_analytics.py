# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Class dashboard: response recording, aggregation math, thresholds and access."""
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

from quiz import analytics, auth, bank, classes, config, db, live
from quiz.classes import ClassError
from quiz.server import make_handler
from test_http import Client


def make_world():
    """A teacher with a class of three students, a rival teacher and the bank."""
    conn = db.connect(":memory:")
    u = {}
    for name, role in [("owner", "student"), ("teach", "teacher"),
                       ("rival", "teacher"), ("kid1", "student"),
                       ("kid2", "student"), ("kid3", "student")]:
        uid = auth.register(conn, name, "secret1", role)
        u[name] = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    cls = classes.create_class(conn, u["teach"], "Bio")
    for s in ("kid1", "kid2", "kid3"):
        classes.join(conn, u[s], cls["code"])
    return conn, u, cls["id"]


def rec(conn, cid, user, qid, chosen, correct, elapsed, session, ts, late=False):
    analytics.record(conn, {"session_id": session, "user_id": user["id"],
                            "class_id": cid, "question_id": qid, "chosen": chosen,
                            "correct": correct, "elapsed": elapsed, "late": late,
                            "ts": ts})


class AggregationTests(unittest.TestCase):
    """Hand-computed fixture. See the comments for the expected numbers."""

    def setUp(self):
        self.conn, self.u, self.cid = make_world()
        c = self.conn
        self.q1 = bank.create(c, "Capital of France?", "Paris",
                              ["Lyon", "Nice", "Lille"], "Math")["id"]
        self.q2 = bank.create(c, "7 x 8?", "56", ["54", "49"], "Math")["id"]
        self.q3 = bank.create(c, "Sun is a star", "True", ["False"])["id"]
        self.q5 = bank.create(c, "H2O is?", "Water", ["Air", "Fire"], "Science")["id"]
        s1, s2, s3, cid = self.u["kid1"], self.u["kid2"], self.u["kid3"], self.cid
        t = [1000]

        def add(user, q, chosen, ok, elapsed, late=False, sess="g1"):
            t[0] += 10
            rec(c, cid, user, q, chosen, ok, elapsed, sess, t[0], late)

        # q1: 6 attempts, 2 right, elapsed 2..12 -> median 7.0, 1 late
        add(s1, self.q1, "Paris", True, 2.0)
        add(s1, self.q1, "Lyon", False, 4.0)
        add(s2, self.q1, "Lyon", False, 6.0)
        add(s2, self.q1, "Nice", False, 8.0)
        add(s3, self.q1, "Lyon", False, 10.0)
        add(s3, self.q1, "Paris", True, 12.0, late=True)
        # q2: 5 attempts, 4 right
        for who, ok in [(s1, True), (s3, True), (s1, True), (s3, True), (s2, False)]:
            add(who, self.q2, "56" if ok else "54", ok, 3.0)
        # q3: 4 attempts -> not enough for a number
        add(s1, self.q3, "True", True, 2.0)
        add(s3, self.q3, "False", False, 2.0)
        add(s2, self.q3, "False", False, 2.0)
        add(s2, self.q3, "False", False, 2.0)
        # q5: 5 attempts, 0 right, all s2
        for _ in range(5):
            add(s2, self.q5, "Air", False, 3.0)

    def test_question_math(self):
        qs = {q["question_id"]: q
              for q in analytics.questions(self.conn, self.u["teach"], self.cid)["questions"]}
        q1 = qs[self.q1]
        self.assertEqual((q1["attempts"], q1["correct"]), (6, 2))
        self.assertAlmostEqual(q1["accuracy"], 2 / 6, places=3)
        self.assertAlmostEqual(q1["miss_rate"], 4 / 6, places=3)
        self.assertEqual(q1["median_seconds"], 7.0)
        self.assertAlmostEqual(q1["late_share"], 1 / 6, places=3)
        self.assertTrue(q1["struggling"])
        self.assertEqual(q1["topic"], "Math")
        self.assertFalse(qs[self.q2]["struggling"])
        self.assertAlmostEqual(qs[self.q2]["accuracy"], 0.8)

    def test_below_minimum_is_insufficient_not_a_percentage(self):
        q3 = next(q for q in analytics.questions(
            self.conn, self.u["teach"], self.cid)["questions"]
            if q["question_id"] == self.q3)
        self.assertEqual(q3["attempts"], 4)
        self.assertTrue(q3["insufficient"])
        self.assertIsNone(q3["miss_rate"])
        self.assertFalse(q3["struggling"])

    def test_questions_sorted_worst_first_with_insufficient_last(self):
        order = [q["question_id"] for q in analytics.questions(
            self.conn, self.u["teach"], self.cid)["questions"]]
        self.assertEqual(order, [self.q5, self.q1, self.q2, self.q3])

    def test_distribution_marks_the_most_chosen_wrong_answer(self):
        d = analytics.question_detail(self.conn, self.u["teach"], self.cid, self.q1)
        ch = {c["answer"]: c for c in d["question"]["choices"]}
        self.assertEqual({k: v["count"] for k, v in ch.items()},
                         {"Lyon": 3, "Paris": 2, "Nice": 1})
        self.assertTrue(ch["Paris"]["correct"])
        self.assertTrue(ch["Lyon"]["most_chosen_wrong"])
        self.assertFalse(ch["Nice"]["most_chosen_wrong"])
        self.assertAlmostEqual(sum(c["share"] for c in ch.values()), 1.0, places=3)

    def test_topic_rollup_ignores_questions_without_a_topic(self):
        tp = {t["topic"]: t for t in analytics.topics(
            self.conn, self.u["teach"], self.cid)["topics"]}
        self.assertEqual(set(tp), {"Math", "Science"})
        self.assertEqual((tp["Math"]["attempts"], tp["Math"]["questions"]), (11, 2))
        self.assertAlmostEqual(tp["Math"]["accuracy"], 6 / 11, places=3)
        self.assertFalse(tp["Math"]["struggling"])      # 54.5% is not below 50%
        self.assertTrue(tp["Science"]["struggling"])

    def test_attention_flags_only_students_with_enough_answers(self):
        a = analytics.attention(self.conn, self.u["teach"], self.cid)
        self.assertEqual([s["name"] for s in a["students"]], ["kid2"])   # 10 answers, 0 right
        self.assertEqual(a["students"][0]["answers"], 10)
        self.assertEqual(a["students_insufficient"], 2)    # s1 and s3 have 6 answers
        self.assertEqual({q["question_id"] for q in a["questions"]},
                         {self.q1, self.q5})

    def test_nine_answers_is_not_enough_for_a_student(self):
        conn, u, cid = make_world()
        for i in range(9):
            rec(conn, cid, u["kid1"], 1, "x", False, 1.0, "g", 1000 + i)
        a = analytics.attention(conn, u["teach"], cid)
        self.assertEqual(a["students"], [])
        rec(conn, cid, u["kid1"], 1, "x", False, 1.0, "g", 2000)      # the 10th
        a = analytics.attention(conn, u["teach"], cid)
        self.assertEqual([s["name"] for s in a["students"]], ["kid1"])

    def test_exactly_fifty_percent_is_not_struggling(self):
        conn, u, cid = make_world()
        for i in range(10):
            rec(conn, cid, u["kid1"], 1, "x", i % 2 == 0, 1.0, "g", 1000 + i)
        a = analytics.attention(conn, u["teach"], cid)
        self.assertEqual(a["students"], [])


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.conn, self.u, self.cid = make_world()
        right = [1, 1, 2, 2, 2, 3, 4, 4]       # s1: 5 answers in each of 8 games
        for i, k in enumerate(right):
            for j in range(5):
                rec(self.conn, self.cid, self.u["kid1"], 1, "x", j < k, 2.0,
                    f"g{i}", 1000 + i * 100 + j)
        for i in (0, 1):                        # s2 joins two early games, 3 answers
            for j in range(3):
                rec(self.conn, self.cid, self.u["kid2"], 1, "x", True, 2.0,
                    f"g{i}", 1000 + i * 100 + 50 + j)
        for j in range(4):                      # a late 9th game with only 4 answers
            rec(self.conn, self.cid, self.u["kid2"], 1, "x", False, 2.0, "g8", 5000 + j)

    def test_class_trend_last_three_vs_three_before(self):
        g = analytics.growth(self.conn, self.u["teach"], self.cid)
        t = g["class_trend"]
        self.assertEqual(t["state"], "up")
        self.assertAlmostEqual(t["previous"], 6 / 15, places=3)   # games 3-5
        self.assertAlmostEqual(t["recent"], 11 / 15, places=3)    # games 6-8
        self.assertAlmostEqual(t["delta"], 1 / 3, places=3)

    def test_session_under_minimum_is_marked_and_left_out(self):
        g = analytics.growth(self.conn, self.u["teach"], self.cid)
        last = g["sessions"][-1]
        self.assertEqual((last["session_id"], last["answers"]), ("g8", 4))
        self.assertTrue(last["insufficient"])
        self.assertEqual([s["session_id"] for s in g["sessions"]][:2], ["g0", "g1"])

    def test_student_series_and_insufficient_student(self):
        g = analytics.growth(self.conn, self.u["teach"], self.cid)
        st = {s["name"]: s for s in g["students"]}
        self.assertEqual(st["kid1"]["series"], [0.2, 0.2, 0.4, 0.4, 0.4, 0.6, 0.8, 0.8])
        t1 = st["kid1"]["trend"]
        self.assertEqual(t1["state"], "up")
        self.assertEqual(t1["basis"], "first_vs_last")
        self.assertAlmostEqual(t1["previous"], 4 / 15, places=3)   # games 1-3: 1+1+2 of 15
        self.assertAlmostEqual(t1["recent"], 11 / 15, places=3)    # games 6-8: 3+4+4 of 15
        self.assertEqual(st["kid2"]["trend"]["state"], "insufficient")
        self.assertEqual(st["kid2"]["trend"]["have"], 3)     # g0, g1 and g8
        self.assertEqual(st["kid2"]["trend"]["need"], 6)

    def test_fewer_than_six_sessions_is_insufficient(self):
        conn, u, cid = make_world()
        for i in range(5):
            for j in range(5):
                rec(conn, cid, u["kid1"], 1, "x", True, 1.0, f"g{i}", 1000 + i * 10 + j)
        t = analytics.growth(conn, u["teach"], cid)["class_trend"]
        self.assertEqual((t["state"], t["have"], t["need"]),
                         ("insufficient", 5, 6))

    def test_flat_when_change_is_under_five_points(self):
        conn, u, cid = make_world()
        for i in range(6):
            for j in range(10):
                rec(conn, cid, u["kid1"], 1, "x", j < 5, 1.0, f"g{i}", 1000 + i * 100 + j)
        self.assertEqual(
            analytics.growth(conn, u["teach"], cid)["class_trend"]["state"], "flat")


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.conn, self.u, self.cid = make_world()
        rec(self.conn, self.cid, self.u["kid1"], 1, "x", True, 1.0, "g", 1000)

    def test_rival_teacher_and_student_get_the_same_not_found(self):
        calls = [analytics.attention, analytics.questions, analytics.topics,
                 analytics.growth, analytics.participation]
        for who in ("rival", "kid1"):
            for fn in calls:
                with self.assertRaises(ClassError) as cm:
                    fn(self.conn, self.u[who], self.cid)
                self.assertEqual(str(cm.exception), "Class not found.")
            with self.assertRaises(ClassError):
                analytics.question_detail(self.conn, self.u[who], self.cid, 1)

    def test_owner_and_admin_can_read(self):
        admin = self.u["owner"]          # first account on a fresh DB is the admin
        self.assertEqual(admin["role"], "admin")
        for user in (self.u["teach"], admin):
            self.assertEqual(
                analytics.attention(self.conn, user, self.cid)["class"]["id"], self.cid)

    def test_synthetic_flag_for_demo_users(self):
        self.assertFalse(
            analytics.attention(self.conn, self.u["teach"], self.cid)["synthetic"])
        uid = auth.register(self.conn, "demo_kid", "secret1", "student")
        kid = self.conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        classes.join(self.conn, kid, self.conn.execute(
            "SELECT code FROM classes WHERE id = ?", (self.cid,)).fetchone()[0])
        self.assertTrue(
            analytics.attention(self.conn, self.u["teach"], self.cid)["synthetic"])


class RecordingTests(unittest.TestCase):
    def setUp(self):
        live._lobbies.clear()
        self.questions = [{"id": 7, "text": "Capital?", "correct": "Paris",
                           "wrong": ["Lyon", "Nice"], "seconds": 15}]

    def play(self, class_id, user_id, recorder, member=True):
        host = live.host_new(class_id)
        p = live.join(host["code"], "Ava", user_id, member)
        live.start_game(host["code"], host["host_token"], self.questions)
        lobby = live._lobbies[host["code"]]
        idx = lobby.questions[0]["choices"].index("Paris")
        return live.answer(host["code"], p["player_token"], idx, recorder=recorder), host

    def test_member_answer_is_recorded_with_only_the_needed_fields(self):
        seen = []
        self.play(3, 42, seen.append)
        self.assertEqual(len(seen), 1)
        r = seen[0]
        self.assertEqual(set(r), {"session_id", "user_id", "class_id", "question_id",
                                  "chosen", "correct", "elapsed", "late", "ts"})
        self.assertEqual((r["user_id"], r["class_id"], r["question_id"]), (42, 3, 7))
        self.assertEqual((r["chosen"], r["correct"], r["late"]), ("Paris", True, False))

    def test_guest_and_no_class_produce_no_rows(self):
        seen = []
        self.play(3, None, seen.append, member=False)   # guest in a class lobby
        self.play(3, 42, seen.append, member=False)     # logged in, not in the class
        self.play(None, 42, seen.append)                # a guest lobby
        self.play(None, None, seen.append, member=False)
        self.assertEqual(seen, [])

    def test_recorder_failure_never_breaks_play_or_loses_the_score(self):
        def boom(_):
            raise RuntimeError("disk full")
        out, host = self.play(3, 42, boom)
        self.assertTrue(out["locked"])
        self.assertGreater(live.state(host["code"])["players"][0]["score"], 0)

    def test_same_account_rejoining_gets_the_same_player(self):
        host = live.host_new(3)
        a = live.join(host["code"], "Ava", 42, True)
        b = live.join(host["code"], "Ava2", 42, True)
        self.assertEqual(a["player_token"], b["player_token"])
        self.assertEqual(len(live.state(host["code"])["players"]), 1)


class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(":memory:")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.conn))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def signup(self, name, role):
        c = Client(self.port)
        st, body = c.call("POST", "/api/register",
                          {"name": name, "password": "secret1", "role": role})
        self.assertEqual(st, 200, body)
        return c

    def test_class_game_end_to_end(self):
        live._lobbies.clear()
        self.signup("first", "student")                 # burn the admin account
        teacher = self.signup("teach", "teacher")
        rival = self.signup("rival", "teacher")
        member = self.signup("stud_a", "student")
        outsider = self.signup("stud_b", "student")
        guest = Client(self.port)

        st, made = teacher.call("POST", "/api/classes", {"name": "Bio"})
        cid, code = made["class"]["id"], made["class"]["code"]
        st, pv = member.call("GET", f"/api/classes/preview?code={code}")
        self.assertIn("answer you picked", pv["note"])    # privacy preview names it
        self.assertIn("none of this", pv["note"])         # guests are not recorded
        member.call("POST", "/api/classes/join", {"code": code})

        # only the class's own teacher can host for it
        self.assertEqual(rival.call("POST", "/api/live/host", {"class_id": cid})[0], 400)
        self.assertEqual(guest.call("POST", "/api/live/host", {"class_id": cid})[0], 401)
        st, host = teacher.call("POST", "/api/live/host", {"class_id": cid})
        self.assertEqual(st, 200)
        self.assertEqual(host["class"]["name"], "Bio")
        lobby = host["code"]

        st, m = member.call("POST", "/api/live/join", {"code": lobby, "name": "Ava"})
        self.assertTrue(m["counts_for_class"])
        self.assertEqual(m["class_name"], "Bio")
        st, o = outsider.call("POST", "/api/live/join", {"code": lobby, "name": "Out"})
        self.assertFalse(o["counts_for_class"])           # logged in, not a member
        self.assertNotIn("class_name", o)
        st, g = guest.call("POST", "/api/live/join", {"code": lobby, "name": "Gus"})
        self.assertFalse(g["counts_for_class"])

        qid = self.conn.execute("SELECT id FROM questions ORDER BY id").fetchone()[0]
        correct = self.conn.execute("SELECT correct FROM questions WHERE id = ?",
                                    (qid,)).fetchone()[0]
        st, _ = guest.call("POST", "/api/live/start", {
            "code": lobby, "host_token": host["host_token"], "ids": [qid]})
        self.assertEqual(st, 200)
        choices = guest.call("GET", f"/api/live/state?code={lobby}")[1]["question"]["choices"]
        right = choices.index(correct)
        for who, tok in ((member, m), (outsider, o), (guest, g)):
            self.assertEqual(who.call("POST", "/api/live/answer", {
                "code": lobby, "player_token": tok["player_token"],
                "choice": right})[0], 200)

        rows = self.conn.execute("SELECT * FROM responses").fetchall()
        self.assertEqual(len(rows), 1)                    # member only
        r = rows[0]
        self.assertEqual((r["class_id"], r["question_id"], r["chosen"], r["correct"]),
                         (cid, qid, correct, 1))

        st, a = teacher.call("GET", f"/api/classes/{cid}/analytics/questions")
        self.assertEqual(st, 200)
        self.assertEqual(a["questions"][0]["question_id"], qid)
        self.assertEqual(a["questions"][0]["attempts"], 1)
        self.assertTrue(a["questions"][0]["insufficient"])
        # everyone else is refused on every view, with the class-not-found error
        for view in ("attention", "questions", "topics", "growth", "participation"):
            url = f"/api/classes/{cid}/analytics/{view}"
            self.assertEqual(teacher.call("GET", url)[0], 200, view)
            for who in (rival, member, outsider):
                self.assertEqual(who.call("GET", url)[0], 400, view)
            self.assertEqual(guest.call("GET", url)[0], 401, view)

    def test_parallel_requests_do_not_trip_the_shared_connection(self):
        """A dashboard fires five requests at once; SQLite must not be misused."""
        from concurrent.futures import ThreadPoolExecutor
        self.signup("first_p", "student")
        t = self.signup("teach3", "teacher")
        cid = t.call("POST", "/api/classes", {"name": "Par"})[1]["class"]["id"]
        views = ["attention", "questions", "topics", "growth", "participation"]

        def hit(i):
            c = Client(self.port)
            c.cookie = t.cookie
            return c.call("GET", f"/api/classes/{cid}/analytics/{views[i % 5]}")[0]
        with ThreadPoolExecutor(max_workers=10) as ex:
            codes = list(ex.map(hit, range(150)))
        self.assertEqual(set(codes), {200})

    def test_topic_is_editable_through_the_bank_api(self):
        self.signup("someone", "student")
        t = self.signup("teach2", "teacher")
        st, made = t.call("POST", "/api/questions", {
            "text": "Cells?", "correct": "Mitosis", "wrong": ["Meiosis"],
            "topic": " Biology "})
        self.assertEqual((st, made["question"]["topic"]), (200, "Biology"))
        st, up = t.call("POST", "/api/questions/update", {
            "id": made["question"]["id"], "text": "Cells?", "correct": "Mitosis",
            "wrong": ["Meiosis"], "topic": ""})
        self.assertEqual(up["question"]["topic"], "")
        self.assertEqual(t.call("POST", "/api/questions", {
            "text": "x", "correct": "a", "wrong": ["b"], "topic": "t" * 41})[0], 400)


class SeedScriptTests(unittest.TestCase):
    SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "scripts", "seed_demo_class.py")
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def run_seed(self, path):
        return subprocess.run([sys.executable, "-B", self.SCRIPT, path], cwd=self.ROOT,
                              capture_output=True, text=True)

    def test_refuses_the_default_database(self):
        before = os.path.exists(os.path.join(self.ROOT, "quizit.db"))
        for arg in ("quizit.db", os.path.join(self.ROOT, "quizit.db")):
            r = self.run_seed(arg)
            self.assertNotEqual(r.returncode, 0, arg)
            self.assertIn("default QuizIt database", r.stdout + r.stderr)
        self.assertEqual(os.path.exists(os.path.join(self.ROOT, "quizit.db")), before)

    def test_refuses_a_database_with_real_accounts(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "real.db")
        conn = db.connect(path)
        auth.register(conn, "real_teacher", "secret1", "teacher")
        conn.close()
        r = self.run_seed(path)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("real accounts", r.stdout + r.stderr)

    def test_seeded_class_renders_every_view_and_is_flagged_synthetic(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "demo.db")
        r = self.run_seed(path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("SYNTHETIC", r.stdout)
        conn = db.connect(path)
        teacher = conn.execute("SELECT * FROM users WHERE name = 'demo_teacher'").fetchone()
        cid = conn.execute("SELECT id FROM classes").fetchone()[0]
        names = [x[0] for x in conn.execute("SELECT name FROM users")]
        self.assertTrue(all(n.startswith("demo_") for n in names))
        a = analytics.attention(conn, teacher, cid)
        self.assertTrue(a["synthetic"])
        self.assertTrue(a["students"] and a["questions"])        # something is flagged
        self.assertTrue(analytics.questions(conn, teacher, cid)["questions"])
        self.assertTrue(analytics.topics(conn, teacher, cid)["topics"])
        g = analytics.growth(conn, teacher, cid)
        self.assertEqual(len(g["sessions"]), 8)
        self.assertIn(g["class_trend"]["state"], ("up", "down", "flat"))
        self.assertTrue(any(s["trend"]["state"] in ("up", "down", "flat")
                            for s in g["students"]))
        self.assertEqual(len(analytics.participation(conn, teacher, cid)["students"]), 12)
        # same seed twice into two files gives the same numbers
        path2 = os.path.join(d, "demo2.db")
        self.assertEqual(self.run_seed(path2).returncode, 0)
        conn2 = db.connect(path2)
        n1 = conn.execute("SELECT COUNT(*), SUM(correct) FROM responses").fetchone()[:]
        n2 = conn2.execute("SELECT COUNT(*), SUM(correct) FROM responses").fetchone()[:]
        self.assertEqual(n1, n2)


class SchemaTests(unittest.TestCase):
    def test_migration_is_additive_and_idempotent(self):
        import sqlite3
        import tempfile
        import os
        d = tempfile.mkdtemp()
        path = os.path.join(d, "old.db")
        old = sqlite3.connect(path)       # a database from before this build
        old.executescript("""
            CREATE TABLE questions (id INTEGER PRIMARY KEY, text TEXT NOT NULL,
              correct TEXT NOT NULL, wrong TEXT NOT NULL,
              seconds INTEGER NOT NULL DEFAULT 15,
              builtin INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
            INSERT INTO questions VALUES (1,'Q','A','["b"]',15,0,1.0);
        """)
        old.commit()
        old.close()
        for _ in range(2):                # run twice: must not fail
            conn = db.connect(path)
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(questions)")]
            self.assertIn("topic", cols)
            conn.close()
        conn = db.connect(path)
        self.assertEqual(conn.execute("SELECT text, topic FROM questions").fetchone()[:],
                         ("Q", None))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
