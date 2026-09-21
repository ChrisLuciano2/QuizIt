"""Talks to Ollama to make wrong answers."""
import json
import urllib.request

from . import config


class WrongAnswerGenerator:
    def __init__(self, url=config.OLLAMA_URL, model=config.MODEL,
                 timeout=config.LLM_TIMEOUT):
        self.url = url
        self.model = model
        self.timeout = timeout

    def generate(self, question, correct, n=config.NUM_WRONG_ANSWERS):
        """Return n wrong answers. Raises RuntimeError if the LLM fails."""
        prompt = (
            f"Question: {question}\n"
            f"Correct answer: {correct}\n"
            f"Write {n} wrong answers that look believable and are similar in "
            f"length and style to the correct answer. They must be clearly "
            f'incorrect. Reply only with JSON like {{"wrong": ["a", "b", "c"]}}'
        )
        body = json.dumps({"model": self.model, "prompt": prompt,
                           "format": "json", "stream": False}).encode()
        req = urllib.request.Request(self.url, body,
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                text = json.loads(r.read())["response"]
            wrong = [str(w).strip() for w in json.loads(text)["wrong"]]
        except Exception as e:
            raise RuntimeError(f"LLM failed: {e}") from e

        wrong = [w for w in dict.fromkeys(wrong)
                 if w and w.lower() != correct.lower()]
        if len(wrong) < n:
            raise RuntimeError("LLM did not return enough usable wrong answers")
        return wrong[:n]
