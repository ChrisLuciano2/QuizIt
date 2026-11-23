# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Teacher-facing class analytics: where students struggle and where the class grows.

Everything here reads the `responses` table (one row per answer a logged-in class
member gave in a live game) and aggregates in SQL. A number is only shown when it
rests on enough answers (thresholds live in config.py); below that the result says
"insufficient" so a teacher is never handed a misleading percentage.

Accuracy (share of answers that were right) is the growth metric. Score is
speed-weighted, so it is not used here.
"""
import threading

from . import classes, config

_write_lock = threading.Lock()

SYNTHETIC_PREFIX = "demo_"


def record(conn, rec):
    """Persist one answer. Only the fields the dashboard needs, nothing else."""
    with _write_lock:
        conn.execute(
            "INSERT INTO responses (session_id, user_id, class_id, question_id, "
            "chosen, correct, elapsed, late, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rec["session_id"], rec["user_id"], rec["class_id"], rec["question_id"],
             rec["chosen"], int(rec["correct"]), rec["elapsed"], int(rec["late"]),
             rec["ts"]))
        conn.commit()


def _head(conn, user, class_id):
    cls = classes._own(conn, user, class_id)
    synthetic = conn.execute(
        "SELECT 1 FROM class_members m JOIN users u ON u.id = m.user_id "
        "WHERE m.class_id = ? AND u.name LIKE ? LIMIT 1",
        (class_id, SYNTHETIC_PREFIX + "%")).fetchone() is not None
    return {"class": {"id": cls["id"], "name": cls["name"]},
            "synthetic": synthetic,
            "thresholds": {
                "accuracy": config.STRUGGLE_ACCURACY,
                "question_attempts": config.STRUGGLE_MIN_QUESTION_ATTEMPTS,
                "student_answers": config.STRUGGLE_MIN_STUDENT_ANSWERS,
                "session_answers": config.GROWTH_MIN_SESSION_ANSWERS,
                "student_game_answers": config.GROWTH_MIN_STUDENT_GAME_ANSWERS,
                "trend_window": config.TREND_WINDOW}}


def _rate(correct, n):
    return round(correct / n, 4) if n else None


# -- per question ---------------------------------------------------------

_QUESTION_SQL = """
WITH r AS (
    SELECT question_id, elapsed,
           ROW_NUMBER() OVER (PARTITION BY question_id ORDER BY elapsed) AS rn,
           COUNT(*) OVER (PARTITION BY question_id) AS n
    FROM responses WHERE class_id = ?),
med AS (
    SELECT question_id, AVG(elapsed) AS median FROM r
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2) GROUP BY question_id),
agg AS (
    SELECT question_id, COUNT(*) AS attempts, SUM(correct) AS right,
           SUM(late) AS late FROM responses WHERE class_id = ?
    GROUP BY question_id)
SELECT agg.question_id, agg.attempts, agg.right, agg.late, med.median,
       q.text, q.topic
