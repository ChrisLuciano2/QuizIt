# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Quiz import and export, so a quiz made on one Pi can be played on another.

A quiz file is plain JSON and holds only the quiz: its name and its questions.
It carries no accounts, scores or database ids. An imported file is untrusted
input, so every question goes through the same checks as one typed into the
bank, and nothing is saved unless the whole file passes.
"""
import json
import re
import time

from . import bank, config, quizzes

FORMAT = "quizit.quiz"
VERSION = 1
MAX_BYTES = 512 * 1024          # room for a full 100-question quiz
MIN_SECONDS, MAX_SECONDS = 5, 120


def export_quiz(conn, user, quiz_id):
    """The quiz as a plain dict. Same access rule as quizzes.get()."""
    name, questions = quizzes.questions_for(conn, user, quiz_id)
    return {"format": FORMAT, "version": VERSION, "name": name,
            "questions": [{"text": q["text"], "correct": q["correct"], "wrong": q["wrong"],
                           "topic": q["topic"], "seconds": q["seconds"]}
                          for q in questions]}


def filename(name):
    """A safe download name: letters, digits and dashes only."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    return f"{slug or 'quiz'}.quizit.json"


def _question(item):
    """One question from a file, cleaned. Raises BankError."""
    if not isinstance(item, dict):
        raise bank.BankError("It is not a question.")
    text, correct, wrong = bank._clean(item.get("text"), item.get("correct"),
                                       _strings(item.get("wrong")))
    seconds = item.get("seconds", config.SECONDS_PER_QUESTION)
    if (not isinstance(seconds, int) or isinstance(seconds, bool)
            or not MIN_SECONDS <= seconds <= MAX_SECONDS):
        raise bank.BankError(
            f"Seconds must be a whole number from {MIN_SECONDS} to {MAX_SECONDS}.")
    return text, correct, json.dumps(wrong), bank._topic(item.get("topic")), seconds


def _strings(wrong):
    if isinstance(wrong, list) and not all(isinstance(w, str) for w in wrong):
        raise bank.BankError("Every wrong answer must be text.")
    return wrong


def _free_name(conn, owner_id, name):
    """`name`, or `name (2)` and so on if this account already has that quiz."""
    taken = {r[0] for r in conn.execute(
        "SELECT name FROM quizzes WHERE owner_id = ?", (owner_id,))}
    candidate, n = name, 1
    while candidate in taken:
        n += 1
        suffix = f" ({n})"
        candidate = name[:quizzes.MAX_NAME - len(suffix)].rstrip() + suffix
    return candidate


def import_quiz(conn, user, data):
    """Add the quiz in `data` for this account. All of it or none of it.

    A question identical to one already in the bank is reused, not copied.
    Returns {"quiz": ..., "added": n, "reused": n}.
    """
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise quizzes.QuizError("That is not a QuizIt quiz file.")
    if data.get("version") != VERSION:
        raise quizzes.QuizError("That quiz file is from a different version of QuizIt.")
    name = data.get("name").strip() if isinstance(data.get("name"), str) else ""
    if not 1 <= len(name) <= quizzes.MAX_NAME:
        raise quizzes.QuizError(f"A quiz name must be 1-{quizzes.MAX_NAME} characters.")
    items = data.get("questions")
    if not isinstance(items, list) or not items:
        raise quizzes.QuizError("That quiz file has no questions.")
    if len(items) > quizzes.MAX_QUESTIONS:
        raise quizzes.QuizError(
            f"A quiz can have at most {quizzes.MAX_QUESTIONS} questions.")

    cleaned = []
    for number, item in enumerate(items, 1):
        try:
            cleaned.append(_question(item))
        except bank.BankError as e:
            raise quizzes.QuizError(f"Question {number}: {e}") from None

    ids, added, reused = [], 0, 0
    with conn:                                      # one transaction
        for row in cleaned:
            found = conn.execute(
                "SELECT id FROM questions WHERE text = ? AND correct = ? AND wrong = ? "
                "AND topic IS ? AND seconds = ?", row).fetchone()
            if found:
                qid = found[0]
                if qid in ids:                      # the file repeats a question
                    continue
                reused += 1
            else:
                qid = conn.execute(
                    "INSERT INTO questions (text, correct, wrong, topic, seconds, "
                    "builtin, created) VALUES (?, ?, ?, ?, ?, 0, ?)",
                    (*row, time.time())).lastrowid
                added += 1
            ids.append(qid)
        quiz_id = conn.execute(
            "INSERT INTO quizzes (owner_id, name, created) VALUES (?, ?, ?)",
            (user["id"], _free_name(conn, user["id"], name), time.time())).lastrowid
        quizzes._set_questions(conn, quiz_id, ids)
    return {"quiz": quizzes._row(conn, quizzes.get(conn, user, quiz_id),
                                 user["role"] == "admin"),
            "added": added, "reused": reused}
