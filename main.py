# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
from quiz import (AnswerVerifier, ConsoleInput, Game, Player, Question,
                  WrongAnswerGenerator)

questions = [
    Question("What is the capital of France?", "Paris"),
    Question("What planet is known as the Red Planet?", "Mars"),
]
players = [Player("Chris"), Player("Sam")]

# Wrong answers are written by one model call and fact-checked by a second.
# Power-ups are off by default; the demo turns them on to show them.
Game(questions, players, WrongAnswerGenerator(), ConsoleInput(),
     verifier=AnswerVerifier(), powerups_enabled=True).run()
