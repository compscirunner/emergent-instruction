"""Submission dispositions (CR-004 §6.1, CR4-07, AT4-09).

How a participant chose to respond is recorded separately from the text. A pass is not an
incorrect answer, uncertainty is not a deficit, and a premise challenge is a substantive
contribution. ``not_submitted`` is system-generated (draft or nothing at freeze), never an
answer, and nothing is ever fabricated for it.
"""

from __future__ import annotations

from typing import Literal

Disposition = Literal[
    "answered",
    "uncertain",
    "insufficient_information",
    "question_unclear",
    "premise_challenged",
    "pass",
]
DISPOSITIONS: tuple[str, ...] = (
    "answered",
    "uncertain",
    "insufficient_information",
    "question_unclear",
    "premise_challenged",
    "pass",
)
NOT_SUBMITTED = "not_submitted"

# Text is required to answer, optional for the honest-uncertainty dispositions, ignored on pass.
TEXT_REQUIRED = frozenset({"answered"})
NO_TEXT = frozenset({"pass"})
# Only these are scored against a knowledge rubric. Everything else is counted, never banded.
RUBRIC_SCORED = frozenset({"answered", "uncertain"})

RevisedDisposition = Literal["changed", "retained", "undecided", "pass"]

# Revision is a disposition too (§6.1): keep, change, or remain undecided. No forced consensus.
REVISED_ACTIONS: dict[str, str] = {
    "submit_revised": "changed",
    "unchanged_revised": "retained",
    "undecided_revised": "undecided",
    "abstain_revised": "pass",
}

# Facilitator answers after seeing the lesson and presenter notes (CR-004 §4, AT4-03).
FACILITATOR_EXPOSURE = "facilitator_prepared"
