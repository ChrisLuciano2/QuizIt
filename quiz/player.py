# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""A player and their score."""


class Player:
    def __init__(self, name, user_id=None):
        self.name = name
        self.user_id = user_id   # set when logged in, so the score is banked
        self.score = 0
        self.active = set()      # power-ups bought for the next question