FROM agg JOIN med USING (question_id)
LEFT JOIN questions q ON q.id = agg.question_id
"""


def _question_rows(conn, class_id):
    need = config.STRUGGLE_MIN_QUESTION_ATTEMPTS
    out = []
    for r in conn.execute(_QUESTION_SQL, (class_id, class_id)):
        acc = _rate(r["right"], r["attempts"])
        enough = r["attempts"] >= need
        out.append({
            "question_id": r["question_id"],
            "text": r["text"] if r["text"] is not None else "(question was deleted)",
            "topic": r["topic"] or "",
            "attempts": r["attempts"], "correct": r["right"],
            "accuracy": acc,
            "miss_rate": round(1 - acc, 4) if enough else None,
            "median_seconds": round(r["median"], 1),
            "late_share": _rate(r["late"], r["attempts"]),
            "insufficient": not enough,
            "struggling": enough and acc < config.STRUGGLE_ACCURACY})
    # sufficient first, worst first; insufficient after, most attempts first
    out.sort(key=lambda x: (x["insufficient"],
                            -(x["miss_rate"] or 0), -x["attempts"]))
    return out


def questions(conn, user, class_id):
    head = _head(conn, user, class_id)
    return {**head, "questions": _question_rows(conn, class_id)}


def question_detail(conn, user, class_id, question_id):
    """Distribution across every choice for one question."""
    head = _head(conn, user, class_id)
    rows = conn.execute(
        "SELECT chosen, COUNT(*) AS n, MAX(correct) AS is_right "
        "FROM responses WHERE class_id = ? AND question_id = ? "
        "GROUP BY chosen ORDER BY n DESC, chosen", (class_id, question_id)).fetchall()
    total = sum(r["n"] for r in rows)
    if not total:
        raise classes.ClassError("Class not found.")   # no data for that question
    top_wrong = next((r["chosen"] for r in rows if not r["is_right"]), None)
    q = conn.execute("SELECT text, topic FROM questions WHERE id = ?",
                     (question_id,)).fetchone()
    return {**head, "question": {
        "question_id": question_id,
        "text": q["text"] if q else "(question was deleted)",
        "topic": (q["topic"] or "") if q else "",
        "attempts": total,
        "insufficient": total < config.STRUGGLE_MIN_QUESTION_ATTEMPTS,
        "choices": [{"answer": r["chosen"], "count": r["n"],
                     "share": round(r["n"] / total, 4),
                     "correct": bool(r["is_right"]),
                     "most_chosen_wrong": r["chosen"] == top_wrong}
                    for r in rows]}}


# -- per topic ------------------------------------------------------------

def topics(conn, user, class_id):
    head = _head(conn, user, class_id)
    need = config.STRUGGLE_MIN_QUESTION_ATTEMPTS
    rows = conn.execute(
        "SELECT q.topic AS topic, COUNT(*) AS attempts, SUM(r.correct) AS right, "
        "COUNT(DISTINCT r.question_id) AS qcount "
        "FROM responses r JOIN questions q ON q.id = r.question_id "
        "WHERE r.class_id = ? AND q.topic IS NOT NULL AND q.topic != '' "
        "GROUP BY q.topic", (class_id,)).fetchall()
    out = []
    for r in rows:
        acc = _rate(r["right"], r["attempts"])
        enough = r["attempts"] >= need
        out.append({"topic": r["topic"], "questions": r["qcount"],
                    "attempts": r["attempts"], "accuracy": acc,
                    "miss_rate": round(1 - acc, 4) if enough else None,
                    "insufficient": not enough,
                    "struggling": enough and acc < config.STRUGGLE_ACCURACY})
    out.sort(key=lambda x: (x["insufficient"], -(x["miss_rate"] or 0), x["topic"]))
    return {**head, "topics": out}


# -- who needs attention --------------------------------------------------

def _student_rows(conn, class_id):
    need = config.STRUGGLE_MIN_STUDENT_ANSWERS
    out = []
    for r in conn.execute(
            "SELECT u.name, COUNT(*) AS answers, SUM(r.correct) AS right "
            "FROM responses r JOIN users u ON u.id = r.user_id "
            "WHERE r.class_id = ? GROUP BY r.user_id ORDER BY u.name",
            (class_id,)):
        acc = _rate(r["right"], r["answers"])
        enough = r["answers"] >= need
        out.append({"name": r["name"], "answers": r["answers"],
                    "accuracy": acc, "insufficient": not enough,
                    "struggling": enough and acc < config.STRUGGLE_ACCURACY})
    return out


def attention(conn, user, class_id):
    head = _head(conn, user, class_id)
    students = _student_rows(conn, class_id)
    qs = _question_rows(conn, class_id)
    return {**head,
            "students": sorted((s for s in students if s["struggling"]),
                               key=lambda s: s["accuracy"]),
            "questions": [q for q in qs if q["struggling"]],
            "students_tracked": len(students),
            "students_insufficient": sum(1 for s in students if s["insufficient"]),
            "questions_tracked": len(qs),
            "questions_insufficient": sum(1 for q in qs if q["insufficient"])}


# -- growth ---------------------------------------------------------------

def _window_accuracy(rows):
    n = sum(r["answers"] for r in rows)
    return _rate(sum(r["right"] for r in rows), n)


def _trend(series, key_n, key_right, window, min_answers, what):
    """Last `window` vs the `window` before it, on pooled accuracy."""
    usable = [s for s in series if s[key_n] >= min_answers]
    need = 2 * window
    if len(usable) < need:
        return {"state": "insufficient", "have": len(usable), "need": need,
                "what": what}
    last, before = usable[-window:], usable[-need:-window]
    a = _rate(sum(s[key_right] for s in last), sum(s[key_n] for s in last))
    b = _rate(sum(s[key_right] for s in before), sum(s[key_n] for s in before))
    delta = round(a - b, 4)
    label = ("up" if delta >= config.TREND_DELTA
             else "down" if delta <= -config.TREND_DELTA else "flat")
    return {"state": label, "recent": a, "previous": b, "delta": delta,
            "window": window, "what": what}


def _first_last(series, key_n, key_right, window, min_answers, what):
    """A student's first `window` games against their last `window` games."""
    usable = [g for g in series if g[key_n] >= min_answers]
    need = 2 * window                      # six games, so the two groups never overlap
    if len(usable) < need:
        return {"state": "insufficient", "have": len(usable), "need": need,
                "what": what}
    first, last = usable[:window], usable[-window:]
    b = _rate(sum(g[key_right] for g in first), sum(g[key_n] for g in first))
    a = _rate(sum(g[key_right] for g in last), sum(g[key_n] for g in last))
    delta = round(a - b, 4)
    label = ("up" if delta >= config.TREND_DELTA
             else "down" if delta <= -config.TREND_DELTA else "flat")
    return {"state": label, "recent": a, "previous": b, "delta": delta,
            "window": window, "what": what, "basis": "first_vs_last"}


