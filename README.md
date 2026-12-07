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

## Running and deploying it
| Where | Command | Open |
|---|---|---|
| Raspberry Pi or laptop on the same Wi-Fi | `python -m quiz.server` | `http://<address>:8000` (the host screen shows the address and a QR code) |
| Different port | `QUIZIT_PORT=8080 python -m quiz.server` | `http://<address>:8080` |
| Windows, no install | `run-dev.cmd` | `http://localhost:8000` |

Settings live in `quiz/config.py`: the model (`VERIFIER_MODEL`), the database file (`DB_PATH`, `quizit.db`
in the folder you run from), the player cap (`MAX_PLAYERS`, 60 per lobby; `MAX_LOBBIES`, 30) and the
points and prices. The player cap is 60 by design: larger lobbies were not built or load tested.
Seed a demo class with `python scripts/seed_demo_class.py`.

## Public link for online play (Cloudflare quick tunnel)
Phones on another network (or on a campus Wi-Fi that blocks device-to-device traffic) cannot reach the
laptop's address. A Cloudflare quick tunnel gives the game a public `https` link with no account and no
router changes:
1. Make a copy of the project folder and run the server from the copy, so the public game has its own
   empty `quizit.db` (the link is public; do not expose your real accounts).
2. Start it: `python -m quiz.server`.
3. In a second terminal: `cloudflared tunnel --url http://localhost:8000`. It prints a
   `https://<random-words>.trycloudflare.com` link.
4. Open that link on the host computer. The host screen then builds the QR code and join link from the
   public address, so phones anywhere can join. You can also force an address with `host.html?base=https://...`.
The link works only while the server and the tunnel are both running. It is a test setup, not a permanent
site. Tested on 2026-11-12. On a Windows laptop the first run may need an inbound firewall rule for Python;
a firewall rule alone did not fix phones on campus Wi-Fi, the tunnel did.

## Colour palette and contrast
Colours are CSS variables at the top of `web/style.css`; Settings switches the theme, and high contrast
overrides it. Contrast ratios (WCAG AA needs 4.5:1 for text, 3:1 for control outlines), computed from those values:
| Pair | Dark (default) | Light | Colour-blind safe |
|---|---|---|---|
| Page `bg` / card `surface` | `#0e0a17` / `#1b1429` | `#f6f2fb` / `#ffffff` | `#0a1018` / `#111c28` |
| Text on page | 19.5 | 16.9 | 19.1 |
| Text on card | 17.8 | 18.6 | 17.2 |
| Muted text on card | 10.3 | 9.9 | 11.6 |
| Accent on page | 12.3 | 9.2 | 8.3 |
| Error colour on card | 8.9 | 7.2 | 7.6 |
| Button text on purple (`#522498`; `#0b4f85` for colour-blind safe) | 10.2 | 10.2 | 8.5 |
| Control outline on card (needs 3:1) | 4.9 | 7.6 | 8.2 |
| Answer buttons 1 to 4 (dark text on the colour) | 5.0, 5.7, 10.0, 7.1 | same | 8.4, 8.2, 14.3, 6.2 |
All pairs above meet AA. The answer colours are red, blue, yellow, green (dark and light) and orange, blue,
yellow, pink (colour-blind safe, Okabe-Ito); each button also carries a shape so colour is never the only cue.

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
- `quiz/live.py` live games: lobbies, phases, ranking, awards. `quiz/scores.py` saved scores
  and banking, `quiz/quizzes.py`, `quiz/bank.py`, `quiz/admin.py`, `quiz/analytics.py`
- `web/` the front page plus `host`, `join`, `quizzes`, `questions`, `scores`, `admin`, `teacher`
  pages; shared `settings.js`, `audio.js`, `game-ui.js`, `charts.js`
- `docs/QuizIt-Wireframe.png` / `.svg` flowchart, `docs/QuizIt-All-Screens.png` every
  screen on one sheet, `docs/wireframe.html` clickable wireframe, `docs/PRD.md`

