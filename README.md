# TestIt / QuizIt

A quiz game for a Raspberry Pi. You give each question and its correct answer;
a local LLM (Ollama) writes believable wrong answers. Players log in, earn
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

## Layout
- `main.py` console demo game
- `quiz/config.py` settings (model, timeouts, points, prices, roll cost)
- `quiz/llm.py` WrongAnswerGenerator, the only file that talks to Ollama
- `quiz/question.py`, `quiz/player.py`, `quiz/game.py` game core
- `quiz/inputs.py` InputSource and ConsoleInput. Add buttons or web input here.
- `quiz/db.py`, `quiz/auth.py` SQLite accounts and sessions (salted scrypt)
- `quiz/powerups.py`, `quiz/outfits.py`, `quiz/leaderboard.py` the points economy
- `quiz/server.py` stdlib web server and JSON API
- `web/` the front page (Start Screen with login, How to Play, live leaderboard)
- `docs/QuizIt-Wireframe.png` / `.svg` flowchart, `docs/wireframe.html` clickable wireframe

## Status
Built: Start Screen (front page), login/register, How to Play, live global
leaderboard, backend for power-ups, outfit rolls and banking.
Not built yet: Join/Lobby, Create Quiz, Play, Results, Profile, Outfit Shop and
Admin screens (buttons show a "coming in the next build" note).
Global leaderboard is per-Pi (SQLite). Syncing to a hosted API is future work.
