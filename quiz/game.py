"""Runs the rounds, scoring, power-ups and leaderboard."""
import time

from . import classes, config, leaderboard, powerups

FREEZE_SECONDS = 5


class Game:
    def __init__(self, questions, players, generator, input_source, conn=None,
                 class_id=None):
        self.questions = questions
        self.players = players
        self.generator = generator
        self.input = input_source
        self.conn = conn   # optional: bank scores into logged-in accounts
        self.class_id = class_id
        self.powerups_enabled = (classes.powerups_enabled(conn, class_id)
                                 if conn else True)

    def points(self, question, elapsed, allowed=None):
        """Faster correct answers earn more, up to MAX_POINTS."""
        allowed = allowed or question.seconds
        half = config.MAX_POINTS / 2
        return int(half + half * max(0, 1 - elapsed / allowed))

    def leaderboard(self):
        return sorted(self.players, key=lambda p: p.score, reverse=True)

    def shop(self, player):
        """Let a player spend score on power-ups before the question."""
        if not self.powerups_enabled:
            return
        for kind in self.input.get_purchases(player, self):
            try:
                cost = powerups.buy(player, kind, self.players,
                                     self.powerups_enabled)
                print(f"  {player.name} bought {kind} for {cost}")
            except ValueError as e:
                print(f"  {player.name}: {e}")

    def play_question(self, question):
        question.build(self.generator)
        print(f"\n{question.text}")
        for player in self.players:
            self.shop(player)
            shown = list(range(len(question.choices)))
            if "fifty_fifty" in player.active:
                shown = powerups.apply_fifty_fifty(question)
            allowed = question.seconds + (
                FREEZE_SECONDS if "time_freeze" in player.active else 0)
            for i in shown:
                print(f"  {i + 1}. {question.choices[i]}")
            start = time.time()
            pick = self.input.get_answer(player, question, shown)
            elapsed = time.time() - start
            if elapsed <= allowed and question.is_correct(pick):
                earned = self.points(question, elapsed, allowed)
                if "double_points" in player.active:
                    earned *= 2
                player.score += earned
                print(f"  {player.name}: correct (+{earned})")
            else:
                print(f"  {player.name}: wrong")
            player.active.clear()

    def run(self):
        for question in self.questions:
            self.play_question(question)
            print("Leaderboard:",
                  [(p.name, p.score) for p in self.leaderboard()])
        if self.conn:
            for p in self.players:
                if p.user_id:
                    leaderboard.bank_score(self.conn, p.user_id, p.score,
                                          self.class_id)