## Playing a game: host, join, music, scores
**Host** (`web/host.html`): a teacher or the admin picks a quiz and, optionally, a class;
anyone else just opens a lobby. The screen shows a QR code (vendored `web/vendor/qrcode.js`,
no CDN) plus the Pi's LAN address and a 6-character code, and a live roster where the host
can remove a player. Start opens the first question; the host presses one button to show the
answer and again for the next question. After each question the screen shows the right answer,
how many picked each choice, and the leaderboard. At the end: a podium, awards, and standings.

**Join** (`web/join.html`): a phone enters the code and a name (a logged-in player is
signed in automatically), picks an avatar, sees who else is in, answers each question with big
buttons, then sees whether they were right, the points, their rank and streak, and finally the
podium and any awards. A refresh puts a player back where they were.

**Scoring:** right and fast scores up to 1,000; an answer in the one grace second after the
timer is "late" (counts as correct, scores 0). Awards: **MVP** (top score), **Sharpshooter**
(most accurate), **Speedster** (quickest right answers), **Streak master** (longest run). Equal
scores share a rank. A logged-in player's score is banked to their account.

**Power-ups** (off by default): a teacher turns them on per class (a checkbox on the host setup screen). Then players can spend game points on *50/50* (two wrong answers crossed out), *time freeze* (+5 seconds) or *double points* (next right answer scores twice), before answering or between questions. Prices depend on rank: the leader pays the most (230 / 150 / 380 for the three), last place the least. Guest games never have them.

**Multiplayer:** up to 30 lobbies at once, up to 60 players each. 60 simulated phones played a
5-question game with no errors (about 67 requests/second, 95th percentile 28 ms on a development PC).

**Music and sound** (`web/audio.js`): all synthesized in the browser (nothing to download):
a calm lobby track, an upbeat question track, a brighter leaderboard track, a podium fanfare,
and effects for right, wrong, countdown, join and reveal. The host screen starts with sound on
(click once, browsers require it); phones start muted.

**Settings** (button on every page, `web/settings.js`): colours (dark purple, light,
colour-blind safe), high contrast, text size 87.5% to 175%, reduce motion, and music and
effects on/off with volume. Saved on the device.

## Teachers and admin
- **Question bank** (`web/questions.html`) and **Quizzes** (`web/quizzes.html`): build, edit,
  delete questions (2 to 4 choices, optional topic) and named quizzes made of them; start a
  quiz from its card.
- **Saved scores** (`web/scores.html`): every finished game's standings, podium, awards and a
  CSV download. Teachers see their own games; the admin sees all.
- **Class dashboard** (`web/teacher.html`): where a class struggles and grows (see the PRD, ANL).
- **Admin panel** (`web/admin.html`): counts, games running now (end or delete), accounts
  (change role, set a password, delete), and a switch to limit hosting to teachers and the
  admin. The first account created on a Pi is the admin.
- The server's LAN IP is auto-detected (`live.local_ip()`) so the QR code works from any
  device on the network. Port is configurable via `QUIZIT_PORT` if 8000 is taken.

## Importing and exporting quizzes
On the Quizzes page (teacher or admin), **Export** downloads a quiz as `<name>.quizit.json`.
**Import a quiz** loads such a file, for example one from a classmate's QuizIt: its questions go
into the question bank (identical ones are reused) and the quiz appears in your list. A quiz with
the same name gets " (2)". The file holds only the quiz name and questions (answers, topic, timer),
no accounts or scores. A QuizIt file with any invalid question is refused and nothing is saved.

**Kahoot:** the same button reads a Kahoot `.xlsx`: the report downloaded after a game, or a
filled-in Kahoot spreadsheet template. Questions QuizIt cannot hold (polls, several correct
answers, more than 4 choices) are skipped and listed. Timers are kept within 5 to 120 seconds.
Old `.xls` reports are not read. Tested with stand-in files, not yet with a real Kahoot download.

## Status
Built: the whole web game (host, join, reveal, leaderboard, podium, awards, music), the admin
tools, quizzes, saved scores, the class dashboard, and the Settings panel. 192 automated tests
(`python -m unittest discover -s tests`) plus a scripted real-browser run.
Not built: the outfit shop and
profile screens, student/teacher home pages, PDF export, and AI-written wrong answers from
the web UI (questions typed in the bank have hand-written answers).
Global leaderboard is per-Pi (SQLite). Syncing to a hosted API is future work.
