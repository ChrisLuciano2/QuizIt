# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""A single quiz question and whether its answers are safe to play.

Lifecycle of `status`:
    draft         not built yet
    verified      the separate AI check passed every answer shown
    needs_review  the check failed, was unavailable, or never ran: a teacher
                  must look at `choices` and `audit`, then approve() or edit
    approved      a teacher approved it, or wrote the wrong answers themselves

Only verified (unless REQUIRE_TEACHER_REVIEW) and approved questions can play.
"""
import random

from . import config
from .text import same_answer


def check_wrong(correct, wrong):
    """Clean a hand-written wrong-answer list. Raises ValueError if unusable.

    A question has MIN_CHOICES to MAX_CHOICES choices, so 1 to 3 wrong answers
    beside the correct one, none repeating the correct answer or each other.
    """
    cleaned = [str(w).strip() for w in (wrong or []) if w and str(w).strip()]
    if not config.MIN_WRONG <= len(cleaned) <= config.MAX_WRONG:
        raise ValueError(
            f"A question needs {config.MIN_CHOICES} to {config.MAX_CHOICES} "
            f"choices: give {config.MIN_WRONG} to {config.MAX_WRONG} wrong "
            "answers beside the correct one.")
    for i, w in enumerate(cleaned):
        if same_answer(w, correct) or any(
                same_answer(w, other) for other in cleaned[:i]):
            raise ValueError("Wrong answers must differ from the correct "
                             "answer and from each other.")
    return cleaned


class Question:
    def __init__(self, text, correct, seconds=config.SECONDS_PER_QUESTION,
                 wrong=None):
        """`wrong` lets a teacher supply the wrong answers by hand (no AI)."""
        self.text = text
        self.correct = correct
        self.seconds = seconds
        self.manual_wrong = list(wrong) if wrong else None
        self.choices = []
        self.status = "draft"
        self.audit = []      # [{"answer", "ok", "reason"}] for the teacher

    def build(self, generator=None, verifier=None):
        """Fill and shuffle choices, then set status. Never raises for AI faults."""
        if self.manual_wrong:
            try:
                wrong = check_wrong(self.correct, self.manual_wrong)
            except ValueError as e:
                self.choices, self.status = [], "needs_review"
                self.audit = [{"answer": "", "ok": False, "reason": str(e)}]
                return
            self._set_choices(wrong)
            self.status = "approved"          # a teacher wrote them
            return
        n = config.NUM_WRONG_ANSWERS
        try:
            candidates = generator.generate(
                self.text, self.correct, n=n + config.VERIFY_SPARES, minimum=n)
        except RuntimeError as e:
            self.choices, self.status = [], "needs_review"
            self.audit = [{"answer": "", "ok": False,
                           "reason": f"could not write wrong answers: {e}"}]
            return
        self._verify(candidates, verifier)

    def _verify(self, candidates, verifier):
        n = config.NUM_WRONG_ANSWERS
        passed, self.audit = [], []
        for cand in candidates:
            if same_answer(cand, self.correct):
                self.audit.append({"answer": cand, "ok": False,
                                   "reason": "same as the correct answer"})
                continue
            if verifier is None:
                self.audit.append({"answer": cand, "ok": False,
                                   "reason": "not checked"})
                continue
            try:
                verdict = verifier.check(self.text, self.correct, cand)
            except RuntimeError as e:
                # Fail safe: never treat "couldn't check" as "checked and fine".
                self.audit.append({"answer": cand, "ok": False,
                                   "reason": f"verifier unavailable: {e}"})
                break
            self.audit.append({"answer": cand, "ok": verdict.ok,
                               "reason": verdict.reason})
            if verdict.ok:
                passed.append(cand)
                if len(passed) == n:
                    break
        if len(passed) >= n:
            self._set_choices(passed[:n])
            self.status = "verified"
        else:
            # Show the teacher what we have, unfiltered, to review or replace.
            self._set_choices([c for c in candidates
                               if not same_answer(c, self.correct)][:n])
            self.status = "needs_review"

    def _set_choices(self, wrong):
        self.choices = list(wrong) + [self.correct]
        random.shuffle(self.choices)

    def approve(self, wrong=None):
        """Teacher sign-off. Optionally replace the wrong answers first."""
        if wrong is not None:
            self._set_choices(check_wrong(self.correct, wrong))
        elif not self.choices:
            raise ValueError("Nothing to approve: add the wrong answers.")
        self.status = "approved"

    def playable(self, require_teacher_review=None):
        if require_teacher_review is None:
            require_teacher_review = config.REQUIRE_TEACHER_REVIEW
        if self.status == "approved":
            return True
        return self.status == "verified" and not require_teacher_review

    def is_correct(self, choice_index):
        return self.choices[choice_index] == self.correct
