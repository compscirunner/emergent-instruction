from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db.models import (
    AnswerAssessment,
    ConceptAssessment,
    DialogueTurn,
    KnowledgeSnapshot,
    LessonVersion,
    ModelAssignment,
    Participant,
    Response,
    Room,
    Round,
    Slide,
)
from app.domain.dispositions import Disposition
from app.domain.lesson import LessonError, load_lesson_yaml
from app.domain.model_pool import AiScope
from app.domain.strategies import LearnerMove
from app.services.auth import Principal, RateLimiter, resolve
from app.services.engine import ApiError, Engine
from app.services.hub import Conn
from app.services.views import instructor_view, participant_view, projection_view

router = APIRouter(prefix="/api")
ws_router = APIRouter()


def engine_of(request: Request) -> Engine:
    return request.app.state.engine


def limiter_of(request: Request) -> RateLimiter:
    return request.app.state.limiter


EngineDep = Annotated[Engine, Depends(engine_of)]


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def principal(
    room_id: str, request: Request, authorization: Annotated[str | None, Header()] = None
) -> Principal:
    engine = engine_of(request)
    with engine.db.session() as s:
        p = resolve(s, room_id, _bearer(authorization))
    if p is None:
        raise ApiError(401, "unauthorized")
    return p


PrincipalDep = Annotated[Principal, Depends(principal)]


def require(p: Principal, role: str) -> None:
    if p.role != role:
        raise ApiError(403, "forbidden")


def check_instructor_key(engine: Engine, key: str | None) -> None:
    expected = engine.settings.instructor_key
    if expected is None:
        return
    if not key or not hmac.compare_digest(key, expected.get_secret_value()):
        raise ApiError(401, "instructor_key_required", "Instructor key required")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# ------------------------------------------------------------------ info & lessons


@router.get("/health")
def health(engine: EngineDep) -> dict[str, Any]:
    with engine.db.session() as s:
        s.execute(select(1))
    return {
        "status": "ok",
        "provider": engine.provider.name if engine.provider else "none",
        # The commit this image was built from (Docker build arg GIT_SHA), so a deployment
        # can be checked from outside; "dev" when run from a source checkout.
        "build": os.environ.get("EI_BUILD_SHA", "dev"),
    }


@router.get("/info")
def info(engine: EngineDep) -> dict[str, Any]:
    st = engine.settings
    notice = st.ai_data_notice or (
        "Your answers and tutor messages are processed by an AI model chosen by your instructor."
        if st.provider == "openai"
        else "This classroom uses a built-in offline helper; nothing is sent to an AI company."
        if st.provider == "fake"
        else "AI features are turned off for this classroom."
    )
    pool = engine.pool
    if pool is not None and not pool.legacy:
        notice = st.ai_data_notice or " ".join(d["disclosure"] for d in pool.destinations())
    return {
        "ai_enabled": engine.ai_enabled,
        "provider": st.provider if pool is None or pool.legacy else "pool",
        "ai_data_notice": notice,
        # CR-002 §5.3: every place participant text may go, disclosed before joining.
        "ai_destinations": pool.destinations() if pool else [],
        "single_model": pool.single_model if pool else True,
        "local_only_available": bool(pool and pool.has_local() and pool.has_cloud()),
        "instructor_key_required": st.instructor_key is not None,
        "retention_days": st.retention_days,
    }


@router.get("/admin/model-pool")
def model_pool(engine: EngineDep, x_instructor_key: str | None = Header(None)) -> dict[str, Any]:
    """Redacted pool configuration (no keys). Requires the instructor key when one is set."""
    check_instructor_key(engine, x_instructor_key)
    if engine.pool is None:
        return {"enabled": False}
    return {"enabled": True, **engine.pool.redacted()}


@router.get("/lessons")
def list_lessons(engine: EngineDep) -> list[dict[str, Any]]:
    with engine.db.session() as s:
        rows = s.scalars(select(LessonVersion).order_by(LessonVersion.created_at.desc())).all()
        latest: dict[str, LessonVersion] = {}
        for r in rows:
            latest.setdefault(r.lesson_id, r)
        return [{"key": r.key, "id": r.lesson_id, "title": r.title} for r in latest.values()]


