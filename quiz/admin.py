# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Admin tools: manage accounts, and the few device-wide settings.

Only the admin (the first account on a Pi) reaches these. The admin's own role can't be
changed or deleted here, so the device can never be left with no admin.
"""
import secrets

from . import auth

SETTINGS = {"host_requires_login": "0"}   # key -> default ("0" off, "1" on)


class AdminError(Exception):
    pass


def get_setting(conn, key):
    if key not in SETTINGS:
        raise AdminError("Unknown setting.")
    r = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return r["value"] if r else SETTINGS[key]


def set_setting(conn, key, value):
    if key not in SETTINGS:
        raise AdminError("Unknown setting.")
    if value not in ("0", "1"):
        raise AdminError("A setting must be on or off.")
    with conn:
        conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def host_requires_login(conn):
    return get_setting(conn, "host_requires_login") == "1"


def list_users(conn):
    rows = conn.execute(
        "SELECT u.id, u.name, u.role, u.points, u.lifetime, u.created, "
        "(SELECT COUNT(*) FROM classes c WHERE c.teacher_id = u.id) AS teaches, "
        "(SELECT COUNT(*) FROM class_members m WHERE m.user_id = u.id) AS member_of, "
        "(SELECT COUNT(*) FROM games g WHERE g.user_id = u.id) AS games "
        "FROM users u ORDER BY u.created, u.id").fetchall()
    return [dict(r) for r in rows]


def _target(conn, actor, user_id):
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise AdminError("Pick an account.")
    t = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not t:
        raise AdminError("No account with that id.")
    if t["id"] == actor["id"] or t["role"] == "admin":
        raise AdminError("The admin account can't be changed or deleted here.")
    return t


def set_role(conn, actor, user_id, role):
    t = _target(conn, actor, user_id)
    if role not in ("student", "teacher"):
        raise AdminError("Choose student or teacher.")
    if role == "student":
        owned = conn.execute("SELECT COUNT(*) FROM classes WHERE teacher_id = ?",
                             (t["id"],)).fetchone()[0]
        if owned:
            raise AdminError("That teacher still has classes. Delete them first.")
    with conn:
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, t["id"]))


def reset_password(conn, actor, user_id, password):
    t = _target(conn, actor, user_id)
    if len(password or "") < 6:
        raise AdminError("Password must be at least 6 characters.")
    salt = secrets.token_bytes(16)
    with conn:
        conn.execute("UPDATE users SET salt = ?, pw_hash = ? WHERE id = ?",
                     (salt, auth._hash(password, salt), t["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (t["id"],))   # log them out


def delete_user(conn, actor, user_id):
    """Remove an account and everything tied to it. Classes must be dealt with first."""
    t = _target(conn, actor, user_id)
    if conn.execute("SELECT 1 FROM classes WHERE teacher_id = ?", (t["id"],)).fetchone():
        raise AdminError("That teacher still has classes. Delete them first.")
    uid = t["id"]
    with conn:
        for sql in ("DELETE FROM sessions WHERE user_id = ?",
                    "DELETE FROM inventory WHERE user_id = ?",
                    "DELETE FROM class_members WHERE user_id = ?",
                    "DELETE FROM responses WHERE user_id = ?",
                    "DELETE FROM games WHERE user_id = ?",
                    "DELETE FROM quiz_questions WHERE quiz_id IN "
                    "(SELECT id FROM quizzes WHERE owner_id = ?)",
                    "DELETE FROM quizzes WHERE owner_id = ?",
                    "UPDATE live_scores SET user_id = NULL WHERE user_id = ?",
                    "UPDATE live_games SET host_user_id = NULL WHERE host_user_id = ?",
                    "DELETE FROM users WHERE id = ?"):
            conn.execute(sql, (uid,))
