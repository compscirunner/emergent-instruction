"""Provider contract for the tutor and curator roles.

Providers receive untrusted student text as data and return structured, validated
output. They have no tools, no credentials and cannot change room state.
"""

from __future__ import annotations

from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

TutorMode = Literal["clarify", "challenge", "scaffold", "extend", "reflect"]
Readiness = Literal["unknown", "developing", "ready"]


class ProviderError(Exception):
    """The provider failed, timed out, or returned output that failed validation."""

    def __init__(self, message: str, status: str = "error") -> None:
        super().__init__(message)
        self.status = status


class Usage(BaseModel):
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


# ---------------- Tutor ----------------


class TutorTurn(BaseModel):
    role: Literal["student", "tutor"]
    text: str


class TutorContext(BaseModel):
    question: str
    objective: str | None = None
    context: str | None = None
    original_answer: str  # "" when the student abstained or never submitted
    answer_status: Literal["submitted", "abstained", "draft"]
    dialogue: list[TutorTurn]
    tutor_turns_used: int
    max_turns: int
    remaining_seconds: int
    focus: TutorFocus | None = None


class TutorFocus(BaseModel):
    """Guidance from the student's OWN assessment only (never peers')."""

    demonstrated: list[str] = Field(default_factory=list)
    to_explore: list[str] = Field(default_factory=list)


class TutorOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    message: str = Field(min_length=1, max_length=600)
    mode: TutorMode
    readiness: Readiness = "unknown"
    suggested_done: bool = False


# ---------------- Curator ----------------


class CuratorResponse(BaseModel):
    id: str  # anonymous snapshot-local id, e.g. "r3"
    initial: str
    final: str
    revised: bool


class NodeOption(BaseModel):
    id: str
    title: str
    type: str
    anchor: str | None = None


class CuratorInput(BaseModel):
    snapshot_id: str
    question: str
    objective: str | None
    context: str | None
    expected_misconceptions: list[str]
    responses: list[CuratorResponse]
    total_participants: int
    allowed_next: list[NodeOption]
    remaining_seconds: int


Short = Annotated[str, Field(max_length=150)]


class _CSlide(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str = Field(min_length=1, max_length=100)
    presenter_notes: str = Field(default="", max_length=300)


class CContrast(_CSlide):
    type: Literal["contrast"]
    response_ids: list[str] = Field(min_length=2, max_length=3)
    prompt: str = Field(max_length=300)


class CQuote(_CSlide):
    type: Literal["quote"]
    response_ids: list[str] = Field(min_length=1, max_length=3)
    prompt: str = Field(default="", max_length=300)


class CMisconception(_CSlide):
    type: Literal["misconception"]
    statement: str = Field(max_length=300)
    prompt: str = Field(max_length=300)
    response_ids: list[str] = Field(default_factory=list, max_length=200)


class CQuestion(_CSlide):
    type: Literal["question"]
    prompt: str = Field(max_length=300)


class CBridge(_CSlide):
    type: Literal["bridge"]
    concept_id: str
    body: str = Field(default="", max_length=300)


class CExploration(_CSlide):
    type: Literal["exploration"]
    question: str = Field(max_length=300)
    evidence: list[Short] = Field(default_factory=list, max_length=3)
    uncertainties: list[Short] = Field(default_factory=list, max_length=3)
    steps: list[Short] = Field(default_factory=list, max_length=3)


class CSummary(_CSlide):
    type: Literal["summary"]
    points: list[Short] = Field(min_length=1, max_length=4)


CuratorSlide = Annotated[
    CContrast | CQuote | CMisconception | CQuestion | CBridge | CExploration | CSummary,
    Field(discriminator="type"),
]


class Theme(BaseModel):
    label: str = Field(max_length=100)
    response_ids: list[str] = Field(default_factory=list, max_length=50)


class CuratorOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    snapshot_id: str
    themes: list[Theme] = Field(default_factory=list, max_length=6)
    slides: list[CuratorSlide] = Field(min_length=1, max_length=3)
    next_node_id: str | None = None
    open_questions: list[Annotated[str, Field(max_length=300)]] = Field(
        default_factory=list, max_length=5
    )
    presenter_cue: str = Field(default="", max_length=300)


# ---------------- Assessor (CR-001 §10) ----------------

AssessBand = Literal[
    "exploring", "foundational", "applied", "advanced", "expert_like", "unassessed"
]
AssessStatus = Literal["supported", "partial", "misconception", "not_demonstrated", "uncertain"]


class RubricConcept(BaseModel):
    id: str
    description: str
    evidence: str
    misconception_examples: list[str] = Field(default_factory=list)


class AnswerToAssess(BaseModel):
    id: str  # anonymous snapshot-local id, e.g. "a4"
    text: str


class AssessInput(BaseModel):
    snapshot_id: str
    rubric_version: int
    question: str
    concepts: list[RubricConcept]
    reference_explanation: str | None = None
    answers: list[AnswerToAssess]


class ConceptResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    concept_id: str = Field(max_length=64)
    status: AssessStatus
    evidence_excerpt: str | None = Field(default=None, max_length=300)


class AnswerResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    answer_id: str = Field(max_length=32)
    band: AssessBand
    concepts: list[ConceptResult] = Field(default_factory=list, max_length=20)
    uncertainty: str | None = Field(default=None, max_length=300)


class AssessOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    snapshot_id: str
    rubric_version: int
    assessments: list[AnswerResult] = Field(max_length=50)


class Provider(Protocol):
    name: str

    async def tutor(self, ctx: TutorContext, timeout: float) -> tuple[TutorOutput, Usage]: ...

    async def curate(self, inp: CuratorInput, timeout: float) -> tuple[CuratorOutput, Usage]: ...

    async def assess(self, inp: AssessInput, timeout: float) -> tuple[AssessOutput, Usage]: ...

    async def aclose(self) -> None: ...
