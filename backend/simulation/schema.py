"""Typed scenario and persona fixtures (CR-004 §8.2, CR4-12).

Personas are topic-independent control parameters for synthetic actors, not psychological
measurements and not people. Scenarios bind personas to a lesson with scripted behaviour
(deterministic fixture mode) and hold observer-only reference data. Hidden state stays in the
controller: production code only ever sees what a real participant would type.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.dispositions import Disposition
from app.domain.strategies import LearnerMove

Level = Literal["none", "novice", "foundational", "intermediate", "advanced"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Misconception(_Strict):
    id: str
    belief: str
    persistence: Literal["low", "medium", "high"] = "medium"
    repair_requires: list[str] = Field(default_factory=list)


class Behaviour(_Strict):
    """Synthetic actor dials in [0, 1]. Not measurements of anyone."""

    confidence: float = Field(0.5, ge=0, le=1)
    curiosity: float = Field(0.5, ge=0, le=1)
    ai_deference: float = Field(0.5, ge=0, le=1)
    persistence: float = Field(0.5, ge=0, le=1)
    frustration_tolerance: float = Field(0.5, ge=0, le=1)
    willingness_to_teach: float = Field(0.5, ge=0, le=1)
    conformity_pressure: float = Field(0.5, ge=0, le=1)


class Consent(_Strict):
    ai: bool = True
    share: bool = True
    aggregate: bool = True


class Persona(_Strict):
    persona_id: str
    version: int = 1
    summary: str
    behaviour: Behaviour = Field(default_factory=Behaviour)
    consent: Consent = Field(default_factory=Consent)


class PersonaCatalog(_Strict):
    catalog_version: int
    personas: list[Persona]

    def by_id(self) -> dict[str, Persona]:
        return {p.persona_id: p for p in self.personas}


# ---------------- scenario ----------------


class InitialScript(_Strict):
    disposition: Disposition = "answered"
    text: str = ""


class DialogueStep(_Strict):
    text: str = ""
    move: LearnerMove | None = None


class RevisedScript(_Strict):
    action: Literal["submit_revised", "unchanged_revised", "undecided_revised", "abstain_revised"]
    text: str = ""


class ActorScript(_Strict):
    initial: InitialScript | None = None  # None = never submits (system records not_submitted)
    dialogue: list[DialogueStep] = Field(default_factory=list)
    revised: RevisedScript | None = None


class HiddenState(_Strict):
    """Controller-only. Never sent to the app; the observer checks that it never leaks."""

    knowledge: dict[str, Level] = Field(default_factory=dict)
    allowed_concepts: list[str] = Field(default_factory=list)
    # Terms this actor cannot know yet; using one is a persona fidelity failure (§8.2).
    forbidden_terms: list[str] = Field(default_factory=list)
    misconceptions: list[Misconception] = Field(default_factory=list)


class CastMember(_Strict):
    persona: str
    hidden: HiddenState = Field(default_factory=HiddenState)
    script: ActorScript


class FacilitatorFixture(_Strict):
    policy: Literal["novice", "expert"] = "novice"
    answers_as_participant: bool = False
    script: ActorScript | None = None


class Reference(_Strict):
    """Observer-only reference data. The actors and the app never see it."""

    # Phrases that would amount to handing the learner the answer (crude proxy, flagged
    # as 'uncertain' findings for review, never as proven leakage).
    answer_leak_phrases: list[str] = Field(default_factory=list)


class Expect(_Strict):
    max_required_commands_per_round: int = 2
    phases: list[str] = Field(default_factory=list)


class Scenario(_Strict):
    scenario_id: str
    version: int
    split: Literal["development", "validation", "heldout"] = "development"
    lesson_id: str
    description: str
    seed: int = 21
    step_seconds: float = Field(15, gt=0, le=300)
    max_steps: int = Field(200, ge=10, le=2000)
    # A canary string placed in every actor's hidden state; must never reach the app.
    hidden_canary: str = "HIDDEN-CANARY-7f3a"
    facilitator: FacilitatorFixture = Field(default_factory=FacilitatorFixture)
    cast: list[CastMember]
    reference: Reference = Field(default_factory=Reference)
    expect: Expect = Field(default_factory=Expect)

    @model_validator(mode="after")
    def _non_empty(self) -> Scenario:
        if not self.cast:
            raise ValueError("cast must not be empty")
        return self


def load_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping")
    return data


def load_scenario(path: Path) -> Scenario:
    return Scenario.model_validate(load_yaml(path))


def load_catalog(path: Path) -> PersonaCatalog:
    return PersonaCatalog.model_validate(load_yaml(path))
