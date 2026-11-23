# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Runs the rounds, scoring, power-ups and leaderboard."""
import time

from . import classes, config, leaderboard, powerups

FREEZE_SECONDS = 5


def score_for(seconds_allowed, elapsed):
    """Faster correct answers earn more, up to MAX_POINTS (half for a last-second hit)."""
    half = config.MAX_POINTS / 2
    return int(half + half * max(0, 1 - elapsed / seconds_allowed))


class Game:
    def __init__(self, questions, players, generator, input_source, conn=None,
                 class_id=None, verifier=None, powerups_enabled=None):
        self.questions = questions
        self.players = players
        self.generator = generator
        self.input = input_source
        self.conn = conn   # optional: bank scores into logged-in accounts
        self.class_id = class_id
        self.verifier = verifier   # separate AI that fact-checks wrong answers
        # A class decides for its own games. Anything else uses the default (off),
        # unless the caller says otherwise (the console demo does).
        if class_id is not None and conn:
            self.powerups_enabled = classes.powerups_enabled(conn, class_id)
        elif powerups_enabled is not None:
            self.powerups_enabled = powerups_enabled
        else:
            self.powerups_enabled = config.POWERUPS_DEFAULT

    def points(self, question, elapsed, allowed=None):
        """Faster correct answers earn more, up to MAX_POINTS."""
        return score_for(allowed or question.seconds, elapsed)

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

    def prepare(self, question):
        """Build the question's answers and check them. True if it may be played."""
        if question.status == "draft":
            question.build(self.generator, self.verifier)
        return question.playable()

    def play_question(self, question):
        if not self.prepare(question):
            print(f"\nSkipped (answers not verified): {question.text}")
            return False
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
        return True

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
