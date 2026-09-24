"""SQLite storage for accounts, points, outfits and scores."""
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    salt BLOB NOT NULL,
    pw_hash BLOB NOT NULL,
    role TEXT NOT NULL DEFAULT 'player',
    points INTEGER NOT NULL DEFAULT 0,      -- spendable balance (outfit rolls)
    lifetime INTEGER NOT NULL DEFAULT 0,    -- total ever earned, ranks the global board
    outfit TEXT NOT NULL DEFAULT 'classic',
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory (
    user_id INTEGER NOT NULL REFERENCES users(id),
    outfit_id TEXT NOT NULL,
    PRIMARY KEY (user_id, outfit_id)
);
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    score INTEGER NOT NULL,
    played REAL NOT NULL
);
"""


def connect(path=None):
    conn = sqlite3.connect(path or config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn
