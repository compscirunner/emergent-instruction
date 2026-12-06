"""Public slide content: the only slide data that may reach the projection.

Slides are structured data rendered by native frontend components; never HTML.
Presenter notes and provenance are stored separately and are not part of these models.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Title = Annotated[str, Field(min_length=1, max_length=100)]
Body = Annotated[str, Field(max_length=300)]
Short = Annotated[str, Field(max_length=150)]


class Excerpt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(max_length=40)  # e.g. "Response B"; never a name
    text: str = Field(max_length=320)
    revised: bool = False  # true when the excerpt comes from a revised answer


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title
    note: str | None = Field(default=None, max_length=150)  # e.g. "Grouping is approximate"


class AnchorSlide(_Base):
    type: Literal["anchor"] = "anchor"
    body: Body = ""


class QuestionSlide(_Base):
    type: Literal["question"] = "question"
    prompt: Body


class QuoteSlide(_Base):
    type: Literal["quote"] = "quote"
    prompt: Body = ""
    excerpts: list[Excerpt] = Field(max_length=3)


class ContrastSlide(_Base):
    type: Literal["contrast"] = "contrast"
    prompt: Body
    excerpts: list[Excerpt] = Field(min_length=2, max_length=3)


class MisconceptionSlide(_Base):
    type: Literal["misconception"] = "misconception"
    statement: Body  # always rendered as a claim to examine, never as fact
    prompt: Body


class BridgeSlide(_Base):
    type: Literal["bridge"] = "bridge"
    body: Body


class ExperimentSlide(_Base):
    type: Literal["experiment"] = "experiment"
    body: Body


class ExplorationSlide(_Base):
    type: Literal["exploration"] = "exploration"
    question: Body
    evidence: list[Short] = Field(default_factory=list, max_length=3)
    uncertainties: list[Short] = Field(default_factory=list, max_length=3)
    steps: list[Short] = Field(default_factory=list, max_length=3)


class SummarySlide(_Base):
    type: Literal["summary"] = "summary"
    points: list[Short] = Field(min_length=1, max_length=4)


class BandBucket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(max_length=80)
    count: int = Field(ge=0)


class ConceptChip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(max_length=150)
    status: Literal["demonstrated", "partial", "mixed", "worth_testing", "open"]


class Coverage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    demonstrated: int = Field(ge=0)
    total: int = Field(ge=1)


class KnowledgeRevealSlide(_Base):
    """Aggregate only: no individual bands, identities or small cells (CR-001 §9)."""

    type: Literal["knowledge_reveal"] = "knowledge_reveal"
    question: Body = ""
    total: int = Field(ge=0)
    bands: list[BandBucket] = Field(default_factory=list, max_length=5)
    concepts: list[ConceptChip] = Field(default_factory=list, max_length=12)
    coverage: Coverage | None = None
    prompt: Body = ""


class ShowCallSlide(_Base):
    """CR-002 public_reasoning (Show Call): one real consented answer, analysed together."""

    type: Literal["show_call"] = "show_call"
    excerpt: Excerpt
    prompt: Body  # a useful question, never a verdict
    follow_up: Body = ""


SlideContent = Annotated[
    AnchorSlide
    | QuestionSlide
    | QuoteSlide
    | ContrastSlide
    | MisconceptionSlide
    | BridgeSlide
    | ExperimentSlide
    | ExplorationSlide
    | SummarySlide
    | KnowledgeRevealSlide
    | ShowCallSlide,
    Field(discriminator="type"),
]

slide_adapter: TypeAdapter[SlideContent] = TypeAdapter(SlideContent)


def validate_slide(data: dict) -> dict:
    """Validate public slide content and return its canonical JSON-able form."""
    return slide_adapter.validate_python(data).model_dump(mode="json", exclude_none=True)
