# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Classrooms: a teacher's join code, roster, power-up switch and progress report."""
import csv
import io
import re
import secrets
import sqlite3
import time

from . import config

# No 0/O/1/I so a code read aloud or off a board can't be mistyped.
CODE_CHARS = "ACDEFGHJKLMNPQRTUVWXY346789"

# Shown to a student before they join, so they know what the teacher can see.
PRIVACY_NOTE = ("Your teacher will see your display name, your score in this "
                "class's games, how many games you played, and when you last "
                "played. When you log in and answer questions in this class's "
                "live games, your teacher also sees, for each answer: the "
                "question, the answer you picked, whether it was right, how "
                "many seconds it took, and when. Playing as a guest records "
                "none of this. They cannot see your other classes, your "
                "password, or your outfits.")


class ClassError(Exception):
    pass


def _new_code(name):
    prefix = (re.sub(r"[^A-Z]", "", name.upper()) + "CLS")[:3]
    return f"{prefix}-" + "".join(secrets.choice(CODE_CHARS) for _ in range(3))


def normalize_code(code):
    return (code or "").strip().upper().replace(" ", "")


def create_class(conn, teacher, name):
    if teacher["role"] not in ("teacher", "admin"):
        raise ClassError("Only teachers can create classes.")
    name = (name or "").strip()
    if not 1 <= len(name) <= 40:
        raise ClassError("Class name must be 1-40 characters.")
    for _ in range(20):
        try:
            with conn:
                cur = conn.execute(
                    "INSERT INTO classes (teacher_id, name, code, "
                    "powerups_enabled, created) VALUES (?, ?, ?, ?, ?)",
                    (teacher["id"], name, _new_code(name),
                     int(config.POWERUPS_DEFAULT), time.time()))
            return get_class(conn, cur.lastrowid)
        except sqlite3.IntegrityError:
            continue   # code collision, roll a new one
    raise ClassError("Could not make a class code. Try again.")


def get_class(conn, class_id):
    return conn.execute("SELECT * FROM classes WHERE id = ?",
                        (class_id,)).fetchone()


def by_code(conn, code):
    return conn.execute("SELECT c.*, u.name AS teacher_name FROM classes c "
                        "JOIN users u ON u.id = c.teacher_id WHERE c.code = ?",
                        (normalize_code(code),)).fetchone()


def preview(conn, code):
    row = by_code(conn, code)
    if not row:
        raise ClassError("No class has that code.")
    return {"name": row["name"], "teacher": row["teacher_name"],
            "note": PRIVACY_NOTE}


def join(conn, user, code):
    if user["role"] != "student":
        raise ClassError("Only students can join a class.")
    row = by_code(conn, code)
    if not row:
        raise ClassError("No class has that code.")
    with conn:
        conn.execute("INSERT OR IGNORE INTO class_members VALUES (?, ?, ?)",
                     (row["id"], user["id"], time.time()))
    return {"id": row["id"], "name": row["name"]}


def list_for(conn, user):
    """Classes a teacher runs, or a student belongs to."""
    if user["role"] in ("teacher", "admin"):
        rows = conn.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM class_members m "
            "WHERE m.class_id = c.id) AS students FROM classes c "
            "WHERE c.teacher_id = ? ORDER BY c.created DESC",
            (user["id"],)).fetchall()
        return [{"id": r["id"], "name": r["name"], "code": r["code"],
                 "students": r["students"],
                 "powerups_enabled": bool(r["powerups_enabled"])} for r in rows]
    rows = conn.execute(
        "SELECT c.id, c.name, c.powerups_enabled, u.name AS teacher "
        "FROM class_members m JOIN classes c ON c.id = m.class_id "
        "JOIN users u ON u.id = c.teacher_id WHERE m.user_id = ? "
        "ORDER BY m.joined DESC", (user["id"],)).fetchall()
    return [{"id": r["id"], "name": r["name"], "teacher": r["teacher"],
             "powerups_enabled": bool(r["powerups_enabled"])} for r in rows]


def is_member(conn, user_id, class_id):
    return conn.execute("SELECT 1 FROM class_members WHERE class_id = ? AND "
                        "user_id = ?", (class_id, user_id)).fetchone() is not None


def _own(conn, user, class_id):
    """The class, if this user teaches it. Admins may manage any class."""
    row = get_class(conn, class_id)
    if not row or (row["teacher_id"] != user["id"] and user["role"] != "admin"):
        raise ClassError("Class not found.")   # same error either way
    return row


def set_powerups(conn, user, class_id, enabled):
    _own(conn, user, class_id)
    with conn:
        conn.execute("UPDATE classes SET powerups_enabled = ? WHERE id = ?",
                     (1 if enabled else 0, class_id))


def powerups_enabled(conn, class_id):
    """A class's setting. Unknown or no class means the default (off)."""
    row = get_class(conn, class_id) if class_id is not None else None
    return bool(row["powerups_enabled"]) if row else config.POWERUPS_DEFAULT


def report(conn, user, class_id):
    """One row per student: games played, total, best, average and last played."""
    cls = _own(conn, user, class_id)
    rows = conn.execute(
        "SELECT u.name, COUNT(g.id) AS games, COALESCE(SUM(g.score), 0) AS total, "
        "COALESCE(MAX(g.score), 0) AS best, MAX(g.played) AS last "
        "FROM class_members m JOIN users u ON u.id = m.user_id "
        "LEFT JOIN games g ON g.user_id = u.id AND g.class_id = m.class_id "
        "WHERE m.class_id = ? GROUP BY u.id ORDER BY total DESC, u.name",
        (class_id,)).fetchall()
    return {"class": {"id": cls["id"], "name": cls["name"], "code": cls["code"],
                      "powerups_enabled": bool(cls["powerups_enabled"])},
            "students": [{"name": r["name"], "games": r["games"],
                          "total": r["total"], "best": r["best"],
                          "average": round(r["total"] / r["games"]) if r["games"] else 0,
                          "last_played": r["last"]} for r in rows]}


def report_csv(conn, user, class_id):
    data = report(conn, user, class_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["student", "games", "total", "best", "average", "last_played"])
    for s in data["students"]:
        last = (time.strftime("%Y-%m-%d %H:%M", time.localtime(s["last_played"]))
                if s["last_played"] else "")
        w.writerow([s["name"], s["games"], s["total"], s["best"],
                    s["average"], last])
    return buf.getvalue()