class LessonImport(BaseModel):
    yaml: str = Field(max_length=64 * 1024)
    instructor_key: str | None = None


def import_lesson_text(engine: Engine, text: str) -> dict[str, str]:
    try:
        lesson = load_lesson_yaml(text)
    except LessonError as exc:
        raise ApiError(422, "invalid_lesson", str(exc)) from exc
    digest = hashlib.sha256(text.encode()).hexdigest()
    key = f"{lesson.id}@{digest[:8]}"
    with engine.db.session() as s:
        if s.get(LessonVersion, key) is None:
            s.add(
                LessonVersion(
                    key=key,
                    lesson_id=lesson.id,
                    content_hash=digest,
                    title=lesson.title,
                    source_yaml=text,
                    created_at=engine.clock(),
                )
            )
    return {"key": key, "id": lesson.id, "title": lesson.title}


@router.post("/lessons/import")
def import_lesson(body: LessonImport, engine: EngineDep) -> dict[str, str]:
    check_instructor_key(engine, body.instructor_key)
    return import_lesson_text(engine, body.yaml)


# ------------------------------------------------------------------ rooms


class CreateRoom(BaseModel):
    lesson_key: str = Field(max_length=80)
    instructor_key: str | None = None


@router.post("/rooms", status_code=201)
def create_room(body: CreateRoom, request: Request, engine: EngineDep) -> dict[str, str]:
    if not limiter_of(request).allow(
        f"create:{_client_ip(request)}", engine.settings.create_rate_per_minute
    ):
        raise ApiError(429, "rate_limited")
    check_instructor_key(engine, body.instructor_key)
    return engine.create_room(body.lesson_key)


class JoinRoom(BaseModel):
    code: str = Field(min_length=4, max_length=8)
    alias: str = Field(min_length=1, max_length=40)
    ai_consent: bool = True
    share_consent: bool = True
    aggregate_consent: bool = True
    ai_scope: AiScope = "any"


@router.post("/join", status_code=201)
async def join(body: JoinRoom, request: Request, engine: EngineDep) -> dict[str, str]:
    if not limiter_of(request).allow(
        f"join:{_client_ip(request)}", engine.settings.join_rate_per_minute
    ):
        raise ApiError(429, "rate_limited", "Too many join attempts; wait a minute")
    alias = " ".join(body.alias.split())
    if not alias:
        raise ApiError(400, "invalid_alias")
    return await engine.join(
        body.code,
        alias,
        body.ai_consent,
        body.share_consent,
        body.aggregate_consent,
        body.ai_scope,
    )


@router.get("/rooms/{room_id}/snapshot")
def snapshot(room_id: str, p: PrincipalDep, engine: EngineDep) -> dict[str, Any]:
    with engine.db.session() as s:
        room = s.get(Room, room_id)
        if room is None:
            raise ApiError(404, "room_not_found")
        if p.role == "instructor":
            return instructor_view(s, engine, room)
        if p.role == "projection":
            return projection_view(s, engine, room)
        assert p.participant_id is not None
        return participant_view(s, engine, room, p.participant_id)


class Command(BaseModel):
    type: Literal[
        "start",
        "launch",
        "pause",
        "resume",
        "extend",
        "advance",
        "skip_ai",
        "next_slide",
        "prev_slide",
        "goto_node",
        "end",
        "dismiss_help",
        "dismiss_knowledge",
        "quiet_on",
        "quiet_off",
        "note",
    ]
    expected_revision: int | None = None
    idempotency_key: str | None = Field(default=None, max_length=64)
    args: dict[str, Any] = Field(default_factory=dict)


@router.post("/rooms/{room_id}/commands")
async def command(room_id: str, body: Command, p: PrincipalDep, engine: EngineDep):
    require(p, "instructor")
    rev = await engine.command(
        room_id, body.type, body.expected_revision, body.idempotency_key, body.args
    )
    return {"revision": rev}


@router.post("/rooms/{room_id}/facilitator/participant", status_code=201)
async def facilitator_participant(
    room_id: str, p: PrincipalDep, engine: EngineDep
) -> dict[str, str]:
    """Let the facilitator answer the same question (CR-001 CR1-01). Optional."""
    require(p, "instructor")
    return await engine.facilitator_participant(room_id)


