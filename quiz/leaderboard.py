"""Global leaderboard, ranked by lifetime points so spending never drops you."""
import time


def bank_score(conn, user_id, score):
    """Add a finished game's score to the account and the game history."""
    if score <= 0:
        return
    with conn:
        conn.execute("UPDATE users SET points = points + ?, "
                     "lifetime = lifetime + ? WHERE id = ?",
                     (score, score, user_id))
        conn.execute("INSERT INTO games (user_id, score, played) "
                     "VALUES (?, ?, ?)", (user_id, score, time.time()))


def top(conn, limit=10):
    rows = conn.execute(
        "SELECT name, lifetime, outfit FROM users WHERE lifetime > 0 "
        "ORDER BY lifetime DESC, id ASC LIMIT ?", (limit,)).fetchall()
    return [{"rank": i + 1, "name": r["name"], "points": r["lifetime"],
             "outfit": r["outfit"]} for i, r in enumerate(rows)]
