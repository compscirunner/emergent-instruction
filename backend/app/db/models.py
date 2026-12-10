"""Relational model. Timestamps are UTC epoch seconds (float) from the server clock."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import expression


class Base(DeclarativeBase):
    pass


class LessonVersion(Base):
    __tablename__ = "lesson_versions"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)  # "<id>@<hash8>"
    lesson_id: Mapped[str] = mapped_column(String(64), index=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(100))
    source_yaml: Mapped[str] = mapped_column(Text)
    created_at: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint("lesson_id", "content_hash"),)


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    code: Mapped[str] = mapped_column(String(8), index=True)
    lesson_key: Mapped[str] = mapped_column(ForeignKey("lesson_versions.key"))
    lesson_json: Mapped[str] = mapped_column(Text)  # frozen copy for this room
    phase: Mapped[str] = mapped_column(String(20))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    pause_remaining: Mapped[float | None] = mapped_column(Float, nullable=True)
    deadline: Mapped[float | None] = mapped_column(Float, nullable=True)
    phase_started_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    node_id: Mapped[str] = mapped_column(String(64))
    round_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    current_slide_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    recommended_node_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    presenter_cue: Mapped[str | None] = mapped_column(String(300), nullable=True)
    degraded: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # CR-002 screens-down mode (human discourse / physical demos): no private tutoring.
    quiet: Mapped[bool] = mapped_column(Boolean, default=False, server_default=expression.false())
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    instructor_token_hash: Mapped[str] = mapped_column(String(64))
    projection_token_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[float] = mapped_column(Float)
    ended_at: Mapped[float | None] = mapped_column(Float, nullable=True)


class Participant(Base):
    __tablename__ = "participants"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(40))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    ai_consent: Mapped[bool] = mapped_column(Boolean)
    share_consent: Mapped[bool] = mapped_column(Boolean)
    # CR-001: inclusion in anonymous public aggregates (reveal counts), separate from quoting.
    aggregate_consent: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=expression.true()
    )
    # CR-001 CR1-01: the facilitator answering as a participant (linked identity).
    is_facilitator: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=expression.false()
    )
    # CR-002 §5.3: which AI destinations this person permits: any | local (no cloud).
    ai_scope: Mapped[str] = mapped_column(String(8), default="any", server_default="any")
    joined_at: Mapped[float] = mapped_column(Float)
    withdrawn: Mapped[bool] = mapped_column(Boolean, default=False)
    help_requested_at: Mapped[float | None] = mapped_column(Float, nullable=True)


class Round(Base):
    __tablename__ = "rounds"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    node_id: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[float] = mapped_column(Float)
    eligible_json: Mapped[str] = mapped_column(Text)  # frozen roster: participant ids
    snapshot_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    curation_source: Mapped[str | None] = mapped_column(String(40), nullable=True)
    knowledge_snapshot_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # CR-002: inquiry | retrieval (unassisted; recorded separately from revisions)
    kind: Mapped[str] = mapped_column(String(12), default="inquiry", server_default="inquiry")
    # CR-002: the model pool configuration this round was assigned under (hash, no secrets).
    pool_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    __table_args__ = (UniqueConstraint("room_id", "seq"),)


class Response(Base):
    __tablename__ = "responses"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    round_id: Mapped[str] = mapped_column(ForeignKey("rounds.id", ondelete="CASCADE"), index=True)
    participant_id: Mapped[str] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True
    )
    # initial_status: draft | submitted | abstained ; text is immutable once submitted
    initial_text: Mapped[str] = mapped_column(Text, default="")
    initial_status: Mapped[str] = mapped_column(String(12), default="draft")
    initial_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    # revised answer lives in a separate field and never overwrites the initial one
    revised_text: Mapped[str] = mapped_column(Text, default="")
    revised_status: Mapped[str] = mapped_column(String(12), default="draft")
    revised_unchanged: Mapped[bool] = mapped_column(Boolean, default=False)
    revised_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    dialogue_done: Mapped[bool] = mapped_column(Boolean, default=False)
    # CR-004 dispositions: how they chose to respond (answered | uncertain | ... | pass) and
    # how they revised (changed | retained | undecided | pass). NULL = not yet decided.
    initial_disposition: Mapped[str | None] = mapped_column(String(24), nullable=True)
    revised_disposition: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # CR-004 exposure provenance, e.g. facilitator_prepared. NULL = no recorded exposure.
    exposure: Mapped[str | None] = mapped_column(String(24), nullable=True)
    __table_args__ = (UniqueConstraint("round_id", "participant_id"),)


class DialogueTurn(Base):
    __tablename__ = "dialogue_turns"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    round_id: Mapped[str] = mapped_column(ForeignKey("rounds.id", ondelete="CASCADE"), index=True)
    participant_id: Mapped[str] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))  # student | tutor | system
    text: Mapped[str] = mapped_column(Text)
    request_id: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str | None] = mapped_column(String(12), nullable=True)
    readiness: Mapped[str | None] = mapped_column(String(12), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[float] = mapped_column(Float)
    # CR-002 strategy metadata (no private text): learner move, ladder level, strategy id
    move: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # CR-002: pool entry that actually produced this turn. NULL = unknown (pre-pool data).
    pool_model: Mapped[str | None] = mapped_column(String(40), nullable=True)
    scaffold_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    strategy_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    __table_args__ = (UniqueConstraint("round_id", "participant_id", "request_id", "role"),)


class Slide(Base):
    __tablename__ = "slides"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    round_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    seq: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))  # deck | candidate | discarded
    node_id: Mapped[str] = mapped_column(String(64))
    type: Mapped[str] = mapped_column(String(20))
    content_json: Mapped[str] = mapped_column(Text)  # public content only
    presenter_notes: Mapped[str | None] = mapped_column(String(300), nullable=True)  # private
    source_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    provenance: Mapped[str] = mapped_column(String(40))  # prepared | curator:<provider> | fallback
    snapshot_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[float] = mapped_column(Float)
    shown_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    move: Mapped[str | None] = mapped_column(String(24), nullable=True)  # CR-002 tag


class OpenQuestion(Base):
    __tablename__ = "open_questions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    round_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    text: Mapped[str] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[float] = mapped_column(Float)


class CurriculumProgress(Base):
    __tablename__ = "curriculum_progress"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    objective_id: Mapped[str] = mapped_column(String(64))
    node_id: Mapped[str] = mapped_column(String(64))
    presented_at: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint("room_id", "objective_id"),)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(40))
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint("room_id", "idempotency_key"),)


class UsageRecord(Base):
    __tablename__ = "usage_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # tutor | curator
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(100))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20))  # ok | error | timeout | invalid
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[float] = mapped_column(Float)
    pool_model: Mapped[str | None] = mapped_column(String(40), nullable=True)


class ModelAssignment(Base):
    """CR-002 §5.2: which pool model serves a participant for one inquiry round.

    Private provenance: never sent in participant or projection payloads. A failover keeps
    the original in switched_from so the pairing can be excluded from clean comparisons.
    """

    __tablename__ = "model_assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    round_id: Mapped[str] = mapped_column(ForeignKey("rounds.id", ondelete="CASCADE"), index=True)
    participant_id: Mapped[str] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True
    )
    model_id: Mapped[str] = mapped_column(String(40))
    pool_version: Mapped[str] = mapped_column(String(16))
    policy: Mapped[str] = mapped_column(String(24))  # balanced_random | late | single
    seed: Mapped[str] = mapped_column(String(64))
    assigned_at: Mapped[float] = mapped_column(Float)
    switched_from: Mapped[str | None] = mapped_column(String(40), nullable=True)
    switch_reason: Mapped[str | None] = mapped_column(String(24), nullable=True)
    switched_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    __table_args__ = (UniqueConstraint("round_id", "participant_id"),)


# ---------------- CR-001 knowledge scan ----------------


class KnowledgeSnapshot(Base):
    """Frozen independent-phase answers for one round, and the scan's outcome."""

    __tablename__ = "knowledge_snapshots"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    round_id: Mapped[str] = mapped_column(ForeignKey("rounds.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(12))  # initial (later: revised, reflection)
    rubric_version: Mapped[int] = mapped_column(Integer)
    rubric_json: Mapped[str] = mapped_column(Text)
    # pending | complete | partial | unavailable | timeout | skipped | dismissed
    status: Mapped[str] = mapped_column(String(12))
    answers_json: Mapped[str] = mapped_column(Text)  # [{answer_id, participant_id, text}]
    counts_json: Mapped[str] = mapped_column(Text, default="{}")
    provenance: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[float] = mapped_column(Float)
    completed_at: Mapped[float | None] = mapped_column(Float, nullable=True)


class AnswerAssessment(Base):
    __tablename__ = "answer_assessments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_snapshots.id", ondelete="CASCADE"), index=True
    )
    answer_id: Mapped[str] = mapped_column(String(16))
    participant_id: Mapped[str] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(12))  # assessed | unassessed
    reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    band: Mapped[str | None] = mapped_column(String(16), nullable=True)
    uncertainty: Mapped[str | None] = mapped_column(String(300), nullable=True)
    provenance: Mapped[str | None] = mapped_column(String(120), nullable=True)
    __table_args__ = (UniqueConstraint("snapshot_id", "answer_id"),)


class ConceptAssessment(Base):
    __tablename__ = "concept_assessments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    answer_assessment_id: Mapped[int] = mapped_column(
        ForeignKey("answer_assessments.id", ondelete="CASCADE"), index=True
    )
    concept_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))
    evidence_excerpt: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # True: excerpt found verbatim in the answer. False: claimed but not found (downgraded).
    evidence_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    __table_args__ = (UniqueConstraint("answer_assessment_id", "concept_id"),)