@router.get("/rooms/{room_id}/export")
def export(room_id: str, p: PrincipalDep, engine: EngineDep) -> dict[str, Any]:
    require(p, "instructor")
    with engine.db.session() as s:
        room = s.get(Room, room_id)
        assert room is not None
        people = {
            x.id: x.alias
            for x in s.scalars(select(Participant).where(Participant.room_id == room_id))
        }
        rounds = list(s.scalars(select(Round).where(Round.room_id == room_id).order_by(Round.seq)))
        out_rounds = []
        for rnd in rounds:
            knowledge = None
            if rnd.knowledge_snapshot_id:
                ks = s.get(KnowledgeSnapshot, rnd.knowledge_snapshot_id)
                if ks is not None:
                    rows = s.scalars(
                        select(AnswerAssessment).where(AnswerAssessment.snapshot_id == ks.id)
                    )
                    knowledge = {
                        "status": ks.status,
                        "rubric_version": ks.rubric_version,
                        "counts": json.loads(ks.counts_json),
                        "provenance": ks.provenance,
                        "assessments": [
                            {
                                "alias": people.get(a.participant_id),
                                "status": a.status,
                                "reason": a.reason,
                                "band": a.band,
                                "concepts": {
                                    c.concept_id: c.status
                                    for c in s.scalars(
                                        select(ConceptAssessment).where(
                                            ConceptAssessment.answer_assessment_id == a.id
                                        )
                                    )
                                },
                            }
                            for a in rows
                        ],
                    }
            rs = s.scalars(select(Response).where(Response.round_id == rnd.id))
            assignments = {
                a.participant_id: a
                for a in s.scalars(
                    select(ModelAssignment).where(ModelAssignment.round_id == rnd.id)
                )
            }
            out_rounds.append(
                {
                    "seq": rnd.seq,
                    "node_id": rnd.node_id,
                    "kind": rnd.kind,
                    "curation_source": rnd.curation_source,
                    "pool_version": rnd.pool_version,
                    "knowledge": knowledge,
                    "responses": [
                        {
                            "alias": people.get(r.participant_id),
                            "initial": r.initial_text,
                            "initial_status": r.initial_status,
                            "initial_disposition": r.initial_disposition,
                            "exposure": r.exposure,
                            "revised": r.revised_text,
                            "revised_status": r.revised_status,
                            "revised_disposition": r.revised_disposition,
                            "dialogue_turns": s.query(DialogueTurn)
                            .filter_by(round_id=rnd.id, participant_id=r.participant_id)
                            .count(),
                            # Private provenance (facilitator export only); null = no AI or
                            # pre-pool data, never a guessed model.
                            "model": _assignment_export(assignments.get(r.participant_id)),
                        }
                        for r in rs
                    ],
                }
            )
        slides = s.scalars(
            select(Slide)
            .where(Slide.room_id == room_id, Slide.status == "deck")
            .order_by(Slide.seq)
        )
        return {
            "room": {"code": room.code, "title": engine.lesson(room).title, "phase": room.phase},
            "rounds": out_rounds,
            "slides": [
                {"content": json.loads(sl.content_json), "provenance": sl.provenance}
                for sl in slides
            ],
        }


def _assignment_export(a: ModelAssignment | None) -> dict[str, Any] | None:
    if a is None:
        return None
    return {
        "model_id": a.model_id,
        "policy": a.policy,
        "switched_from": a.switched_from,
        "switch_reason": a.switch_reason,
    }


@router.delete("/rooms/{room_id}", status_code=204)
async def delete_room(room_id: str, p: PrincipalDep, engine: EngineDep) -> None:
    require(p, "instructor")
    await engine.delete_room(room_id)


# ------------------------------------------------------------------ participant actions


class Act(BaseModel):
    round_id: str = Field(max_length=32)
    text: str = Field(default="", max_length=10_000)
    # CR-004: only meaningful for submit_initial; anything outside the allowlist is a 422.
    disposition: Disposition | None = None


ParticipantAction = Literal[
    "draft_initial",
    "submit_initial",
    "abstain_initial",
    "done",
    "draft_revised",
    "submit_revised",
    "unchanged_revised",
    "undecided_revised",
    "abstain_revised",
]


