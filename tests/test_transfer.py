# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Quiz import and export over real HTTP, including bad and hostile files."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from quiz import bank, db, transfer
from quiz.server import make_handler
from test_manage import World


def quiz_file(**over):
    data = {"format": "quizit.quiz", "version": 1, "name": "Borrowed",
            "questions": [{"text": "2 + 2?", "correct": "4", "wrong": ["3", "5"],
                           "topic": "Math", "seconds": 20}]}
    data.update(over)
    return data


class TransferTests(World):
    def counts(self):
        return tuple(self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                     for t in ("questions", "quizzes", "quiz_questions"))

    def load(self, data, client=None):
        return (client or self.teacher).call("POST", "/api/quizzes/import", {"file": data})

    def download(self, client, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", path, headers={"Cookie": client.cookie or ""})
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()

    def test_round_trip_to_a_fresh_device(self):
        st, made = self.load(quiz_file(name="Café Review: Week 1/2", questions=[
            {"text": "¿Dos más dos?", "correct": "cuatro", "wrong": ["tres"], "seconds": 30},
            {"text": "Sky colour?", "correct": "blue", "wrong": ["red", "green", "pink"]}]))
        self.assertEqual(st, 200, made)
        st, headers, raw = self.download(
            self.teacher, f"/api/quizzes/export?id={made['quiz']['id']}")
        self.assertEqual(st, 200)
        self.assertEqual(headers["Content-Disposition"],
                         'attachment; filename="caf-review-week-1-2.quizit.json"')
        exported = json.loads(raw.decode("utf-8"))
        self.assertEqual([q["seconds"] for q in exported["questions"]], [30, 15])

        other = db.connect(":memory:")                      # a classmate's Pi
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(other))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            other.execute("INSERT INTO users (name, salt, pw_hash, role, created) "
                          "VALUES ('mate', x'00', x'00', 'teacher', 0)")
            user = other.execute("SELECT * FROM users").fetchone()
            out = transfer.import_quiz(other, user, exported)
            self.assertEqual((out["added"], out["reused"]), (2, 0))
            again = transfer.export_quiz(other, user, out["quiz"]["id"])
            self.assertEqual(again, exported)               # nothing lost or changed
        finally:
            srv.shutdown()
            srv.server_close()

    def test_reimport_reuses_questions_and_renames(self):
        data = quiz_file(name="N" * 60)
        first = self.load(data)[1]
        before = self.counts()[0]
        st, second = self.load(data)
        self.assertEqual((st, second["added"], second["reused"]), (200, 0, 1))
        self.assertEqual(self.counts()[0], before)
        self.assertEqual(second["quiz"]["question_ids"], first["quiz"]["question_ids"])
        self.assertEqual(second["quiz"]["name"], "N" * 56 + " (2)")

    def test_repeated_question_in_one_file(self):
        q = {"text": "Only once?", "correct": "yes", "wrong": ["no"]}
        st, out = self.load(quiz_file(questions=[q, q]))
        self.assertEqual((st, out["added"], out["reused"], out["quiz"]["questions"]),
                         (200, 1, 0, 1))

    def test_bad_files_change_nothing(self):
        good = {"text": "Fine?", "correct": "yes", "wrong": ["no"]}

        def second(**over):
            return quiz_file(questions=[good, {**good, "text": "Other?", **over}])

        bad = [None, "x", [], {}, quiz_file(format="other"), quiz_file(version=2),
               quiz_file(name=""), quiz_file(name=7), quiz_file(name="x" * 61),
               quiz_file(questions=[]), quiz_file(questions="q"),
               quiz_file(questions=[good] * 101), quiz_file(questions=[good, "q"]),
               second(text=""), second(text="x" * 201), second(correct=""),
               second(wrong=[]), second(wrong="no"), second(wrong=[1]),
               second(wrong=["a", "b", "c", "d"]), second(wrong=["yes"]),
               second(wrong=["x" * 81]), second(topic="t" * 41), second(seconds=0),
               second(seconds=1000), second(seconds="15"), second(seconds=True)]
        before = self.counts()
        for data in bad:
            st, body = self.load(data)
            self.assertEqual(st, 400, (data, body))
            self.assertTrue(body["error"])
        self.assertEqual(self.counts(), before)
        self.assertIn("Question 2", self.load(second(seconds=0))[1]["error"])

    def test_large_quiz_fits_but_oversize_is_refused(self):
        qs = [{"text": f"{i} " + "é" * 190, "correct": "a" * 80,
               "wrong": ["b" * 80, "c" * 80, "d" * 80]} for i in range(100)]
        st, out = self.load(quiz_file(name="Big", questions=qs))
        self.assertEqual((st, out["quiz"]["questions"]), (200, 100))
        st, _ = self.load(quiz_file(junk="z" * transfer.MAX_BYTES))
        self.assertEqual(st, 400)

    def test_access(self):
        quiz = self.load(quiz_file(name="Private"))[1]["quiz"]
        url = f"/api/quizzes/export?id={quiz['id']}"
        self.assertEqual(self.download(self.guest, url)[0], 401)
        self.assertEqual(self.download(self.kid1, url)[0], 403)
        self.assertEqual(self.download(self.rival, url)[0], 400)
        self.assertEqual(self.download(self.admin, url)[0], 200)
        for query in ("", "?id=", "?id=abc", "?id=-1", "?id=999999", "?id=" + "9" * 30):
            self.assertEqual(self.download(self.teacher, "/api/quizzes/export" + query)[0],
                             400, query)
        self.assertEqual(self.load(quiz_file(), self.guest)[0], 401)
        self.assertEqual(self.load(quiz_file(), self.kid1)[0], 403)

    def test_imported_quiz_plays_with_its_timer(self):
        quiz = self.load(quiz_file(name="Timed", questions=[
            {"text": "Timed one?", "correct": "yes", "wrong": ["no"], "seconds": 45}]))[1]["quiz"]
        host = self.teacher.call("POST", "/api/live/host", {})[1]
        self.guest.call("POST", "/api/live/join", {"code": host["code"], "name": "Gus"})
        st, started = self.teacher.call("POST", "/api/live/start", {
            "code": host["code"], "host_token": host["host_token"], "quiz_id": quiz["id"]})
        self.assertEqual(st, 200, started)
        self.assertEqual((started["question"]["text"], started["question"]["seconds"]),
                         ("Timed one?", 45))


del World            # stop unittest running the imported base class twice

if __name__ == "__main__":
    unittest.main()
