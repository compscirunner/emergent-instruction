"""Pedagogical strategy registry (CR-002 §4, CR2-01).

A fixed, typed allowlist. Lessons may enable, disable or tune *known* ids; they cannot add
strategies, prompts or code. The server decides eligibility; a model may only *suggest*
(e.g. a discussion-move tag), and suggestions for disabled strategies are dropped.

Inspired by technique names in Doug Lemov, *Teach Like a Champion 3.0* (Jossey-Bass, 2021).
These are original adaptations, not reproductions of the book's materials or an endorsement.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StrategyId = Literal[
    "independent_draft",
    "clarify_assumption",
    "minimal_scaffold",
    "extension_question",
    "public_reasoning",
    "culture_of_error",
    "human_discourse",
    "peer_route",
    "demonstrated_understanding",
    "independent_retrieval",
    "revision",
    "exit_reflection",
    "collective_reveal",
    "challenge_ai",
]

Actor = Literal["engine", "tutor", "curator", "ui"]


@dataclass(frozen=True)
class StrategyDef:
    id: str
    inspiration: str
    actor: Actor
    phases: tuple[str, ...]
    behaviour: str
    required: bool = False  # cannot be disabled: the product depends on it
    active: bool = True  # False = registered for a later slice, no behaviour yet


REGISTRY: dict[str, StrategyDef] = {
    d.id: d
    for d in [
        StrategyDef(
            "independent_draft",
            "Everybody Writes, Silent Solo, Wait Time",
            "engine",
            ("THINK",),
            "Hide peer and AI output until THINK closes; abstention allowed.",
            required=True,
        ),
        StrategyDef(
            "clarify_assumption",
            "Questioning, Wait Time",
            "tutor",
            ("DIALOGUE",),
            "One focused question; do not answer immediately (ladder level 1).",
        ),
        StrategyDef(
            "minimal_scaffold",
            "Break It Down",
            "tutor",
            ("DIALOGUE",),
            "Smallest useful hint, simpler subproblem or missing prerequisite (levels 2-5).",
        ),
        StrategyDef(
            "extension_question",
            "Stretch It",
            "tutor",
            ("DIALOGUE",),
            "Boundary case, counterexample or tradeoff once understanding is shown.",
        ),
        StrategyDef(
            "public_reasoning",
            "Show Call",
            "curator",
            ("DISCUSSION",),
            "Project one real, consented contribution with a question, not a verdict.",
        ),
        StrategyDef(
            "culture_of_error",
            "Culture of Error",
            "curator",
            ("DISCUSSION",),
            "Anonymised useful mistakes framed as hypotheses to test.",
        ),
        StrategyDef(
            "human_discourse",
            "Batch Process, Habits of Discussion",
            "engine",
            ("DISCUSSION",),
            "Screens-down quiet mode; private tutoring suspended.",
        ),
        StrategyDef(
            "peer_route",
            "Turn and Talk",
            "engine",
            ("DISCUSSION",),
            "Route needs to willing human expertise (CR-001 routing).",
            active=False,
        ),
        StrategyDef(
            "demonstrated_understanding",
            "Replace Self-Report",
            "tutor",
            ("DIALOGUE",),
            "Ask for explanation, prediction or application, not 'do you get it?'.",
        ),
        StrategyDef(
            "independent_retrieval",
            "Retrieval Practice",
            "engine",
            ("THINK",),
            "Retrieval rounds: no AI, no reference answers, recorded separately.",
        ),
        StrategyDef(
            "revision",
            "Regular Revision",
            "engine",
            ("REVISE",),
            "Keep every answer stage; revisions are human-authored.",
            required=True,
        ),
        StrategyDef(
            "exit_reflection",
            "Exit Ticket",
            "engine",
            ("REFLECT",),
            "Short independent closing question.",
            active=False,
        ),
        StrategyDef(
            "collective_reveal",
            "Joy Factor",
            "curator",
            ("DISCUSSION",),
            "Playful anonymous aggregate reveal; never individual rankings.",
        ),
        StrategyDef(
            "challenge_ai",
            "Project-specific",
            "ui",
            ("DIALOGUE", "DISCUSSION"),
            "Prompt humans to test AI claims.",
            active=False,
        ),
    ]
}

# Tutor discussion moves a learner may pick (CR2-02 ladder controls).
LearnerMove = Literal["hint", "explain_basics", "harder"]

# Curator discussion-move tags (CR-002 §4.4) and the strategy each depends on.
DiscussionMove = Literal[
    "build_on",
    "challenge_assumption",
    "request_evidence",
    "connect_concepts",
    "steelman",
    "counterexample",
    "explore_uncertainty",
    "synthesize",
    "propose_experiment",
    "invite_expert",
]
MOVE_STRATEGY: dict[str, str] = {
    "build_on": "human_discourse",
    "connect_concepts": "human_discourse",
    "synthesize": "human_discourse",
    "challenge_assumption": "culture_of_error",
    "steelman": "culture_of_error",
    "counterexample": "culture_of_error",
    "explore_uncertainty": "culture_of_error",
    "request_evidence": "demonstrated_understanding",
    "propose_experiment": "demonstrated_understanding",
    "invite_expert": "peer_route",
}


class StrategyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True


class StrategySettings(BaseModel):
    """Lesson-level tuning. Keys must be known strategy ids."""

    model_config = ConfigDict(extra="forbid")
    overrides: dict[StrategyId, StrategyConfig] = Field(default_factory=dict)
    max_scaffold_level: int = Field(default=5, ge=1, le=5)

    def enabled(self, sid: str) -> bool:
        d = REGISTRY[sid]
        if d.required:
            return True
        o = self.overrides.get(sid)  # type: ignore[call-overload]
        return o.enabled if o is not None else True

    def active(self, sid: str) -> bool:
        return REGISTRY[sid].active and self.enabled(sid)

    def validate_required(self) -> None:
        for sid, o in self.overrides.items():
            if REGISTRY[sid].required and not o.enabled:
                raise ValueError(f"strategy '{sid}' is required and cannot be disabled")

    def move_allowed(self, move: str | None) -> bool:
        return move is not None and move in MOVE_STRATEGY and self.active(MOVE_STRATEGY[move])


# ---------------- adaptive scaffold ladder (CR-002 §4.3) ----------------

LADDER = {
    0: "Wait for the learner's own thinking; no unsolicited hint.",
    1: "Ask one clarifying question or invite reconsideration of an assumption.",
    2: "Offer an accessible analogy or small hint without solving the problem.",
    3: "Isolate a simpler subproblem or ask for a prediction.",
    4: "Explain the missing prerequisite plainly, then invite the learner to apply it.",
    5: "Give a short worked example on a RELATED problem, then ask a new question.",
}

_STUCK = (
    "i don't know",
    "i dont know",
    "idk",
    "no idea",
    "not sure",
    "confused",
    "lost",
    "don't understand",
    "dont understand",
    "what do you mean",
    "stuck",
    "help",
)


@dataclass(frozen=True)
class ScaffoldDecision:
    level: int
    strategy: str
    reason: str


def next_scaffold(
    *,
    previous_level: int | None,
    previous_strategy: str | None,
    message: str,
    move: str | None,
    readiness: str | None,
    all_demonstrated: bool,
    settings: StrategySettings,
) -> ScaffoldDecision:
    """Deterministic ladder step. Advisory to the model, never a label on the learner.

    Moves toward more help when the learner asks or signals being stuck, back toward
    independence after a substantive reply, and to extension when understanding shows.
    It never climbs mechanically one rung per message.
    """
    level = previous_level if previous_level is not None else 1
    text = message.lower()
    words = len(text.split())
    reason = "hold"
    extend = False
    if move == "explain_basics":
        level, reason = max(level, 4), "learner asked for the basics"
    elif move == "hint":
        level, reason = max(level + 1, 2), "learner asked for a hint"
    elif move == "harder":
        extend, reason = True, "learner asked for a stretch"
    elif any(s in text for s in _STUCK) or (0 < words <= 3 and "?" in text):
        level, reason = level + 1, "learner signalled difficulty"
    elif previous_strategy == "extension_question" or readiness == "ready" or all_demonstrated:
        extend, reason = True, "understanding demonstrated"
    elif words >= 12 and level > 1:
        level, reason = level - 1, "substantive reply: step back toward independence"

    cap = settings.max_scaffold_level
    if not settings.active("minimal_scaffold"):
        cap = 1
    level = max(1, min(level, cap))
    if extend and settings.active("extension_question"):
        return ScaffoldDecision(1, "extension_question", reason)
    if level == 1:
        sid = (
            "clarify_assumption"
            if settings.active("clarify_assumption")
            else ("demonstrated_understanding")
        )
        return ScaffoldDecision(1, sid, reason)
    return ScaffoldDecision(level, "minimal_scaffold", reason)
