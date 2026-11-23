# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Wrong-answer generation, the separate AI verifier, and the review rules."""
import io
import json
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from quiz import config, db
from quiz.game import Game
from quiz.inputs import InputSource
from quiz.llm import WrongAnswerGenerator
from quiz.player import Player
from quiz.question import Question
from quiz.text import normalize, same_answer
from quiz.verify import AnswerVerifier, Verdict


class FakeOllama(ThreadingHTTPServer):
    """Speaks Ollama's /api/generate. `script(prompt)` returns the model's JSON."""

    def __init__(self, script):
        self.script, self.prompts = script, []

        class H(BaseHTTPRequestHandler):
            def do_POST(h):
                prompt = json.loads(h.rfile.read(int(h.headers["Content-Length"])))["prompt"]
                self.prompts.append(prompt)
                reply = self.script(prompt)
                data = json.dumps({"response": reply if isinstance(reply, str) else json.dumps(reply)}).encode()
                h.send_response(200)
                h.send_header("Content-Length", str(len(data)))
                h.end_headers()
                h.wfile.write(data)

            def log_message(h, *a):
                pass

        super().__init__(("127.0.0.1", 0), H)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}/api/generate"


class StubGen:
    def __init__(self, wrong=None, fail=False):
        self.wrong, self.fail = wrong or ["x", "y", "z", "w", "v"], fail

    def generate(self, q, c, n=3, minimum=None):
        if self.fail:
            raise RuntimeError("model down")
        return self.wrong[:n]


class StubVerifier:
    def __init__(self, bad=(), down=False):
        self.bad, self.down, self.calls = set(bad), down, 0

    def check(self, q, c, cand):
        self.calls += 1
        if self.down:
            raise RuntimeError("model down")
        return Verdict(cand not in self.bad, "flagged" if cand in self.bad else "fine")


class TextTests(unittest.TestCase):
    def test_normalize_catches_disguised_duplicates(self):
        for other in ("paris", "PARIS.", "  The Paris ", "Pàris"):
            self.assertTrue(same_answer("Paris", other), other)
        self.assertFalse(same_answer("Paris", "Lyon"))
        self.assertEqual(normalize("An apple, a day!"), "apple a day")

    def test_a_lone_article_is_still_an_answer(self):
        self.assertEqual(normalize("A"), "a")
        self.assertFalse(same_answer("A", "B"))
        self.assertFalse(same_answer("A", "The"))
        srv = FakeOllama(lambda p: {"wrong": ["A", "C", "D"]})
        self.addCleanup(srv.shutdown)
        self.assertEqual(WrongAnswerGenerator(url=srv.url).generate("Which letter?", "B"), ["A", "C", "D"])


class GeneratorTests(unittest.TestCase):
    def test_filters_duplicates_and_disguised_correct_answer(self):
        srv = FakeOllama(lambda p: {"wrong": ["Lyon", "lyon", "PARIS.", "Nice", "", "Lille", "Rome"]})
        self.addCleanup(srv.shutdown)
        got = WrongAnswerGenerator(url=srv.url).generate("Capital of France?", "Paris", n=5, minimum=3)
        self.assertEqual(got, ["Lyon", "Nice", "Lille", "Rome"])

    def test_too_few_usable_answers_raises(self):
        srv = FakeOllama(lambda p: {"wrong": ["Paris", "paris"]})
        self.addCleanup(srv.shutdown)
        with self.assertRaises(RuntimeError):
            WrongAnswerGenerator(url=srv.url).generate("q", "Paris")

    def test_garbage_reply_raises_runtime_error(self):
        for reply in ("not json", [1, 2, 3], {"wrong": "Lyon"}):
            srv = FakeOllama(lambda p, r=reply: r)
            self.addCleanup(srv.shutdown)
            with self.assertRaises(RuntimeError):
                WrongAnswerGenerator(url=srv.url).generate("q", "Paris")

    def test_server_down_raises_runtime_error(self):
        with self.assertRaises(RuntimeError):
            WrongAnswerGenerator(url="http://127.0.0.1:9/api/generate", timeout=1).generate("q", "a")


