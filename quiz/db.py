# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""SQLite storage for accounts, points, outfits and scores."""
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    salt BLOB NOT NULL,
    pw_hash BLOB NOT NULL,
    role TEXT NOT NULL DEFAULT 'student',   -- student | teacher | admin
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
    played REAL NOT NULL,
    class_id INTEGER REFERENCES classes(id)
);
CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY,
    teacher_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    powerups_enabled INTEGER NOT NULL DEFAULT 0,   -- off until a teacher turns it on
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS class_members (
    class_id INTEGER NOT NULL REFERENCES classes(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    joined REAL NOT NULL,
    PRIMARY KEY (class_id, user_id)
);
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    correct TEXT NOT NULL,
    wrong TEXT NOT NULL,                -- JSON list, 1 to 3 wrong answers
    seconds INTEGER NOT NULL DEFAULT 15,
    builtin INTEGER NOT NULL DEFAULT 0, -- 1 for the hard-coded starter bank
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS responses (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,             -- opaque id of one live game, no personal data
    user_id INTEGER NOT NULL REFERENCES users(id),
    class_id INTEGER NOT NULL REFERENCES classes(id),
    question_id INTEGER,                  -- the bank question (may be deleted later)
    chosen TEXT NOT NULL,                 -- answer text picked (choice order is shuffled)
    correct INTEGER NOT NULL,
    elapsed REAL NOT NULL,                -- seconds from question shown to answer
    late INTEGER NOT NULL DEFAULT 0,
    ts REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_resp_class_q ON responses (class_id, question_id);
CREATE INDEX IF NOT EXISTS idx_resp_class_user ON responses (class_id, user_id, ts);
CREATE INDEX IF NOT EXISTS idx_resp_class_session ON responses (class_id, session_id);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quizzes (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS quiz_questions (
    quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL,
    pos INTEGER NOT NULL,
    PRIMARY KEY (quiz_id, question_id)
);
CREATE TABLE IF NOT EXISTS live_games (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE,      -- same opaque id as responses.session_id
    host_user_id INTEGER,                 -- NULL when a guest hosted
    class_id INTEGER,
    quiz_name TEXT,
    question_count INTEGER NOT NULL,
    players INTEGER NOT NULL,
    started REAL,
    ended REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS live_scores (
    id INTEGER PRIMARY KEY,
    game_id INTEGER NOT NULL REFERENCES live_games(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL,
    name TEXT NOT NULL,                   -- display name only
    user_id INTEGER,                      -- NULL for guests
    score INTEGER NOT NULL,
    answered INTEGER NOT NULL,
    correct INTEGER NOT NULL,
    best_streak INTEGER NOT NULL,
    avg_correct_seconds REAL,
    awards TEXT NOT NULL DEFAULT ''       -- comma list: mvp,sharpshooter,...
);
CREATE INDEX IF NOT EXISTS idx_scores_game ON live_scores (game_id, rank);
CREATE INDEX IF NOT EXISTS idx_games_ended ON live_games (ended);
"""


def connect(path=None):
    conn = sqlite3.connect(path or config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn):
    """Bring a database made by an earlier build up to date."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(games)")]
    if "class_id" not in cols:
        conn.execute("ALTER TABLE games ADD COLUMN class_id INTEGER "
                     "REFERENCES classes(id)")
    qcols = [r["name"] for r in conn.execute("PRAGMA table_info(questions)")]
    if "topic" not in qcols:
        conn.execute("ALTER TABLE questions ADD COLUMN topic TEXT")
    conn.execute("UPDATE users SET role = 'student' WHERE role = 'player'")
    conn.commit()
