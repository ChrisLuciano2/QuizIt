# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Saved scores of finished live games: banking, history, and CSV export.

Only display names are stored for guests. A logged-in player's score is also banked to
their account (so the global leaderboard and the class report move), in one
transaction with the game record: either all of it is saved or none of it is.
"""
import csv
import io


class ScoresError(Exception):
    pass


def save_game(conn, summary):
    """Store a finished game and bank its scores. `summary` comes from live._finish."""
    with conn:
        cur = conn.execute(
            "INSERT INTO live_games (session_id, host_user_id, class_id, quiz_name, "
            "question_count, players, started, ended) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (summary["session_id"], summary["host_user_id"], summary["class_id"],
             summary["quiz_name"], summary["question_count"], summary["players"],
             summary["started"], summary["ended"]))
        gid = cur.lastrowid
        for r in summary["rows"]:
            conn.execute(
                "INSERT INTO live_scores (game_id, rank, name, user_id, score, answered, "
                "correct, best_streak, avg_correct_seconds, awards) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (gid, r["rank"], r["name"], r["user_id"], r["score"], r["answered"],
                 r["correct"], r["best_streak"], r["avg_correct_seconds"],
                 ",".join(r["awards"])))
            if r["user_id"] is not None:       # bank to the account, as a 0-point game too
                score = max(0, r["score"])
                conn.execute("UPDATE users SET points = points + ?, lifetime = lifetime + ? "
                             "WHERE id = ?", (score, score, r["user_id"]))
                conn.execute("INSERT INTO games (user_id, score, played, class_id) "
                             "VALUES (?, ?, ?, ?)",
                             (r["user_id"], score, summary["ended"],
                              summary["class_id"] if r["class_member"] else None))
    return gid


def _visible_sql(user):
    """SQL fragment and params limiting games to what this user may see."""
    if user["role"] == "admin":
        return "1 = 1", ()
    if user["role"] == "teacher":
        return ("(g.host_user_id = ? OR g.class_id IN "
                "(SELECT id FROM classes WHERE teacher_id = ?))", (user["id"], user["id"]))
    return None, ()


def list_games(conn, user, limit=50):
    where, params = _visible_sql(user)
    if where is None:
        raise ScoresError("Game not found.")
    rows = conn.execute(
        "SELECT g.*, c.name AS class_name, h.name AS host_name, "
        "(SELECT s.name FROM live_scores s WHERE s.game_id = g.id ORDER BY s.rank, s.id "
        " LIMIT 1) AS winner, "
        "(SELECT s.score FROM live_scores s WHERE s.game_id = g.id ORDER BY s.rank, s.id "
        " LIMIT 1) AS top_score "
        "FROM live_games g LEFT JOIN classes c ON c.id = g.class_id "
        "LEFT JOIN users h ON h.id = g.host_user_id "
        f"WHERE {where} ORDER BY g.ended DESC LIMIT ?", params + (limit,)).fetchall()
    return [{"id": r["id"], "ended": r["ended"], "quiz": r["quiz_name"] or "Whole bank",
             "class": r["class_name"], "host": r["host_name"] or "Guest",
             "players": r["players"], "questions": r["question_count"],
             "winner": r["winner"], "top_score": r["top_score"]} for r in rows]


def get_game(conn, user, game_id):
    where, params = _visible_sql(user)
    if where is None:
        raise ScoresError("Game not found.")
    g = conn.execute(
        "SELECT g.*, c.name AS class_name, h.name AS host_name FROM live_games g "
        "LEFT JOIN classes c ON c.id = g.class_id LEFT JOIN users h ON h.id = g.host_user_id "
        f"WHERE g.id = ? AND {where}", (game_id,) + params).fetchone()
    if not g:
        raise ScoresError("Game not found.")
    rows = conn.execute("SELECT * FROM live_scores WHERE game_id = ? ORDER BY rank, id",
                        (game_id,)).fetchall()
    return {"game": {"id": g["id"], "ended": g["ended"], "started": g["started"],
                     "quiz": g["quiz_name"] or "Whole bank", "class": g["class_name"],
                     "host": g["host_name"] or "Guest", "players": g["players"],
                     "questions": g["question_count"]},
            "scores": [{"rank": r["rank"], "name": r["name"], "score": r["score"],
                        "answered": r["answered"], "correct": r["correct"],
                        "accuracy": round(r["correct"] / r["answered"], 4) if r["answered"] else None,
                        "best_streak": r["best_streak"],
                        "avg_correct_seconds": r["avg_correct_seconds"],
                        "awards": [a for a in r["awards"].split(",") if a],
                        "account": r["user_id"] is not None} for r in rows]}


def game_csv(conn, user, game_id):
    data = get_game(conn, user, game_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "player", "score", "answered", "correct", "best_streak",
                "avg_correct_seconds", "awards"])
    for s in data["scores"]:
        w.writerow([s["rank"], s["name"], s["score"], s["answered"], s["correct"],
                    s["best_streak"],
                    "" if s["avg_correct_seconds"] is None else s["avg_correct_seconds"],
                    " ".join(s["awards"])])
    return buf.getvalue()
