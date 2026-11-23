# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""End-to-end checks of the class API over real HTTP (in-memory database)."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from quiz import db, leaderboard
from quiz.server import make_handler


class Client:
    def __init__(self, port):
        self.port, self.cookie = port, None

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        headers = {"Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        c.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = c.getresponse()
        raw = r.read()
        sc = r.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        ctype = r.getheader("Content-Type", "")
        return r.status, (json.loads(raw) if "json" in ctype else raw.decode())


class ClassApiTests(unittest.TestCase):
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

    def test_full_flow(self):
        Client(self.port)                       # first account = admin, so burn it
        self.signup("owner", "student")
        teacher = self.signup("teach", "teacher")
        rival = self.signup("rival", "teacher")
        stud = self.signup("stud_a", "student")

        st, me = teacher.call("GET", "/api/me")
        self.assertEqual(me["user"]["role"], "teacher")
        st, made = teacher.call("POST", "/api/classes", {"name": "Bio"})
        self.assertEqual(st, 200)
        code, cid = made["class"]["code"], made["class"]["id"]

        # student can't create a class; sees the privacy note before joining
        self.assertEqual(stud.call("POST", "/api/classes", {"name": "x"})[0], 400)
        st, pv = stud.call("GET", f"/api/classes/preview?code={code.lower()}")
        self.assertEqual((st, pv["teacher"]), (200, "teach"))
        self.assertIn("cannot see your other classes", pv["note"])
        self.assertEqual(stud.call("POST", "/api/classes/join", {"code": code})[0], 200)

        # logged-out and wrong-teacher access is refused
        self.assertEqual(Client(self.port).call("GET", "/api/classes")[0], 401)
        self.assertEqual(rival.call("GET", f"/api/classes/{cid}/report")[0], 400)
        self.assertEqual(stud.call("GET", f"/api/classes/{cid}/report")[0], 400)
        self.assertEqual(rival.call("POST", "/api/classes/powerups",
                                    {"id": cid, "enabled": False})[0], 400)

        # power-ups start off for a new class
        self.assertFalse(teacher.call("GET", "/api/classes")[1]["classes"][0]["powerups_enabled"])

        # teacher report + csv + switch
        uid = self.conn.execute("SELECT id FROM users WHERE name='stud_a'").fetchone()[0]
        leaderboard.bank_score(self.conn, uid, 700, cid)
        st, rep = teacher.call("GET", f"/api/classes/{cid}/report")
        self.assertEqual(rep["students"][0]["total"], 700)
        st, csv_text = teacher.call("GET", f"/api/classes/{cid}/report.csv")
        self.assertIn("stud_a,1,700,700,700", csv_text)
        self.assertEqual(teacher.call("POST", "/api/classes/powerups",
                                      {"id": cid, "enabled": "false"})[0], 400)  # must be a real bool
        self.assertEqual(teacher.call("POST", "/api/classes/powerups",
                                      {"id": cid, "enabled": True})[0], 200)
        st, mine = stud.call("GET", "/api/classes")
        self.assertTrue(mine["classes"][0]["powerups_enabled"])
        self.assertNotIn("code", mine["classes"][0])   # students never get the code list


if __name__ == "__main__":
    unittest.main()
