# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Registration, login and sessions. Passwords are salted scrypt hashes."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time

from . import config

NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")


class AuthError(Exception):
    pass


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)


ROLES = ("student", "teacher")


def register(conn, name, password, role="student"):
    if not NAME_RE.match(name or ""):
        raise AuthError("Name must be 3-16 letters, numbers or underscores.")
    if len(password or "") < 6:
        raise AuthError("Password must be at least 6 characters.")
    if role not in ROLES:
        raise AuthError("Choose student or teacher.")
    salt = secrets.token_bytes(16)
    # The first account on a fresh Pi is the owner and gets the Admin Panel.
    first = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    try:
        cur = conn.execute(
            "INSERT INTO users (name, salt, pw_hash, role, created) "
            "VALUES (?, ?, ?, ?, ?)",
            (name, salt, _hash(password, salt),
             "admin" if first else role, time.time()))
        conn.execute("INSERT INTO inventory VALUES (?, 'classic')",
                     (cur.lastrowid,))
        conn.commit()
    except sqlite3.IntegrityError:
        raise AuthError("That name is taken.") from None
    return cur.lastrowid


def login(conn, name, password):
    row = conn.execute("SELECT * FROM users WHERE name = ?",
                       (name or "",)).fetchone()
    # Hash even for unknown names so timing doesn't reveal which exist.
    salt = row["salt"] if row else b"\0" * 16
    expected = row["pw_hash"] if row else b"\0" * 64
    ok = hmac.compare_digest(_hash(password or "", salt), expected)
    if not (row and ok):
        raise AuthError("Wrong name or password.")
    return row["id"]


def start_session(conn, user_id):
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                 (token, user_id, time.time() + config.SESSION_DAYS * 86400))
    conn.commit()
    return token


def user_for_token(conn, token):
    if not token:
        return None
    return conn.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token = ? AND s.expires > ?", (token, time.time())).fetchone()


def end_session(conn, token):
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()
