# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Quizzes: a named, ordered set of bank questions a teacher or admin can start as a game.

Build, edit, delete and start. A quiz belongs to the account that made it; the admin may
manage any quiz. Deleting a bank question removes it from every quiz (see bank.delete).
"""
import time

from . import bank

MAX_NAME = 60
MAX_QUESTIONS = 100


class QuizError(Exception):
    pass


def _clean(conn, name, question_ids):
    name = name.strip() if isinstance(name, str) else ""
    if not 1 <= len(name) <= MAX_NAME:
        raise QuizError(f"A quiz name must be 1-{MAX_NAME} characters.")
    if (not isinstance(question_ids, list) or not question_ids
            or not all(isinstance(i, int) and not isinstance(i, bool) for i in question_ids)):
        raise QuizError("Pick at least one question.")
    ids = list(dict.fromkeys(question_ids))          # drop repeats, keep order
    if len(ids) > MAX_QUESTIONS:
        raise QuizError(f"A quiz can have at most {MAX_QUESTIONS} questions.")
    have = {r[0] for r in conn.execute(
        f"SELECT id FROM questions WHERE id IN ({','.join('?' * len(ids))})", ids)}
    if len(have) != len(ids):
        raise QuizError("One of those questions no longer exists.")
    return name, ids


def _row(conn, r, with_owner):
    ids = [x[0] for x in conn.execute(
        "SELECT question_id FROM quiz_questions WHERE quiz_id = ? ORDER BY pos", (r["id"],))]
    out = {"id": r["id"], "name": r["name"], "question_ids": ids,
           "questions": len(ids), "created": r["created"]}
    if with_owner:
        out["owner"] = r["owner_name"]
    return out


def list_quizzes(conn, user):
    admin = user["role"] == "admin"
    rows = conn.execute(
        "SELECT q.*, u.name AS owner_name FROM quizzes q JOIN users u ON u.id = q.owner_id "
        + ("" if admin else "WHERE q.owner_id = ? ") + "ORDER BY q.created DESC",
        () if admin else (user["id"],)).fetchall()
    return [_row(conn, r, admin) for r in rows]


def get(conn, user, quiz_id):
    r = conn.execute("SELECT q.*, u.name AS owner_name FROM quizzes q "
                     "JOIN users u ON u.id = q.owner_id WHERE q.id = ?",
                     (quiz_id,)).fetchone()
    if not r or (r["owner_id"] != user["id"] and user["role"] != "admin"):
        raise QuizError("Quiz not found.")          # same error either way
    return r


def _set_questions(conn, quiz_id, ids):
    conn.execute("DELETE FROM quiz_questions WHERE quiz_id = ?", (quiz_id,))
    conn.executemany("INSERT INTO quiz_questions (quiz_id, question_id, pos) VALUES (?, ?, ?)",
                     [(quiz_id, qid, i) for i, qid in enumerate(ids)])


def create(conn, user, name, question_ids):
    name, ids = _clean(conn, name, question_ids)
    with conn:
        cur = conn.execute("INSERT INTO quizzes (owner_id, name, created) VALUES (?, ?, ?)",
                           (user["id"], name, time.time()))
        _set_questions(conn, cur.lastrowid, ids)
    return _row(conn, get(conn, user, cur.lastrowid), user["role"] == "admin")


def update(conn, user, quiz_id, name, question_ids):
    get(conn, user, quiz_id)
    name, ids = _clean(conn, name, question_ids)
    with conn:
        conn.execute("UPDATE quizzes SET name = ? WHERE id = ?", (name, quiz_id))
        _set_questions(conn, quiz_id, ids)
    return _row(conn, get(conn, user, quiz_id), user["role"] == "admin")


def delete(conn, user, quiz_id):
    get(conn, user, quiz_id)
    with conn:
        conn.execute("DELETE FROM quiz_questions WHERE quiz_id = ?", (quiz_id,))
        conn.execute("DELETE FROM quizzes WHERE id = ?", (quiz_id,))


def questions_for(conn, user, quiz_id):
    """(quiz name, the bank questions in order) for a game. Same access rule as get()."""
    quiz = get(conn, user, quiz_id)
    out = []
    for r in conn.execute("SELECT question_id FROM quiz_questions WHERE quiz_id = ? "
                          "ORDER BY pos", (quiz_id,)):
        try:
            out.append(bank.get(conn, r[0]))
        except bank.BankError:
            continue
    if not out:
        raise QuizError("That quiz has no questions left. Edit it first.")
    return quiz["name"], out
