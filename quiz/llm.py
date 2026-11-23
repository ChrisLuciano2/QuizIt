# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Talks to Ollama. Every request to the model goes through ask_json()."""
import json
import urllib.request

from . import config
from .text import normalize, same_answer


def ask_json(prompt, url, model, timeout):
    """Send a prompt to Ollama and return the reply parsed as a JSON object.

    Raises RuntimeError if the server is down, slow, or replies with anything
    that isn't a JSON object.
    """
    body = json.dumps({"model": model, "prompt": prompt,
                       "format": "json", "stream": False}).encode()
    req = urllib.request.Request(url, body,
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(json.loads(r.read())["response"])
    except Exception as e:
        raise RuntimeError(f"LLM failed: {e}") from e
    if not isinstance(data, dict):
        raise RuntimeError("LLM did not return a JSON object")
    return data


class WrongAnswerGenerator:
    def __init__(self, url=config.OLLAMA_URL, model=config.MODEL,
                 timeout=config.LLM_TIMEOUT):
        self.url = url
        self.model = model
        self.timeout = timeout

    def generate(self, question, correct, n=config.NUM_WRONG_ANSWERS,
                 minimum=None):
        """Return up to n wrong answers, at least `minimum` (default n).

        Raises RuntimeError if the LLM fails or gives too few usable answers.
        These are only candidates: quiz.verify decides whether they are safe
        to show.
        """
        minimum = n if minimum is None else minimum
        prompt = (
            f"Question: {question}\n"
            f"Correct answer: {correct}\n"
            f"Write {n} wrong answers that look believable and are similar in "
            f"length and style to the correct answer. They must be clearly "
            f'incorrect. Reply only with JSON like {{"wrong": ["a", "b", "c"]}}'
        )
        data = ask_json(prompt, self.url, self.model, self.timeout)
        raw = data.get("wrong")
        if not isinstance(raw, list):
            raise RuntimeError("LLM reply had no list of wrong answers")

        seen, wrong = {normalize(correct)}, []
        for w in (str(x).strip() for x in raw):
            key = normalize(w)
            if w and key and key not in seen:
                seen.add(key)
                wrong.append(w)
        if len(wrong) < minimum:
            raise RuntimeError("LLM did not return enough usable wrong answers")
        return wrong[:n]
