# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""A separate AI check that a "wrong" answer really is wrong.

The generator can slip up: it may write an answer that is actually correct
("Mars" for "Which planet is red?" is right, "The Red Planet" is too), or a
rewording of the correct answer. So every candidate is fact-checked by a
second, independent model call with its own prompt before a question can be
played. A teacher can also approve or replace answers by hand (Question.approve).
"""
from collections import namedtuple

from . import config
from .llm import ask_json

Verdict = namedtuple("Verdict", "ok reason")


class AnswerVerifier:
    def __init__(self, url=config.OLLAMA_URL, model=config.VERIFIER_MODEL,
                 timeout=config.LLM_TIMEOUT):
        self.url = url
        self.model = model
        self.timeout = timeout

    def check(self, question, correct, candidate):
        """Return Verdict(ok, reason). ok=True means the candidate is safely wrong.

        Raises RuntimeError if the model can't be reached or replies badly, so
        the caller can fall back to teacher review instead of trusting silence.
        """
        prompt = (
            "You are a strict fact checker for a quiz.\n"
            f"Question: {question}\n"
            f"Known correct answer: {correct}\n"
            f"Proposed answer: {candidate}\n"
            "Is the proposed answer ALSO a correct answer to the question, or "
            "does it mean the same thing as the known correct answer? "
            'Reply only with JSON like {"also_correct": false, "reason": "short reason"}.'
        )
        data = ask_json(prompt, self.url, self.model, self.timeout)
        flag = data.get("also_correct")
        if not isinstance(flag, bool):
            raise RuntimeError("Verifier reply had no true/false verdict")
        return Verdict(not flag, str(data.get("reason", ""))[:200])
