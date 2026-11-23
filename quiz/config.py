# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Settings in one place."""
import os

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5:1.5b"
LLM_TIMEOUT = 60
SECONDS_PER_QUESTION = 15
MAX_POINTS = 1000
NUM_WRONG_ANSWERS = 3   # what the AI writer aims for (a full 4-choice question)

# One question type: multiple choice with 2 to 4 selections (1 correct + the rest wrong)
MIN_CHOICES = 2

# Class dashboard: a question or student is "struggling" below this share correct,
# but only once there are enough answers to say so.
STRUGGLE_ACCURACY = 0.5
STRUGGLE_MIN_QUESTION_ATTEMPTS = 5
STRUGGLE_MIN_STUDENT_ANSWERS = 10
GROWTH_MIN_SESSION_ANSWERS = 5       # a game session needs this many answers to chart
GROWTH_MIN_STUDENT_GAME_ANSWERS = 3  # a student's game needs this many to count
TREND_WINDOW = 3                     # last 3 games vs the 3 before
TREND_DELTA = 0.05                   # a change under 5 points is "flat"
MAX_CHOICES = 4

# Live games
MAX_PLAYERS = 60            # per lobby
MAX_LOBBIES = 30            # lobbies alive at once on one Pi
LOBBY_LIFETIME = 3 * 3600   # a lobby nobody ended is dropped after this
ENDED_KEEP = 3600           # an ended lobby stays readable for this long
ANSWER_GRACE = 1.0          # seconds after the timer in which an answer still counts as late
STREAK_FOR_AWARD = 3        # best streak needed for the streak award
AWARD_MIN_ANSWERED = 3      # answers needed before accuracy/speed awards
AWARD_MIN_CORRECT = 2       # correct answers needed before the speed award
MIN_WRONG = MIN_CHOICES - 1
MAX_WRONG = MAX_CHOICES - 1

# Accounts, points and the shop
DB_PATH = "quizit.db"
SESSION_DAYS = 14
PORT = int(os.environ.get("QUIZIT_PORT", 8000))  # override if 8000 is taken
GACHA_COST = 500
POWERUP_BASE_PRICES = {"fifty_fifty": 150, "time_freeze": 100, "double_points": 250}
PRICE_MIN_MULT = 0.6   # last place pays 60% of base
PRICE_MAX_MULT = 1.5   # leader pays 150% of base

# Power-ups are off unless a teacher turns them on (instructor requirement)
POWERUPS_DEFAULT = False

# Wrong-answer verification. A separate model call fact-checks each candidate.
# Use a different model here if the Pi has the memory for two.
VERIFIER_MODEL = MODEL
VERIFY_SPARES = 2            # extra candidates so rejects can be replaced
REQUIRE_TEACHER_REVIEW = False   # True: AI verification alone is not enough
