"""Runs the rounds, scoring and leaderboard."""
import time

from . import config


class Game:
    def __init__(self, questions, players, generator, input_source):
        self.questions = questions
        self.players = players
        self.generator = generator
        self.input = input_source

    def points(self, question, elapsed):
        """Faster correct answers earn more, up to MAX_POINTS."""
        half = config.MAX_POINTS / 2
        return int(half + half * max(0, 1 - elapsed / question.seconds))

    def leaderboard(self):
        return sorted(self.players, key=lambda p: p.score, reverse=True)

    def play_question(self, question):
        question.build(self.generator)
        print(f"\n{question.text}")
        for i, choice in enumerate(question.choices):
            print(f"  {i + 1}. {choice}")
        for player in self.players:
            start = time.time()
            pick = self.input.get_answer(player, question)
            elapsed = time.time() - start
            if elapsed <= question.seconds and question.is_correct(pick):
                player.score += self.points(question, elapsed)
                print(f"  {player.name}: correct")
            else:
                print(f"  {player.name}: wrong")

    def run(self):
        for question in self.questions:
            self.play_question(question)
            print("Leaderboard:",
                  [(p.name, p.score) for p in self.leaderboard()])