class VerifierTests(unittest.TestCase):
    def test_separate_prompt_and_parsed_verdicts(self):
        def script(prompt):
            return {"also_correct": "Red Planet" in prompt, "reason": "it is another name"}
        srv = FakeOllama(script)
        self.addCleanup(srv.shutdown)
        v = AnswerVerifier(url=srv.url, model="checker-model")
        ok = v.check("Which planet is red?", "Mars", "Venus")
        bad = v.check("Which planet is red?", "Mars", "The Red Planet")
        self.assertTrue(ok.ok)
        self.assertFalse(bad.ok)
        self.assertEqual(bad.reason, "it is another name")
        self.assertIn("strict fact checker", srv.prompts[0])      # not the generator's prompt
        self.assertNotIn("Write 3 wrong answers", srv.prompts[0])

    def test_reply_without_true_false_is_an_error_not_a_pass(self):
        for reply in ({"reason": "?"}, {"also_correct": "no"}, {"also_correct": None}):
            srv = FakeOllama(lambda p, r=reply: r)
            self.addCleanup(srv.shutdown)
            with self.assertRaises(RuntimeError):
                AnswerVerifier(url=srv.url).check("q", "a", "b")

    def test_verifier_model_is_configured_separately_from_the_generator(self):
        models = []

        class H(BaseHTTPRequestHandler):
            def do_POST(h):
                body = json.loads(h.rfile.read(int(h.headers["Content-Length"])))
                models.append(body["model"])
                data = json.dumps({"response": json.dumps({"also_correct": False, "wrong": ["a", "b", "c"]})}).encode()
                h.send_response(200)
                h.send_header("Content-Length", str(len(data)))
                h.end_headers()
                h.wfile.write(data)

            def log_message(h, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/generate"
        WrongAnswerGenerator(url=url, model="writer-model").generate("q", "z")
        AnswerVerifier(url=url, model="checker-model").check("q", "z", "a")
        self.assertEqual(models, ["writer-model", "checker-model"])


class QuestionReviewTests(unittest.TestCase):
    def test_all_pass_means_verified_and_playable(self):
        q = Question("q", "A")
        q.build(StubGen(), StubVerifier())
        self.assertEqual(q.status, "verified")
        self.assertTrue(q.playable())
        self.assertEqual(len(q.choices), 4)
        self.assertEqual(sorted(q.choices), sorted(["x", "y", "z", "A"]))

    def test_rejected_candidate_is_replaced_by_a_spare(self):
        q = Question("q", "A")
        q.build(StubGen(), StubVerifier(bad={"y"}))
        self.assertEqual(q.status, "verified")
        self.assertNotIn("y", q.choices)
        self.assertIn("w", q.choices)                 # spare took its place
        self.assertFalse([a for a in q.audit if a["answer"] == "y"][0]["ok"])

    def test_too_many_rejects_needs_teacher_review(self):
        q = Question("q", "A")
        q.build(StubGen(), StubVerifier(bad={"x", "y", "z"}))   # only w, v left: 2 < 3
        self.assertEqual(q.status, "needs_review")
        self.assertFalse(q.playable())
        self.assertTrue(q.choices)                    # teacher sees what the AI wrote
        self.assertTrue(any(not a["ok"] and a["reason"] == "flagged" for a in q.audit))

    def test_disguised_correct_answer_never_reaches_the_verifier(self):
        v = StubVerifier()
        q = Question("q", "Paris")
        q.build(StubGen(wrong=["paris.", "Lyon", "Nice", "Lille", "Rome"]), v)
        self.assertNotIn("paris.", q.choices)
        self.assertEqual(q.status, "verified")
        self.assertEqual(v.calls, 3)

    def test_verifier_down_fails_safe(self):
        q = Question("q", "A")
        v = StubVerifier(down=True)
        q.build(StubGen(), v)
        self.assertEqual(q.status, "needs_review")
        self.assertFalse(q.playable())
        self.assertEqual(v.calls, 1)                  # stopped at the first failure
        self.assertIn("unavailable", q.audit[-1]["reason"])

    def test_no_verifier_never_counts_as_verified(self):
        q = Question("q", "A")
        q.build(StubGen(), None)
        self.assertEqual(q.status, "needs_review")
        self.assertFalse(q.playable())

    def test_generator_down_needs_review_instead_of_crashing(self):
        q = Question("q", "A")
        q.build(StubGen(fail=True), StubVerifier())
        self.assertEqual(q.status, "needs_review")
        self.assertEqual(q.choices, [])
        with self.assertRaises(ValueError):           # nothing to approve yet
            q.approve()

    def test_teacher_written_answers_skip_the_ai(self):
        q = Question("q", "A", wrong=["b", "c", "d"])
        q.build(StubGen(fail=True), None)
        self.assertEqual(q.status, "approved")
        self.assertTrue(q.playable())

    def test_teacher_can_approve_or_replace(self):
        q = Question("q", "A")
        q.build(StubGen(), StubVerifier(down=True))
        q.approve()
        self.assertTrue(q.playable())
        q2 = Question("q", "Paris")
        q2.build(StubGen(fail=True), None)
        # 1-3 wrong answers are fine (2-4 choices); none, 4+, repeats are not
        for bad in ([], ["Lyon", "Nice", "paris"], ["Lyon", "Lyon"], [" "],
                    ["a", "b", "c", "d"]):
            with self.assertRaises(ValueError):
                q2.approve(wrong=bad)
        q2.approve(wrong=["Lyon", "Nice", "Lille"])
        self.assertEqual(q2.status, "approved")
        self.assertIn("Lille", q2.choices)

    def test_require_teacher_review_setting(self):
        q = Question("q", "A")
        q.build(StubGen(), StubVerifier())
        self.assertTrue(q.playable())
        self.assertFalse(q.playable(require_teacher_review=True))
        old = config.REQUIRE_TEACHER_REVIEW
        config.REQUIRE_TEACHER_REVIEW = True
        try:
            self.assertFalse(q.playable())
            q.approve()
            self.assertTrue(q.playable())
        finally:
            config.REQUIRE_TEACHER_REVIEW = old


class Bot(InputSource):
    def get_answer(self, p, q, shown):
        return q.choices.index(q.correct)

    def get_purchases(self, p, g):
        return ["double_points"] if p.score >= 300 else []


class GameRuleTests(unittest.TestCase):
    def run_game(self, questions, **kw):
        p = Player("p")
        buf = io.StringIO()
        with redirect_stdout(buf):
            Game(questions, [p], StubGen(), Bot(), **kw).run()
        return p, buf.getvalue()

    def test_unverified_question_is_skipped_not_played(self):
        good, unchecked = Question("good", "A"), Question("unchecked", "B")
        good.build(StubGen(), StubVerifier())
        unchecked.build(StubGen(), StubVerifier(down=True))
        p, out = self.run_game([good, unchecked], verifier=StubVerifier())
        self.assertIn("Skipped (answers not verified): unchecked", out)
        self.assertGreater(p.score, 0)
        self.assertLess(p.score, 1001)                # only one question scored

    def test_game_builds_and_verifies_drafts_itself(self):
        p, out = self.run_game([Question("q", "A")], verifier=StubVerifier())
        self.assertGreater(p.score, 0)
        p2, out2 = self.run_game([Question("q", "A")])   # no verifier: nothing playable
        self.assertEqual(p2.score, 0)
        self.assertIn("Skipped", out2)

    def test_power_ups_off_by_default_without_a_class(self):
        qs = [Question("q1", "A"), Question("q2", "B")]
        p, out = self.run_game(qs, verifier=StubVerifier())
        self.assertNotIn("bought", out)
        self.assertLess(p.score, 2001)                # no double points
        p_on, out_on = self.run_game([Question("q1", "A"), Question("q2", "B")],
                                     verifier=StubVerifier(), powerups_enabled=True)
        self.assertIn("bought double_points", out_on)

    def test_a_class_setting_beats_the_caller_default(self):
        from quiz import auth, classes
        conn = db.connect(":memory:")
        auth.register(conn, "owner", "secret1")
        t = conn.execute("SELECT * FROM users WHERE id = ?",
                         (auth.register(conn, "teach", "secret1", "teacher"),)).fetchone()
        cls = classes.create_class(conn, t, "Bio")
        g = Game([], [], StubGen(), Bot(), conn, cls["id"], powerups_enabled=True)
        self.assertFalse(g.powerups_enabled)          # class is off, so off
        classes.set_powerups(conn, t, cls["id"], True)
        self.assertTrue(Game([], [], StubGen(), Bot(), conn, cls["id"]).powerups_enabled)


if __name__ == "__main__":
    unittest.main()
