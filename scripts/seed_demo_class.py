# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""DEV ONLY: fill a database with a clearly synthetic class for the dashboard.

    python scripts/seed_demo_class.py <path-to-a-throwaway.db>

Everything it writes is made up: users are named `demo_*`, the class is called
"DEMO Synthetic Class", and the dashboard shows a "synthetic demo data" banner
for any class with `demo_` members. It will not touch the default database, and
it will not write into any database that already has real (non demo_) accounts.
"""
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from quiz import analytics, auth, bank, classes, config, db  # noqa: E402

PASSWORD = "demo-pass-1"
STUDENTS = ["ava", "ben", "cal", "dee", "eli", "fay", "gus", "hal",
            "ivy", "jo", "kai", "lee"]
# skill = starting chance of a right answer, drift = change per session
PROFILES = {
    "ava": (0.80, 0.01), "ben": (0.35, 0.07),   # ben climbs fast
    "cal": (0.70, 0.02), "dee": (0.30, 0.00),   # dee stays low
    "eli": (0.60, 0.03), "fay": (0.85, -0.04),  # fay slips
    "gus": (0.55, 0.04), "hal": (0.45, 0.05),
    "ivy": (0.75, 0.00), "jo": (0.40, 0.02),
    "kai": (0.65, 0.03), "lee": (0.50, 0.04),
}
# (text, correct, wrong answers, topic, difficulty 0..0.45)
QUESTIONS = [
    ("What is 9 x 7?", "63", ["56", "72", "69"], "Math", 0.25),
    ("What is 144 divided by 12?", "12", ["14", "11"], "Math", 0.05),
    ("What is 15% of 200?", "30", ["15", "20", "35"], "Math", 0.45),
    ("What gas do plants take in?", "Carbon dioxide", ["Oxygen", "Nitrogen"], "Science", 0.10),
    ("Which organ pumps blood?", "Heart", ["Liver", "Lung", "Kidney"], "Science", 0.0),
    ("What is the boiling point of water in C?", "100", ["90", "212", "50"], "Science", 0.30),
    ("What is the capital of Australia?", "Canberra", ["Sydney", "Melbourne", "Perth"], "Geography", 0.45),
    ("Which ocean is the largest?", "Pacific", ["Atlantic", "Indian"], "Geography", 0.05),
    ("Which word is a noun?", "Table", ["Quickly", "Run"], "Language", 0.15),
    ("Pick the correct spelling.", "Necessary", ["Neccessary", "Necesary", "Neccesary"], "Language", 0.35),
]
SESSIONS = 8


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    target = Path(argv[1]).expanduser().resolve()
    defaults = {Path(config.DB_PATH).resolve(), (ROOT / "quizit.db").resolve()}
    if target in defaults or target.name == "quizit.db" and target.parent == ROOT:
        sys.exit("Refusing: that is the default QuizIt database. Pass a throwaway path.")
    conn = db.connect(str(target))
    real = conn.execute(
        "SELECT COUNT(*) FROM users WHERE name NOT LIKE 'demo\\_%' ESCAPE '\\'").fetchone()[0]
    if real:
        sys.exit("Refusing: that database has real accounts. Use a fresh file.")
    if conn.execute("SELECT 1 FROM users WHERE name = 'demo_teacher'").fetchone():
        sys.exit("Refusing: demo data is already in that database.")

    # The first account on a fresh database becomes the admin, so use a demo one.
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        auth.register(conn, "demo_admin", PASSWORD, "student")
    tid = auth.register(conn, "demo_teacher", PASSWORD, "teacher")
    teacher = conn.execute("SELECT * FROM users WHERE id = ?", (tid,)).fetchone()
    cls = classes.create_class(conn, teacher, "DEMO Synthetic Class")

    users = {}
    for n in STUDENTS:
        uid = auth.register(conn, f"demo_{n}", PASSWORD, "student")
        row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        classes.join(conn, row, cls["code"])
        users[n] = uid

    qs = []
    for text, correct, wrong, topic, diff in QUESTIONS:
        q = bank.create(conn, "[DEMO] " + text, correct, wrong, topic)
        qs.append((q, diff))

    rng = random.Random(20261013)       # same data every run
    now = time.time()
    count = 0
    for i in range(SESSIONS):
        session = f"demo-{i + 1:02d}"
        base_ts = now - (SESSIONS - i) * 7 * 86400
        for n in STUDENTS:
            if rng.random() < 0.12:     # not everyone attends every game
                continue
            skill, drift = PROFILES[n]
            for j, (q, diff) in enumerate(qs):
                p = min(0.97, max(0.03, skill + drift * i - diff))
                ok = rng.random() < p
                if ok:
                    chosen = q["correct"]
                else:                   # the first wrong answer is the tempting one
                    chosen = rng.choices(q["wrong"], weights=[5] + [2] * (len(q["wrong"]) - 1))[0]
                elapsed = round(rng.uniform(2.5, 9.0) + diff * 8, 2)
                analytics.record(conn, {
                    "session_id": session, "user_id": users[n], "class_id": cls["id"],
                    "question_id": q["id"], "chosen": chosen, "correct": ok,
                    "elapsed": elapsed, "late": elapsed > q["seconds"],
                    "ts": base_ts + j * 20 + rng.random() * 600})
                count += 1
    print(f"SYNTHETIC demo class written to {target}")
    print(f"  class: {cls['name']} (id {cls['id']}), {len(STUDENTS)} students, "
          f"{len(qs)} questions, {SESSIONS} sessions, {count} responses")
    print(f"  teacher login: demo_teacher / {PASSWORD}")


if __name__ == "__main__":
    main(sys.argv)
