# TestIt / QuizIt

A quiz game for a Raspberry Pi. You give each question and its correct answer;
a local LLM (Ollama) writes believable wrong answers, and a second, separate AI
check fact-checks them before a question can be played. Players log in, earn
points, spend them on power-ups mid-game, and bank the rest to unlock outfits.

## Setup on the Pi
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:1.5b
python -m quiz.server        # front page at http://<pi-address>:8000
python main.py               # console demo game
python -m unittest discover -s tests
```
No pip packages needed.

## How points work
- **In-game score** (up to 1,000 per correct answer, faster is more) is spent on
  power-ups before a question: 50/50, time freeze (+5s), double points.
- **Rank-based pricing** (`quiz/powerups.py`): the leader pays 1.5x the base
  price, last place pays 0.6x, linear in between, so a lead can't snowball.
- **Final score is banked** to the account (`quiz/leaderboard.py`). Banked points
  buy outfit rolls (`quiz/outfits.py`, 500 points, play points only). Duplicates
  refund part of the cost.
- **Global leaderboard** ranks by lifetime points earned, so spending never
  lowers your rank. The first account created on a Pi becomes the admin.

## Wrong-answer verification
- The writer asks for 5 candidates; a fixed rule drops disguised copies of the
  correct answer; a separate fact-checker call (`quiz/verify.py`, model set by
  `VERIFIER_MODEL` in `quiz/config.py`) rejects any that are also correct.
- A question plays only if it is **verified** (AI check passed) or **approved**
  (a teacher approved it, replaced the answers, or wrote them). If the checker is
  down or unsure, the question waits for a teacher. It is never treated as a pass.
- `REQUIRE_TEACHER_REVIEW = True` makes teacher approval mandatory.
- Real-model check on `llama3.2:3b`: the checker passed one answer that was
  actually correct, so keep teacher review for open-ended questions. Details in
  `docs/PRD.md` section 14.

## Classes (teachers and students)
- Role (student or teacher) is chosen at sign-up.
- A teacher creates a class and gets a code like `MAT-4KQ`. Students join with
  it (several classes allowed) and are shown what the teacher can see first.
- The teacher's report lists games, total, best and average per student, and
  exports as CSV. It only counts games played in that class, and a 0-point
  game still counts as played.
- **Power-ups are off by default** (instructor requirement). A teacher turns them
  on per class. The game engine enforces it (`powerups.buy(..., enabled=False)`
  raises), so hiding the bar isn't the only guard.
- Teachers can only read and change their own classes.

## Layout
- `main.py` console demo game
- `quiz/config.py` settings (model, timeouts, points, prices, roll cost)
- `quiz/llm.py` WrongAnswerGenerator and `ask_json()`, the only code that calls Ollama
- `quiz/verify.py` AnswerVerifier (the separate fact-check), `quiz/text.py` answer matching
- `quiz/question.py`, `quiz/player.py`, `quiz/game.py` game core
- `quiz/inputs.py` InputSource and ConsoleInput. Add buttons or web input here.
- `quiz/db.py`, `quiz/auth.py` SQLite accounts and sessions (salted scrypt)
- `quiz/classes.py` class codes, joining, per-class power-up switch, reports
- `quiz/powerups.py`, `quiz/outfits.py`, `quiz/leaderboard.py` the points economy
- `quiz/server.py` stdlib web server and JSON API
- `web/` the front page (Start Screen with login, How to Play, live leaderboard)
- `docs/QuizIt-Wireframe.png` / `.svg` flowchart, `docs/QuizIt-All-Screens.png` every
  screen on one sheet, `docs/wireframe.html` clickable wireframe, `docs/PRD.md`

## Live lobby: host a game, join by QR or code
`quiz/live.py` is a single in-memory lobby (one device, one game at a time) for
guests with no account:
- `web/host.html`: starts a lobby, shows a QR code (vendored `web/vendor/qrcode.js`,
  no CDN, works offline) plus the LAN IP/code as a fallback, live player list via
  polling, and an "End game" button that reveals a branded results screen.
- `web/join.html`: enter/scan the code, name, pick an avatar (shared renderer in
  `web/avatar.js`), then waits and flips to the same results screen when the
  host ends the game.
- Play (actual question rounds) isn't built yet, so ending a lobby assigns demo
  scores just to populate the results screen — real scoring comes with Play.
- The server's LAN IP is auto-detected (`live.local_ip()`) so the QR code works
  from any device on the network, not just the host's own browser.
- Port is configurable via `QUIZIT_PORT` if 8000 is already taken.

## Status
Built: front page with a login/register, How to Play, live global leaderboard,
and an entrance animation; a working host/join flow (branding, avatar
selection, QR/code connection, branded end screen) ahead of Play itself.
Backend and API for power-ups, outfit rolls, banking, classes, answer
verification, and the live lobby (56 tests, including real HTTP checks, a fake
Ollama server, and the lobby's join/host/end logic).
Next: the actual Play screen (question rounds, real scoring), then split the
front page into landing / Student Home / Teacher Home, Create Quiz, Profile,
Outfit Shop and dashboards.
Global leaderboard is per-Pi (SQLite). Syncing to a hosted API is future work.
