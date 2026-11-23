# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Small text helpers shared by the answer generator and the verifier."""
import re
import unicodedata

_ARTICLES = {"a", "an", "the"}


def normalize(answer):
    """Lower-case, strip accents, punctuation and leading articles.

    "The Paris." and "paris" compare equal, so a model can't slip the correct
    answer back in as a "wrong" one by changing capitals or punctuation.
    """
    text = unicodedata.normalize("NFKD", str(answer))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    words = re.sub(r"[^\w\s]", " ", text).split()
    # Keep a lone article: "A" is a real answer (a letter, a grade), not filler.
    while len(words) > 1 and words[0] in _ARTICLES:
        words.pop(0)
    return " ".join(words)


def same_answer(a, b):
    return normalize(a) == normalize(b)
