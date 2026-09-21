"""A single quiz question."""
import random

from . import config


class Question:
    def __init__(self, text, correct, seconds=config.SECONDS_PER_QUESTION):
        self.text = text
        self.correct = correct
        self.seconds = seconds
        self.choices = []

    def build(self, generator):
        """Fill choices using the generator, then shuffle."""
        wrong = generator.generate(self.text, self.correct)
        self.choices = wrong + [self.correct]
        random.shuffle(self.choices)

    def is_correct(self, choice_index):
        return self.choices[choice_index] == self.correct