def growth(conn, user, class_id):
    head = _head(conn, user, class_id)
    window = config.TREND_WINDOW
    sess = conn.execute(
        "SELECT session_id, MIN(ts) AS ts, COUNT(*) AS answers, "
        "SUM(correct) AS right, COUNT(DISTINCT user_id) AS students "
        "FROM responses WHERE class_id = ? GROUP BY session_id ORDER BY ts",
        (class_id,)).fetchall()
    sessions = [{"session_id": s["session_id"], "ts": s["ts"],
                 "answers": s["answers"], "students": s["students"],
                 "accuracy": _rate(s["right"], s["answers"]),
                 "insufficient": s["answers"] < config.GROWTH_MIN_SESSION_ANSWERS}
                for s in sess]
    class_trend = _trend(
        [{"n": s["answers"], "right": s["right"]} for s in sess],
        "n", "right", window, config.GROWTH_MIN_SESSION_ANSWERS, "sessions")

    # one row per student per game they played, in time order
    per = conn.execute(
        "SELECT u.name AS name, r.session_id, MIN(r.ts) AS ts, COUNT(*) AS n, "
        "SUM(r.correct) AS right FROM responses r JOIN users u ON u.id = r.user_id "
        "WHERE r.class_id = ? GROUP BY r.user_id, r.session_id "
        "ORDER BY u.name, ts", (class_id,)).fetchall()
    by_student = {}
    for r in per:
        by_student.setdefault(r["name"], []).append(r)
    students = []
    for name, games in by_student.items():
        usable = [g for g in games
                  if g["n"] >= config.GROWTH_MIN_STUDENT_GAME_ANSWERS]
        t = _first_last([{"n": g["n"], "right": g["right"]} for g in usable],
                        "n", "right", window,
                        config.GROWTH_MIN_STUDENT_GAME_ANSWERS, "games")
        students.append({"name": name, "games": len(usable),
                         "series": [_rate(g["right"], g["n"]) for g in usable],
                         "trend": t})
    return {**head, "sessions": sessions, "class_trend": class_trend,
            "students": students}


# -- participation --------------------------------------------------------

def participation(conn, user, class_id):
    head = _head(conn, user, class_id)
    rep = classes.report(conn, user, class_id)          # existing report data
    live = {r["name"]: r for r in conn.execute(
        "SELECT u.name, COUNT(DISTINCT r.session_id) AS sessions, "
        "COUNT(*) AS answers, MAX(r.ts) AS last "
        "FROM responses r JOIN users u ON u.id = r.user_id "
        "WHERE r.class_id = ? GROUP BY r.user_id", (class_id,))}
    rows = []
    for s in rep["students"]:
        lv = live.get(s["name"])
        rows.append({"name": s["name"], "games": s["games"],
                     "last_played": s["last_played"],
                     "live_sessions": lv["sessions"] if lv else 0,
                     "answers": lv["answers"] if lv else 0,
                     "last_answered": lv["last"] if lv else None})
    return {**head, "students": rows}
