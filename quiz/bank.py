# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""The question bank: a hard-coded starter set that teachers and the admin can edit.

Every question is multiple choice with 2 to 4 choices (1 correct answer plus
1 to 3 wrong ones). Wrong answers here are written by hand, so the bank needs
no LLM. Stored in SQLite so changes survive a restart.
"""
import json
import time

from . import config
from .question import check_wrong

MAX_TEXT = 200
MAX_ANSWER = 80
MAX_TOPIC = 40

# Hard-coded starter bank: (question, correct, [wrong, ...]). Mixed sizes on purpose.
STARTER = [
    ("What is the capital of France?", "Paris", ["Lyon", "Marseille", "Nice"]),
    ("Which planet is known as the Red Planet?", "Mars", ["Venus", "Jupiter", "Mercury"]),
    ("What is 7 x 8?", "56", ["54", "49", "64"]),
    ("What is the chemical formula for water?", "H2O", ["CO2", "HO2"]),
    ("The Sun is a star.", "True", ["False"]),
]


class BankError(Exception):
    pass


def seed(conn):
    """Load the starter bank once per database (not again after a teacher deletes it)."""
    if conn.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    for text, correct, wrong in STARTER:
        conn.execute(
            "INSERT INTO questions (text, correct, wrong, seconds, builtin, created) "
            "VALUES (?, ?, ?, ?, 1, ?)",
            (text, correct, json.dumps(wrong), config.SECONDS_PER_QUESTION, time.time()))
    conn.execute("PRAGMA user_version = 1")
    conn.commit()


def _row(r):
    wrong = json.loads(r["wrong"])
    return {"id": r["id"], "text": r["text"], "correct": r["correct"],
            "wrong": wrong, "choices": len(wrong) + 1,
            "topic": r["topic"] or "",
            "seconds": r["seconds"], "builtin": bool(r["builtin"])}


def list_all(conn):
    return [_row(r) for r in conn.execute("SELECT * FROM questions ORDER BY id")]


def get(conn, qid):
    r = conn.execute("SELECT * FROM questions WHERE id = ?", (qid,)).fetchone()
    if not r:
        raise BankError("No question with that id.")
    return _row(r)


def _clean(text, correct, wrong):
    text = text.strip() if isinstance(text, str) else ""
    correct = correct.strip() if isinstance(correct, str) else ""
    if not text or len(text) > MAX_TEXT:
        raise BankError(f"Question text must be 1-{MAX_TEXT} characters.")
    if not correct or len(correct) > MAX_ANSWER:
        raise BankError(f"The correct answer must be 1-{MAX_ANSWER} characters.")
    if not isinstance(wrong, list):
        raise BankError("Wrong answers must be a list.")
    try:
        wrong = check_wrong(correct, wrong)
    except ValueError as e:
        raise BankError(str(e)) from None
    if any(len(w) > MAX_ANSWER for w in wrong):
        raise BankError(f"Each answer must be at most {MAX_ANSWER} characters.")
    return text, correct, wrong


def _topic(topic):
    topic = topic.strip() if isinstance(topic, str) else ""
    if len(topic) > MAX_TOPIC:
        raise BankError(f"A topic must be at most {MAX_TOPIC} characters.")
    return topic or None


def create(conn, text, correct, wrong, topic=None):
    text, correct, wrong = _clean(text, correct, wrong)
    cur = conn.execute(
        "INSERT INTO questions (text, correct, wrong, topic, seconds, builtin, created) "
        "VALUES (?, ?, ?, ?, ?, 0, ?)",
        (text, correct, json.dumps(wrong), _topic(topic),
         config.SECONDS_PER_QUESTION, time.time()))
    conn.commit()
    return get(conn, cur.lastrowid)


def update(conn, qid, text, correct, wrong, topic=None):
    get(conn, qid)
    text, correct, wrong = _clean(text, correct, wrong)
    conn.execute("UPDATE questions SET text = ?, correct = ?, wrong = ?, topic = ? "
                 "WHERE id = ?",
                 (text, correct, json.dumps(wrong), _topic(topic), qid))
    conn.commit()
    return get(conn, qid)


def delete(conn, qid):
    get(conn, qid)
    conn.execute("DELETE FROM quiz_questions WHERE question_id = ?", (qid,))
    conn.execute("DELETE FROM questions WHERE id = ?", (qid,))
    conn.commit()


def pick(conn, ids=None):
    """Questions to play: the given ids in order, or the whole bank."""
    if ids is None:
        qs = list_all(conn)
    else:
        if not isinstance(ids, list) or not all(
                isinstance(i, int) and not isinstance(i, bool) for i in ids):
            raise BankError("ids must be a list of question ids.")
        qs = [get(conn, i) for i in ids]
    if not qs:
        raise BankError("The question bank is empty. Add a question first.")
    return qs