@router.post("/rooms/{room_id}/me/act/{action}", status_code=204)
async def participant_action(
    room_id: str, action: ParticipantAction, body: Act, p: PrincipalDep, engine: EngineDep
) -> None:
    require(p, "participant")
    assert p.participant_id is not None
    await engine.participant_action(
        room_id, p.participant_id, body.round_id, action, body.text, body.disposition
    )


class DialogueIn(BaseModel):
    round_id: str = Field(max_length=32)
    request_id: str = Field(min_length=8, max_length=64)
    message: str = Field(default="", max_length=4000)
    move: LearnerMove | None = None  # CR-002 ladder controls; anything else is a 422


@router.post("/rooms/{room_id}/me/dialogue")
async def dialogue(
    room_id: str, body: DialogueIn, request: Request, p: PrincipalDep, engine: EngineDep
) -> dict[str, Any]:
    require(p, "participant")
    assert p.participant_id is not None
    if not limiter_of(request).allow(f"tutor:{p.participant_id}", 20):
        raise ApiError(429, "rate_limited")
    return await engine.dialogue(
        room_id, p.participant_id, body.round_id, body.request_id, body.message, body.move
    )


class HelpIn(BaseModel):
    on: bool = True


@router.post("/rooms/{room_id}/me/help", status_code=204)
async def help_request(room_id: str, body: HelpIn, p: PrincipalDep, engine: EngineDep) -> None:
    require(p, "participant")
    assert p.participant_id is not None
    await engine.request_help(room_id, p.participant_id, body.on)


class ConsentIn(BaseModel):
    ai_consent: bool
    share_consent: bool
    aggregate_consent: bool = True
    ai_scope: AiScope | None = None


@router.post("/rooms/{room_id}/me/consent", status_code=204)
async def consent(room_id: str, body: ConsentIn, p: PrincipalDep, engine: EngineDep) -> None:
    require(p, "participant")
    assert p.participant_id is not None
    await engine.set_consent(
        room_id,
        p.participant_id,
        body.ai_consent,
        body.share_consent,
        body.aggregate_consent,
        body.ai_scope,
    )


@router.post("/rooms/{room_id}/me/leave", status_code=204)
async def leave(room_id: str, p: PrincipalDep, engine: EngineDep) -> None:
    require(p, "participant")
    assert p.participant_id is not None
    await engine.withdraw(room_id, p.participant_id)


# ------------------------------------------------------------------ websocket


def _origin_ok(ws: WebSocket, allowed: list[str]) -> bool:
    origin = ws.headers.get("origin")
    if origin is None:
        return True  # non-browser client; token auth still applies
    host = ws.headers.get("host", "")
    return origin.split("://", 1)[-1] == host or origin in allowed


@ws_router.websocket("/ws/rooms/{room_id}")
async def room_socket(ws: WebSocket, room_id: str) -> None:
    engine: Engine = ws.app.state.engine
    if not _origin_ok(ws, engine.settings.allowed_origins):
        await ws.close(code=4403)
        return
    await ws.accept()
    try:
        # First message authenticates, so tokens never appear in URLs or access logs.
        hello = await ws.receive_json()
        token = hello.get("token") if isinstance(hello, dict) else None
        with engine.db.session() as s:
            p = resolve(s, room_id, token if isinstance(token, str) else None)
            room = s.get(Room, room_id)
            revision = room.revision if room else 0
        if p is None:
            await ws.close(code=4401)
            return
        conn = Conn(ws=ws, role=p.role, participant_id=p.participant_id)
        engine.hub.add(room_id, conn)
        await ws.send_json({"type": "hello", "role": p.role, "revision": revision})
        if p.role == "participant":
            await engine.hub.publish(room_id, {"type": "progress_changed"}, roles={"instructor"})
        try:
            while True:
                msg = await ws.receive_text()
                if msg == "ping":
                    await ws.send_text("pong")
        finally:
            engine.hub.remove(room_id, conn)
            if p.role == "participant":
                await engine.hub.publish(
                    room_id, {"type": "progress_changed"}, roles={"instructor"}
                )
    except (WebSocketDisconnect, json.JSONDecodeError, KeyError):
        return
