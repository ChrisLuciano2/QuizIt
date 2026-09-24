"""Settings in one place."""
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5:1.5b"
LLM_TIMEOUT = 60
SECONDS_PER_QUESTION = 15
MAX_POINTS = 1000
NUM_WRONG_ANSWERS = 3

# Accounts, points and the shop
DB_PATH = "quizit.db"
SESSION_DAYS = 14
PORT = 8000
GACHA_COST = 500
POWERUP_BASE_PRICES = {"fifty_fifty": 150, "time_freeze": 100, "double_points": 250}
PRICE_MIN_MULT = 0.6   # last place pays 60% of base
PRICE_MAX_MULT = 1.5   # leader pays 150% of base
