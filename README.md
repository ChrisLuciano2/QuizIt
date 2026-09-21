# TestIt

A simple Kahoot style quiz for a Raspberry Pi. You give each question and its
correct answer. A local LLM (Ollama) makes the wrong answers.

## Setup on the Pi
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:1.5b
python main.py
```
No pip packages needed.

## Layout
- `main.py` demo game
- `quiz/config.py` settings (model, timeouts, points)
- `quiz/llm.py` WrongAnswerGenerator, the only file that talks to Ollama
- `quiz/question.py` Question
- `quiz/player.py` Player
- `quiz/game.py` Game (rounds, scoring, leaderboard)
- `quiz/inputs.py` InputSource and ConsoleInput. Add buttons or web input here.
