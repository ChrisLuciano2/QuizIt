# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Global leaderboard, ranked by lifetime points so spending never drops you."""
import time


def bank_score(conn, user_id, score, class_id=None):
    """Record a finished game and add its score to the account.

    A 0-point game is still recorded so teachers see that the student played.
    """
    score = max(0, score)
    with conn:
        conn.execute("UPDATE users SET points = points + ?, "
                     "lifetime = lifetime + ? WHERE id = ?",
                     (score, score, user_id))
        conn.execute("INSERT INTO games (user_id, score, played, class_id) "
                     "VALUES (?, ?, ?, ?)",
                     (user_id, score, time.time(), class_id))


def top(conn, limit=10):
    rows = conn.execute(
        "SELECT name, lifetime, outfit FROM users WHERE lifetime > 0 "
        "ORDER BY lifetime DESC, id ASC LIMIT ?", (limit,)).fetchall()
    return [{"rank": i + 1, "name": r["name"], "points": r["lifetime"],
             "outfit": r["outfit"]} for i, r in enumerate(rows)]
