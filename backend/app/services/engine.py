"""Deterministic room engine. It is the only code that changes room state.

* Every mutation runs under a per-room asyncio lock inside one DB transaction.
* Instructor commands are fenced by `expected_revision` (409 when stale) and are
  idempotent per `idempotency_key`.
* AI output is advisory: tutor replies are stored as dialogue, curator output becomes
  *candidate* slides that only reach the projection on an explicit instructor advance.
* Late or stale AI results (phase moved on, snapshot changed) are discarded.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    CurriculumProgress,
    DialogueTurn,
    Event,
    KnowledgeSnapshot,
    LessonVersion,
    ModelAssignment,
    OpenQuestion,
    Participant,
    Response,
    Room,
    Round,
    Slide,
    UsageRecord,
)
from app.db.session import Database
from app.domain.dispositions import (
    DISPOSITIONS,
    FACILITATOR_EXPOSURE,
    NO_TEXT,
    NOT_SUBMITTED,
    REVISED_ACTIONS,
    RUBRIC_SCORED,
    TEXT_REQUIRED,
)
from app.domain.knowledge import BAND_LABELS, median_band, reveal_content
from app.domain.lesson import ROUND_NODE_TYPES, Lesson, Node
from app.domain.model_pool import balanced_assign, permitted_models
from app.domain.phases import TIMED_PHASES, Phase
from app.domain.slides import validate_slide
from app.domain.strategies import LADDER, next_scaffold
from app.providers.base import (
    Provider,
    ProviderError,
    TutorContext,
    TutorFocus,
    TutorOutput,
    TutorTurn,
    Usage,
)
from app.services.auth import hash_token, new_code, new_id, new_token
from app.services.curation import (
    CurationRejected,
    SlideDraft,
    SnapResponse,
    Snapshot,
    build_input,
    fallback_slides,
    label_for,
    recommend_next,
    slides_from_output,
    stable_order,
)
from app.services.hub import Hub
from app.services.knowledge import (
    BATCH_SIZE,
    PROMPT_VERSION,
    AssessmentRejected,
    ValidatedAnswer,
    load_assessed,
    own_focus,
    persist,
)
from app.services.knowledge import build_input as build_assess_input
from app.services.knowledge import validate as validate_assessment
from app.services.pool import ModelPool

log = logging.getLogger(__name__)

ASSISTANT_CHANGED = (
    "Your AI assistant had a problem, so you've been moved to a different one. Your answer "
    "and this conversation are kept."
)
TUTOR_UNAVAILABLE = (
    "The AI tutor isn't available right now. Keep developing your own reasoning: what would "
    "you test, and what result would change your mind?"
)
REFLECTION_PROMPTS = [
    "What is the key assumption your answer depends on?",
    "What evidence would show your answer is wrong?",
    "Describe a situation where your answer would not hold.",
    "How would you explain your idea to someone who disagrees?",
]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.status = status
        self.code = code
        self.message = message or code


@dataclass
class Effects:
    events: list[tuple[dict[str, Any], set[str] | None, str | None]] = field(default_factory=list)
    start_curation: str | None = None  # snapshot id
    cancel_curation: bool = False
    start_scan: str | None = None  # knowledge snapshot id
    cancel_scan: bool = False
    deactivate: bool = False

    def emit(
        self, event: dict[str, Any], roles: set[str] | None = None, pid: str | None = None
    ) -> None:
        self.events.append((event, roles, pid))


INSTRUCTOR = {"instructor"}


class Engine:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        hub: Hub,
        pool: ModelPool | None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.settings = settings
        self.db = db
        self.hub = hub
        self.pool = pool
        self.clock = clock
        self._locks: dict[str, asyncio.Lock] = {}
        self._lessons: dict[str, Lesson] = {}
        self._curations: dict[str, asyncio.Task[None]] = {}
        self._scans: dict[str, asyncio.Task[None]] = {}
        self._pending_tutor: set[str] = set()
        self._ai_sem: asyncio.Semaphore | None = None
        self.active: set[str] = set()

    # ------------------------------------------------------------------ helpers
    def lock(self, room_id: str) -> asyncio.Lock:
        if room_id not in self._locks:
            self._locks[room_id] = asyncio.Lock()
        return self._locks[room_id]

    @property
    def ai_sem(self) -> asyncio.Semaphore:
        if self._ai_sem is None:
            self._ai_sem = asyncio.Semaphore(self.settings.ai_max_concurrency)
        return self._ai_sem

    def lesson(self, room: Room) -> Lesson:
        if room.id not in self._lessons:
            self._lessons[room.id] = Lesson.model_validate_json(room.lesson_json)
        return self._lessons[room.id]

    @property
    def ai_enabled(self) -> bool:
        return self.pool is not None

    @property
    def provider(self) -> Provider | None:
        """The curator's provider (slide preparation); None when AI is off."""
        return self._role_provider("curator")

    def _role_provider(self, role: str) -> Provider | None:
        return self.pool.get(self.pool.role(role)) if self.pool else None

    def ai_route(self, p: Participant) -> list[str]:
        """Pool models this participant's privacy choice permits (empty = no AI for them)."""
        if self.pool is None or not p.ai_consent:
            return []
        return permitted_models(self.pool.cfg, p.ai_scope)

    def load_active(self) -> None:
        with self.db.session() as s:
            ids = s.scalars(select(Room.id).where(Room.phase != Phase.ENDED)).all()
        self.active = set(ids)

    def _room(self, s: Session, room_id: str) -> Room:
        room = s.get(Room, room_id)
        if room is None:
            raise ApiError(404, "room_not_found")
        return room

    def _bump(
        self,
        s: Session,
        room: Room,
        etype: str,
        eff: Effects,
        data: dict[str, Any] | None = None,
        key: str | None = None,
    ) -> None:
        room.revision += 1
        s.add(
            Event(
                room_id=room.id,
                revision=room.revision,
                type=etype,
                idempotency_key=key,
                data_json=json.dumps(data or {}),
                created_at=self.clock(),
            )
        )
        eff.emit({"type": etype, "revision": room.revision})

    def _duration(self, lesson: Lesson, phase: Phase) -> float | None:
        p = lesson.policy
        return {
            Phase.THINK: p.think_seconds,
            Phase.SCAN: p.scan_seconds,
            Phase.DIALOGUE: p.dialogue_seconds,
            Phase.REVISE: p.revise_seconds,
            Phase.CURATE: p.curate_seconds,
        }.get(phase)

    def _set_phase(self, s: Session, room: Room, phase: Phase, eff: Effects) -> None:
        now = self.clock()
        room.phase = phase
        room.phase_started_at = now
        dur = self._duration(self.lesson(room), phase)
        room.deadline = now + dur if dur is not None else None
        room.paused = False
        room.pause_remaining = None
        self._bump(s, room, "phase_changed", eff, {"phase": phase})

    async def _apply(self, room_id: str, eff: Effects) -> None:
        if eff.cancel_curation:
            task = self._curations.pop(room_id, None)
            if task and not task.done():
                task.cancel()
        if eff.start_curation:
            self._curations[room_id] = asyncio.create_task(
                self._run_curation(room_id, eff.start_curation)
            )
        if eff.cancel_scan or eff.deactivate:
            scan = self._scans.pop(room_id, None)
            if scan and not scan.done():
                scan.cancel()
        if eff.start_scan:
            self._scans[room_id] = asyncio.create_task(self._run_scan(room_id, eff.start_scan))
        if eff.deactivate:
            self.active.discard(room_id)
        for event, roles, pid in eff.events:
            await self.hub.publish(room_id, event, roles=roles, participant_id=pid)

    async def wait_idle(self) -> None:
        """Await outstanding background tasks (tests, graceful shutdown)."""
        for _ in range(5):  # a finished scan may lead to more work; settle a few times
            tasks = [t for t in [*self._curations.values(), *self._scans.values()] if not t.done()]
            if not tasks:
                return
            await asyncio.gather(*tasks, return_exceptions=True)

    # ------------------------------------------------------------------ rooms
    def create_room(self, lesson_key: str) -> dict[str, str]:
        with self.db.session() as s:
            lv = s.get(LessonVersion, lesson_key)
            if lv is None:
                raise ApiError(404, "lesson_not_found")
            from app.domain.lesson import load_lesson_yaml

            lesson = load_lesson_yaml(lv.source_yaml)
            for _ in range(20):
                code = new_code()
                clash = s.scalar(
                    select(Room.id).where(Room.code == code, Room.phase != Phase.ENDED)
                )
                if clash is None:
                    break
            else:  # pragma: no cover
                raise ApiError(503, "no_codes_available")
            instructor_token, projection_key = new_token(), new_token()
            room = Room(
                id=new_id(),
                code=code,
                lesson_key=lv.key,
                lesson_json=lesson.model_dump_json(),
                phase=Phase.LOBBY,
                revision=1,
                node_id=lesson.start_node,
                instructor_token_hash=hash_token(instructor_token),
                projection_token_hash=hash_token(projection_key),
                created_at=self.clock(),
            )
            s.add(room)
        self.active.add(room.id)
        return {
            "room_id": room.id,
            "code": code,
            "instructor_token": instructor_token,
            "projection_key": projection_key,
        }

    async def join(
        self,
        code: str,
        alias: str,
        ai_consent: bool,
        share_consent: bool,
        aggregate_consent: bool = True,
        ai_scope: str = "any",
    ) -> dict[str, str]:
        code = code.strip().upper()
        with self.db.session() as s:
            room = s.scalar(select(Room).where(Room.code == code, Room.phase != Phase.ENDED))
            if room is None:
                raise ApiError(404, "room_not_found", "No active room with that code")
            room_id = room.id
        async with self.lock(room_id):
            with self.db.session() as s:
                count = s.scalar(
                    select(func.count())
                    .select_from(Participant)
                    .where(Participant.room_id == room_id)
                )
                if (count or 0) >= 200:
                    raise ApiError(409, "room_full")
                token = new_token()
                p = Participant(
                    id=new_id(),
                    room_id=room_id,
                    alias=alias,
                    token_hash=hash_token(token),
                    ai_consent=ai_consent,
                    share_consent=share_consent,
                    aggregate_consent=aggregate_consent,
                    ai_scope=ai_scope,
                    joined_at=self.clock(),
                )
                s.add(p)
        await self.hub.publish(
            room_id, {"type": "progress_changed"}, roles={"instructor", "projection"}
        )
        return {"room_id": room_id, "participant_id": p.id, "token": token}

    async def delete_room(self, room_id: str) -> None:
        async with self.lock(room_id):
            for tasks in (self._curations, self._scans):
                task = tasks.pop(room_id, None)
                if task:
                    task.cancel()
            with self.db.session() as s:
                room = self._room(s, room_id)
                s.delete(room)
            self.active.discard(room_id)
            self._lessons.pop(room_id, None)
        await self.hub.close_room(room_id)

    def purge_expired(self) -> int:
        cutoff = self.clock() - self.settings.retention_days * 86400
        with self.db.session() as s:
            ids = s.scalars(select(Room.id).where(Room.created_at < cutoff)).all()
            if ids:
                s.execute(delete(Room).where(Room.id.in_(ids)))
        for rid in ids:
            self.active.discard(rid)
            self._lessons.pop(rid, None)
        return len(ids)

    # ------------------------------------------------------------------ slides
    def _deck(self, s: Session, room_id: str, status: str = "deck") -> list[Slide]:
        return list(
            s.scalars(
                select(Slide)
                .where(Slide.room_id == room_id, Slide.status == status)
                .order_by(Slide.seq)
            )
        )

    def _next_seq(self, s: Session, room_id: str) -> int:
        cur = s.scalar(select(func.max(Slide.seq)).where(Slide.room_id == room_id))
        return (cur or 0) + 1

    def _add_slides(
        self,
        s: Session,
        room: Room,
        drafts: list[SlideDraft],
        status: str,
        round_id: str | None = None,
        snapshot_id: str | None = None,
    ) -> list[Slide]:
        seq = self._next_seq(s, room.id)
        out = []
        for i, d in enumerate(drafts):
            sl = Slide(
                id=new_id(),
                room_id=room.id,
                round_id=round_id,
                seq=seq + i,
                status=status,
                node_id=room.node_id,
                type=d.content["type"],
                content_json=json.dumps(d.content),
                presenter_notes=d.presenter_notes,
                source_ids_json=json.dumps(d.source_ids),
                provenance=d.provenance,
                snapshot_id=snapshot_id,
                created_at=self.clock(),
                move=d.move,
            )
            s.add(sl)
            out.append(sl)
        s.flush()
        return out

    def _show(self, room: Room, slide: Slide) -> None:
        room.current_slide_id = slide.id
        if slide.shown_at is None:
            slide.shown_at = self.clock()  # shown slides are frozen from here on

    @staticmethod
    def prepared_slides(node: Node) -> list[SlideDraft]:
        def d(content: dict, notes: str | None = None) -> SlideDraft:
            return SlideDraft(validate_slide(content), notes, [], "prepared")

        if node.type in ROUND_NODE_TYPES:
            out = []
            if node.anchor:
                out.append(d({"type": "anchor", "title": node.title, "body": node.anchor}))
            out.append(
                d(
                    {
                        "type": "question",
                        "title": node.title,
                        "prompt": node.question or "",
                        **(
                            {"note": "From memory: no notes, no AI"}
                            if node.type == "retrieval"
                            else {}
                        ),
                    },
                    "Launch the retrieval round: answers come from memory, without AI."
                    if node.type == "retrieval"
                    else "Launch the inquiry when the room has the question.",
                )
            )
            return out
        if node.type == "exploration":
            return [
                d(
                    {
                        "type": "exploration",
                        "title": node.title,
                        "question": node.anchor or node.title,
                        "note": "Open exploration: hypotheses welcome",
                    },
                    "Explore together; capture open questions for later.",
                )
            ]
        if node.type == "experiment":
            return [d({"type": "experiment", "title": node.title, "body": node.anchor or ""})]
        return [d({"type": "anchor", "title": node.title, "body": node.anchor or ""})]

    def _covered(self, s: Session, room_id: str) -> set[str]:
        return set(
            s.scalars(
                select(CurriculumProgress.objective_id).where(CurriculumProgress.room_id == room_id)
            )
        )

    def _enter_node(self, s: Session, room: Room, node_id: str, eff: Effects) -> None:
        lesson = self.lesson(room)
        try:
            node = lesson.node(node_id)
        except KeyError as exc:
            raise ApiError(400, "unknown_node") from exc
        for c in self._deck(s, room.id, "candidate"):
            c.status = "discarded"
        room.node_id = node.id
        room.round_id = None
        room.recommended_node_id = None
        room.presenter_cue = None
        slides = self._add_slides(s, room, self.prepared_slides(node), "deck")
        self._show(room, slides[0])
        covered = self._covered(s, room.id)
        for oid in node.objective_ids:
            if oid not in covered:
                s.add(
                    CurriculumProgress(
                        room_id=room.id,
                        objective_id=oid,
                        node_id=node.id,
                        presented_at=self.clock(),
                    )
                )
        if node.type not in ROUND_NODE_TYPES and node.next:
            room.recommended_node_id = recommend_next(
                lesson, node, covered | set(node.objective_ids)
            )
        self._set_phase(s, room, Phase.PRESENTING, eff)

    def _install_candidates(
        self,
        s: Session,
        room: Room,
        rnd: Round,
        drafts: list[SlideDraft],
        next_node: str | None,
        source: str,
        eff: Effects,
        cue: str | None = None,
    ) -> None:
        for c in self._deck(s, room.id, "candidate"):
            c.status = "discarded"
        reveal = self._reveal_draft(s, room, rnd)
        if reveal is not None:
            # CR-001 §8: the reveal opens DISCUSSION, so no extra handoff is needed.
            drafts = [reveal, *drafts]
            cue = "Open with the knowledge reveal. " + (
                cue or (drafts[1].presenter_notes if len(drafts) > 1 else "") or ""
            )
        self._add_slides(s, room, drafts, "candidate", rnd.id, rnd.snapshot_id)
        rnd.curation_source = source
        lesson = self.lesson(room)
        node = lesson.node(room.node_id)
        room.recommended_node_id = next_node or recommend_next(
            lesson, node, self._covered(s, room.id)
        )
        room.presenter_cue = (cue or (drafts[0].presenter_notes if drafts else None) or "")[
            :300
        ] or None
        eff.emit({"type": "slides_ready"}, INSTRUCTOR)

    def _fallback_to_ready(self, s: Session, room: Room, eff: Effects, reason: str | None) -> None:
        rnd = s.get(Round, room.round_id) if room.round_id else None
        if rnd is None or rnd.snapshot_json is None:
            raise ApiError(409, "no_snapshot")
        lesson = self.lesson(room)
        drafts, nxt = fallback_slides(
            lesson, lesson.node(room.node_id), Snapshot.from_json(rnd.snapshot_json)
        )
        if reason:
            room.degraded = reason
            eff.emit({"type": "degraded"}, INSTRUCTOR)
        self._install_candidates(s, room, rnd, drafts, nxt, "fallback", eff)
        self._set_phase(s, room, Phase.DISCUSSION_READY, eff)
        eff.cancel_curation = True

    # ------------------------------------------------------------------ rounds
    def _eligible(self, rnd: Round) -> list[str]:
        return list(json.loads(rnd.eligible_json))

    def _responses(self, s: Session, rnd: Round) -> dict[str, Response]:
        return {
            r.participant_id: r
            for r in s.scalars(select(Response).where(Response.round_id == rnd.id))
        }

    def _launch(self, s: Session, room: Room, eff: Effects) -> None:
        node = self.lesson(room).node(room.node_id)
        if node.type not in ROUND_NODE_TYPES:
            raise ApiError(409, "not_an_inquiry", "This node has no inquiry question")
        eligible = list(
            s.scalars(
                select(Participant.id)
                .where(Participant.room_id == room.id, Participant.withdrawn.is_(False))
                .order_by(Participant.joined_at)
            )
        )
        seq = (s.scalar(select(func.max(Round.seq)).where(Round.room_id == room.id)) or 0) + 1
        rnd = Round(
            id=new_id(),
            room_id=room.id,
            seq=seq,
            node_id=node.id,
            started_at=self.clock(),
            eligible_json=json.dumps(eligible),
            kind="retrieval" if node.type == "retrieval" else "inquiry",
        )
        s.add(rnd)
        s.flush()
        for pid in eligible:
            s.add(Response(id=new_id(), round_id=rnd.id, participant_id=pid))
        if self.pool is not None and rnd.kind == "inquiry":
            self._assign_models(s, room, rnd, eligible)
        room.round_id = rnd.id
        room.degraded = None
        room.quiet = False  # a new inquiry is the authorized resume of private work
        # Park the deck on this node's question so it is what the room returns to.
        question = next(
            (
                d
                for d in reversed(self._deck(s, room.id))
                if d.node_id == node.id and d.type == "question"
            ),
            None,
        )
        if question is not None:
            self._show(room, question)
        self._set_phase(s, room, Phase.THINK, eff)

    # ------------------------------------------------------------------ model pool
    def _assign_models(self, s: Session, room: Room, rnd: Round, eligible: list[str]) -> None:
        """CR-002 §5.2: freeze the pool and assign consenting participants at round start."""
        assert self.pool is not None
        cfg = self.pool.cfg
        rnd.pool_version = self.pool.version
        people = s.scalars(select(Participant).where(Participant.id.in_(eligible))).all()
        permitted = {p.id: self.ai_route(p) for p in people}
        prev_round = s.scalar(
            select(Round.id)
            .where(Round.room_id == room.id, Round.seq < rnd.seq, Round.pool_version.is_not(None))
            .order_by(Round.seq.desc())
            .limit(1)
        )
        previous: dict[str, str] = {}
        if prev_round is not None:
            for a in s.scalars(
                select(ModelAssignment).where(ModelAssignment.round_id == prev_round)
            ):
                previous[a.participant_id] = a.model_id
        result = balanced_assign(
            cfg.models,
            permitted,
            permitted,
            seed=rnd.id,
            previous=previous,
            rotate=cfg.assignment.rotate_between_rounds,
        )
        policy = "single" if self.pool.single_model else "balanced_random"
        for pid, mid in result.items():
            s.add(
                ModelAssignment(
                    round_id=rnd.id,
                    participant_id=pid,
                    model_id=mid,
                    pool_version=self.pool.version,
                    policy=policy,
                    seed=rnd.id,
                    assigned_at=self.clock(),
                )
            )

    def _model_exhausted(self, s: Session, room_id: str, mid: str) -> bool:
        assert self.pool is not None
        cap = self.pool.entry(mid).max_tokens_per_room
        if cap is None:
            return False
        used = s.scalar(
            select(
                func.coalesce(
                    func.sum(UsageRecord.prompt_tokens + UsageRecord.completion_tokens), 0
                )
            ).where(UsageRecord.room_id == room_id, UsageRecord.pool_model == mid)
        )
        return int(used or 0) >= cap

    def _least_loaded(self, s: Session, rnd: Round, options: list[str]) -> str | None:
        pool = self.pool
        assert pool is not None
        options = [m for m in options if not self._model_exhausted(s, rnd.room_id, m)]
        if not options:
            return None
        load = dict.fromkeys(pool.model_ids, 0)
        for m in s.scalars(
            select(ModelAssignment.model_id).where(ModelAssignment.round_id == rnd.id)
        ):
            load[m] = load.get(m, 0) + 1
        return min(options, key=lambda m: (load[m] / pool.entry(m).weight, m))

    def _tutor_model(self, s: Session, rnd: Round, p: Participant) -> str:
        """The participant's model for this round; assigns on first use if they had none."""
        assert self.pool is not None
        a = s.scalar(
            select(ModelAssignment).where(
                ModelAssignment.round_id == rnd.id, ModelAssignment.participant_id == p.id
            )
        )
        if a is None:
            route = self.ai_route(p)
            if not route:
                raise ApiError(
                    409, "ai_unavailable", "No AI model here matches your privacy choice"
                )
            pick = self._least_loaded(s, rnd, route)
            if pick is None:
                raise ApiError(409, "budget_exhausted", "The class AI budget is used up")
            a = ModelAssignment(
                round_id=rnd.id,
                participant_id=p.id,
                model_id=pick,
                pool_version=self.pool.version,
                policy="late",
                seed=rnd.id,
                assigned_at=self.clock(),
            )
            s.add(a)
            s.flush()
        if (
            self._model_exhausted(s, rnd.room_id, a.model_id)
            and self._switch_model(s, rnd, p, a, "model_budget") is None
        ):
            raise ApiError(409, "budget_exhausted", "The class AI budget is used up")
        return a.model_id

    def _switch_model(
        self, s: Session, rnd: Round, p: Participant, a: ModelAssignment, reason: str
    ) -> str | None:
        """Bounded failover (CR-002 §5.2): at most once per round, only to a permitted model.

        Records the switch and tells the learner; switched_from marks the pairing so it is
        excluded from clean per-model comparisons.
        """
        assert self.pool is not None
        if self.pool.cfg.assignment.failover != "pool" or a.switched_from is not None:
            return None
        alt = self._least_loaded(s, rnd, [m for m in self.ai_route(p) if m != a.model_id])
        if alt is None:
            return None
        a.switched_from, a.model_id = a.model_id, alt
        a.switch_reason, a.switched_at = reason[:24], self.clock()
        s.add(
            DialogueTurn(
                round_id=rnd.id,
                participant_id=p.id,
                role="system",
                text=ASSISTANT_CHANGED,
                request_id=f"switch-{new_id()}",
                created_at=self.clock(),
            )
        )
        return alt

    async def _call_tutor(
        self, mid: str, ctx: TutorContext
    ) -> tuple[TutorOutput | None, Usage, str, int]:
        assert self.pool is not None
        provider = self.pool.get(mid)
        begun = time.monotonic()
        result: TutorOutput | None = None
        usage = Usage(provider=provider.name, model="")
        status = "ok"
        try:
            timeout = min(self.settings.ai_timeout_seconds, max(3.0, ctx.remaining_seconds + 5.0))
            async with self.pool.sem(mid), self.ai_sem:
                result, usage = await asyncio.wait_for(
                    provider.tutor(ctx, timeout=timeout), timeout=timeout + 0.5
                )
        except (ProviderError, ValidationError, TimeoutError) as exc:
            status = getattr(exc, "status", "timeout")
            log.warning("tutor failed on model=%s: %s", mid, _describe(exc))
        return result, usage, status, int((time.monotonic() - begun) * 1000)

    def _after_think(self, s: Session, room: Room, eff: Effects) -> None:
        rnd = s.get(Round, room.round_id) if room.round_id else None
        if rnd is not None:
            # CR-004: system-generated, never an answer. The draft text stays a draft.
            for r in self._responses(s, rnd).values():
                if r.initial_status == "draft" and r.initial_disposition is None:
                    r.initial_disposition = NOT_SUBMITTED
        lesson = self.lesson(room)
        scan = lesson.node(room.node_id).knowledge_scan
        if scan is not None and scan.enabled and lesson.policy.knowledge_scan_enabled:
            self._enter_scan(s, room, eff)
        else:
            self._to_dialogue_or_revise(s, room, eff)

    def _to_dialogue_or_revise(self, s: Session, room: Room, eff: Effects) -> None:
        rnd = s.get(Round, room.round_id)
        assert rnd is not None
        if rnd.kind == "retrieval":
            # CR-002 §4.5/§10: unassisted, so no DIALOGUE or REVISE; straight to discussion prep.
            self._enter_curate(s, room, eff)
            return
        consenting = s.scalar(
            select(func.count())
            .select_from(Participant)
            .where(Participant.id.in_(self._eligible(rnd)), Participant.ai_consent.is_(True))
        )
        if self.ai_enabled and consenting:
            self._set_phase(s, room, Phase.DIALOGUE, eff)
        else:
            self._set_phase(s, room, Phase.REVISE, eff)

    # ------------------------------------------------------------------ knowledge scan
    def _enter_scan(self, s: Session, room: Room, eff: Effects) -> None:
        """Freeze independent-phase answers and assess them (CR-001 §4.1, §8)."""
        rnd = s.get(Round, room.round_id)
        assert rnd is not None
        lesson = self.lesson(room)
        node = lesson.node(room.node_id)
        scan = node.knowledge_scan
        assert scan is not None
        eligible = self._eligible(rnd)
        responses = self._responses(s, rnd)
        people = {
            p.id: p for p in s.scalars(select(Participant).where(Participant.id.in_(eligible)))
        }
        ks_id = new_id()
        answers: list[dict[str, str]] = []
        counts = {
            "eligible": len(eligible),
            "submitted": 0,
            "abstained": 0,
            "missing": 0,
            "ai_opt_out": 0,
            "not_scored": 0,
            "facilitator_excluded": 0,
        }
        dispositions: dict[str, int] = {}
        for pid in stable_order(ks_id, eligible):
            r, p = responses.get(pid), people.get(pid)
            disp = (r.initial_disposition if r is not None else None) or "not_submitted"
            dispositions[disp] = dispositions.get(disp, 0) + 1
            if r is None or p is None or r.initial_status != "submitted":
                # abstained, draft-only or absent: never scored, reported separately
                key = (
                    "abstained" if r is not None and r.initial_status == "abstained" else "missing"
                )
                counts[key] += 1
                continue
            if p.is_facilitator:
                # Prepared exposure: distinguished from the unprepared baseline (AT4-03).
                counts["facilitator_excluded"] += 1
                continue
            if disp not in RUBRIC_SCORED and disp != "not_submitted":
                # Premise challenges, "question unclear" etc. are contributions, not levels.
                counts["not_scored"] += 1
                continue
            counts["submitted"] += 1
            entry = {
                "answer_id": f"a{len(answers) + 1}",
                "participant_id": pid,
                "text": r.initial_text,
            }
            if not p.ai_consent:
                entry["exclude"] = "ai_opt_out"  # never sent to the model
                counts["ai_opt_out"] += 1
            answers.append(entry)
        ks = KnowledgeSnapshot(
            id=ks_id,
            room_id=room.id,
            round_id=rnd.id,
            stage="initial",
            rubric_version=scan.rubric_version,
            rubric_json=scan.model_dump_json(),
            status="pending",
            answers_json=json.dumps(answers),
            counts_json=json.dumps({**counts, "dispositions": dispositions}),
            prompt_version=PROMPT_VERSION,
            created_at=self.clock(),
        )
        s.add(ks)
        rnd.knowledge_snapshot_id = ks_id
        if self.provider is None or not any("exclude" not in a for a in answers):
            ks.status = "unavailable"
            ks.completed_at = self.clock()
            s.flush()
            persist(s, ks, {}, {}, "")
            self._to_dialogue_or_revise(s, room, eff)
            return
        self._set_phase(s, room, Phase.SCAN, eff)
        eff.start_scan = ks_id

    def _leave_scan(self, s: Session, room: Room, eff: Effects) -> None:
        self._to_dialogue_or_revise(s, room, eff)
        eff.cancel_scan = True

    async def _assess_batch(
        self, ks_id: str, question: str, scan: Any, batch: list[dict[str, str]], timeout: float
    ) -> tuple[dict[str, ValidatedAnswer], Usage, str, int]:
        provider = self._role_provider("assessor")
        assert provider is not None
        started = time.monotonic()
        usage = Usage(provider=provider.name, model="")
        texts = {a["answer_id"]: a["text"] for a in batch}
        inp = build_assess_input(ks_id, question, scan, list(texts.items()))
        try:
            async with self.ai_sem:
                out, usage = await asyncio.wait_for(
                    provider.assess(inp, timeout=timeout), timeout=timeout + 0.5
                )
            validated = validate_assessment(out, ks_id, scan, texts)
            status = "ok"
        except (ProviderError, AssessmentRejected, ValidationError, TimeoutError) as exc:
            log.warning("assessment batch failed: %s", _describe(exc))
            validated = {}
            status = getattr(exc, "status", "invalid")
        return validated, usage, status, int((time.monotonic() - started) * 1000)

    async def _run_scan(self, room_id: str, ks_id: str) -> None:
        assert self.provider is not None
        with self.db.session() as s:
            room = s.get(Room, room_id)
            ks = s.get(KnowledgeSnapshot, ks_id)
            if room is None or ks is None or ks.status != "pending":
                return
            node = self.lesson(room).node(room.node_id)
            scan = node.knowledge_scan
            todo = [a for a in json.loads(ks.answers_json) if "exclude" not in a]
            remaining = max(1.0, (room.deadline or self.clock() + 20) - self.clock())
        batches = [todo[i : i + BATCH_SIZE] for i in range(0, len(todo), BATCH_SIZE)]
        tasks = [
            asyncio.create_task(
                self._assess_batch(ks_id, node.question or node.title, scan, b, remaining)
            )
            for b in batches
        ]
        done, pending = await asyncio.wait(tasks, timeout=max(0.5, remaining - 0.25))
        for t in pending:
            t.cancel()
        validated: dict[str, ValidatedAnswer] = {}
        failures: dict[str, str] = {}
        usages: list[tuple[Usage, str, int]] = []
        for batch, task in zip(batches, tasks, strict=True):
            if task in done and not task.cancelled() and task.exception() is None:
                v, usage, status, latency = task.result()
                usages.append((usage, status, latency))
                validated.update(v)
                for a in batch:
                    if a["answer_id"] not in v:
                        failures[a["answer_id"]] = "invalid_output" if status != "ok" else "skipped"
            else:
                for a in batch:
                    failures[a["answer_id"]] = "timeout"

        eff = Effects()
        async with self.lock(room_id):
            with self.db.session() as s:
                room_obj = s.get(Room, room_id)
                ks_obj = s.get(KnowledgeSnapshot, ks_id)
                if room_obj is None or ks_obj is None:
                    return
                room, ks = room_obj, ks_obj
                for usage, status, latency in usages:
                    self._record_usage(s, room, "assessor", usage, status, latency)
                if ks.status not in ("pending", "timeout"):
                    log.info("discarding assessments for skipped scan %s", ks_id)
                    return
                late = ks.status == "timeout"
                assessor = self._role_provider("assessor")
                assert assessor is not None
                provenance = f"{assessor.name}:{usages[0][0].model}" if usages else ""
                persist(s, ks, validated, failures, provenance[:120])
                ks.status = (
                    "complete"
                    if len(validated) == len(todo)
                    else "partial"
                    if validated
                    else "unavailable"
                )
                ks.completed_at = self.clock()
                ks.provenance = provenance[:120] or None
                counts = json.loads(ks.counts_json)
                counts.update(assessed=len(validated), failed=len(todo) - len(validated), late=late)
                ks.counts_json = json.dumps(counts)
                eff.emit({"type": "knowledge_ready"}, INSTRUCTOR)
                if ks.status == "unavailable" and not room.degraded:
                    room.degraded = "Knowledge scan unavailable; continuing without it"
                    eff.emit({"type": "degraded"}, INSTRUCTOR)
                rnd = s.get(Round, room.round_id) if room.round_id else None
                if (
                    room.phase == Phase.SCAN
                    and not room.paused
                    and rnd is not None
                    and rnd.knowledge_snapshot_id == ks_id
                ):
                    self._to_dialogue_or_revise(s, room, eff)
        self._scans.pop(room_id, None)
        await self._apply(room_id, eff)

    def _reveal_draft(self, s: Session, room: Room, rnd: Round) -> SlideDraft | None:
        if not rnd.knowledge_snapshot_id:
            return None
        ks = s.get(KnowledgeSnapshot, rnd.knowledge_snapshot_id)
        lesson = self.lesson(room)
        node = lesson.node(rnd.node_id)
        scan = node.knowledge_scan
        if ks is None or scan is None or not scan.reveal_enabled:
            return None
        if not lesson.policy.strategies.active("collective_reveal"):
            return None
        if ks.status not in ("complete", "partial"):
            return None
        answers = load_assessed(s, ks)
        if not answers:
            return None
        content = validate_slide(
            reveal_content(
                title=node.title,
                question=node.question or "",
                concepts=scan.concepts,
                answers=answers,
                policy=lesson.policy,
            )
        )
        counts = json.loads(ks.counts_json)
        typical = median_band(answers)
        label = BAND_LABELS[lesson.policy.band_labels].get(typical or "", "n/a")
        notes = (
            f"Provisional, answer-level, from {len(answers)} assessed of "
            f"{counts.get('submitted', 0)} submitted answers"
            f"{' (partial scan)' if ks.status == 'partial' else ''}. "
            f"Typical answer: {label}. Pitch the discussion there, then deepen."
        )
        return SlideDraft(content, notes[:300], [], "knowledge_scan")

    def _enter_curate(self, s: Session, room: Room, eff: Effects) -> None:
        rnd = s.get(Round, room.round_id)
        assert rnd is not None
        eligible = self._eligible(rnd)
        responses = self._responses(s, rnd)
        people = {
            p.id: p for p in s.scalars(select(Participant).where(Participant.id.in_(eligible)))
        }
        snapshot_id = new_id()
        snap = Snapshot(snapshot_id, rnd.id, rnd.node_id, len(eligible))
        for i, pid in enumerate(stable_order(snapshot_id, eligible)):
            r, p = responses.get(pid), people.get(pid)
            if r is None or p is None:
                continue
            initial = r.initial_text if r.initial_status == "submitted" else ""
            revised = r.revised_status == "submitted" and not r.revised_unchanged
            final = r.revised_text if r.revised_status == "submitted" else initial
            snap.responses.append(
                SnapResponse(
                    rid=f"r{i + 1}",
                    label=label_for(i),
                    participant_id=pid,
                    initial=initial,
                    final=final,
                    revised=revised,
                    share=p.share_consent,
                    ai=p.ai_consent,
                    disposition=r.initial_disposition or "answered",
                )
            )
        rnd.snapshot_id = snapshot_id
        rnd.snapshot_json = snap.to_json()
        self._set_phase(s, room, Phase.CURATE, eff)
        if self.provider is None or not snap.for_ai():
            self._fallback_to_ready(s, room, eff, None)
        elif room.tokens_used >= self.settings.room_token_budget:
            self._fallback_to_ready(s, room, eff, "Token budget reached; using simple slides")
        else:
            eff.start_curation = snapshot_id

    async def _run_curation(self, room_id: str, snapshot_id: str) -> None:
        provider = self._role_provider("curator")
        assert provider is not None
        with self.db.session() as s:
            room = self._room(s, room_id)
            rnd = s.get(Round, room.round_id) if room.round_id else None
            if rnd is None or rnd.snapshot_id != snapshot_id or rnd.snapshot_json is None:
                return
            lesson = self.lesson(room)
            node = lesson.node(room.node_id)
            snap = Snapshot.from_json(rnd.snapshot_json)
            remaining = max(1.0, (room.deadline or self.clock()) - self.clock())
        inp = build_input(lesson, node, snap, int(remaining))
        started = time.monotonic()
        drafts: list[SlideDraft] | None = None
        nxt: str | None = None
        cue: str | None = None
        questions: list[str] = []
        usage = Usage(provider=provider.name, model="")
        status = "ok"
        try:
            async with self.ai_sem:
                out, usage = await asyncio.wait_for(
                    provider.curate(inp, timeout=remaining), timeout=remaining + 0.5
                )
            drafts, nxt = slides_from_output(out, snap, lesson, node, provider.name)
            cue, questions = out.presenter_cue or None, out.open_questions
        except asyncio.CancelledError:
            raise
        except (ProviderError, CurationRejected, ValidationError, TimeoutError) as exc:
            status = getattr(
                exc, "status", "invalid" if isinstance(exc, CurationRejected) else "timeout"
            )
            log.warning("curation failed for room=%s: %s", room_id, _describe(exc))
        latency = int((time.monotonic() - started) * 1000)

        eff = Effects()
        async with self.lock(room_id):
            with self.db.session() as s:
                room_obj = s.get(Room, room_id)
                if room_obj is None:
                    return
                room = room_obj
                self._record_usage(s, room, "curator", usage, status, latency)
                rnd = s.get(Round, room.round_id) if room.round_id else None
                if room.phase != Phase.CURATE or rnd is None or rnd.snapshot_id != snapshot_id:
                    log.info("discarding stale curation for room=%s", room_id)
                    return
                if drafts is None:
                    self._fallback_to_ready(
                        s, room, eff, "Curator unavailable; using simple slides"
                    )
                    eff.cancel_curation = False
                else:
                    for q in questions:
                        s.add(
                            OpenQuestion(
                                room_id=room.id,
                                round_id=rnd.id,
                                text=q,
                                source="curator",
                                created_at=self.clock(),
                            )
                        )
                    self._install_candidates(
                        s, room, rnd, drafts, nxt, f"curator:{provider.name}", eff, cue
                    )
                    self._set_phase(s, room, Phase.DISCUSSION_READY, eff)
        self._curations.pop(room_id, None)
        await self._apply(room_id, eff)

    def _record_usage(
        self,
        s: Session,
        room: Room,
        role: str,
        usage: Usage,
        status: str,
        latency_ms: int,
        pool_model: str | None = None,
    ) -> None:
        if pool_model is None and self.pool is not None and role in ("assessor", "curator"):
            pool_model = self.pool.role(role)
        s.add(
            UsageRecord(
                room_id=room.id,
                role=role,
                provider=usage.provider,
                model=usage.model or "",
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                status=status,
                latency_ms=latency_ms,
                created_at=self.clock(),
                pool_model=pool_model,
            )
        )
        room.tokens_used += usage.prompt_tokens + usage.completion_tokens

    # ------------------------------------------------------------------ commands
    async def command(
        self,
        room_id: str,
        ctype: str,
        expected_revision: int | None,
        idempotency_key: str | None,
        args: dict[str, Any],
    ) -> int:
        eff = Effects()
        async with self.lock(room_id):
            with self.db.session() as s:
                room = self._room(s, room_id)
                if idempotency_key:
                    prior = s.scalar(
                        select(Event).where(
                            Event.room_id == room_id, Event.idempotency_key == idempotency_key
                        )
                    )
                    if prior is not None:
                        return room.revision  # replay: already applied
                if expected_revision is not None and expected_revision != room.revision:
                    raise ApiError(409, "stale_revision", f"Room is at revision {room.revision}")
                if room.phase == Phase.ENDED:
                    raise ApiError(409, "room_ended")
                self._dispatch(s, room, ctype, args, eff)
                s.add(
                    Event(
                        room_id=room.id,
                        revision=room.revision,
                        type=f"command:{ctype}",
                        idempotency_key=idempotency_key,
                        data_json=json.dumps(args)[:1000],
                        created_at=self.clock(),
                    )
                )
                revision = room.revision
        await self._apply(room_id, eff)
        return revision

    def _dispatch(
        self, s: Session, room: Room, ctype: str, args: dict[str, Any], eff: Effects
    ) -> None:
        phase = Phase(room.phase)

        def need(*phases: Phase) -> None:
            if phase not in phases:
                raise ApiError(409, "wrong_phase", f"'{ctype}' is not valid during {phase}")

        match ctype:
            case "start":
                need(Phase.LOBBY)
                self._enter_node(s, room, room.node_id, eff)
            case "launch":
                need(Phase.PRESENTING)
                self._launch(s, room, eff)
            case "pause":
                need(*TIMED_PHASES)
                if room.paused:
                    raise ApiError(409, "already_paused")
                room.paused = True
                room.pause_remaining = max(0.0, (room.deadline or self.clock()) - self.clock())
                room.deadline = None
                self._bump(s, room, "paused", eff)
            case "resume":
                if not room.paused:
                    raise ApiError(409, "not_paused")
                room.paused = False
                room.deadline = self.clock() + (room.pause_remaining or 0.0)
                room.pause_remaining = None
                self._bump(s, room, "resumed", eff)
            case "extend":
                need(*TIMED_PHASES)
                secs = float(args.get("seconds", 60))
                if not 5 <= secs <= 900:
                    raise ApiError(400, "invalid_seconds")
                if room.paused:
                    room.pause_remaining = (room.pause_remaining or 0.0) + secs
                else:
                    room.deadline = (room.deadline or self.clock()) + secs
                self._bump(s, room, "extended", eff, {"seconds": secs})
            case "advance":
                need(
                    Phase.THINK,
                    Phase.SCAN,
                    Phase.DIALOGUE,
                    Phase.REVISE,
                    Phase.CURATE,
                    Phase.DISCUSSION_READY,
                )
                if phase == Phase.THINK:
                    self._after_think(s, room, eff)
                elif phase == Phase.SCAN:
                    self._skip_scan(s, room, eff)
                elif phase == Phase.DIALOGUE:
                    self._set_phase(s, room, Phase.REVISE, eff)
                elif phase == Phase.REVISE:
                    self._enter_curate(s, room, eff)
                elif phase == Phase.CURATE:
                    self._fallback_to_ready(s, room, eff, None)
                else:
                    self._start_discussion(s, room, eff)
            case "skip_ai":
                need(Phase.THINK, Phase.SCAN, Phase.DIALOGUE, Phase.CURATE, Phase.DISCUSSION_READY)
                rnd_kind = (
                    rk.kind if room.round_id and (rk := s.get(Round, room.round_id)) else None
                )
                if phase == Phase.SCAN:
                    self._skip_scan(s, room, eff)
                elif phase == Phase.THINK and rnd_kind == "retrieval":
                    self._enter_curate(s, room, eff)
                elif phase in (Phase.THINK, Phase.DIALOGUE):
                    self._set_phase(s, room, Phase.REVISE, eff)
                elif phase == Phase.CURATE:
                    self._fallback_to_ready(s, room, eff, None)
                else:
                    rnd = s.get(Round, room.round_id) if room.round_id else None
                    if rnd is None or rnd.curation_source == "fallback":
                        raise ApiError(409, "already_fallback")
                    self._fallback_to_ready(s, room, eff, None)
            case "next_slide" | "prev_slide":
                need(Phase.PRESENTING, Phase.DISCUSSION_READY, Phase.DISCUSSION)
                deck = self._deck(s, room.id)
                idx = next((i for i, d in enumerate(deck) if d.id == room.current_slide_id), -1)
                new = idx + (1 if ctype == "next_slide" else -1)
                if not 0 <= new < len(deck):
                    raise ApiError(409, "no_slide")
                self._show(room, deck[new])
                self._bump(s, room, "slide_changed", eff)
            case "goto_node":
                need(Phase.PRESENTING, Phase.DISCUSSION_READY, Phase.DISCUSSION)
                self._enter_node(s, room, str(args.get("node_id", "")), eff)
            case "end":
                room.phase = Phase.ENDED
                room.ended_at = self.clock()
                room.deadline = None
                room.paused = False
                self._bump(s, room, "ended", eff)
                eff.cancel_curation = True
                eff.deactivate = True
            case "quiet_on" | "quiet_off":
                need(
                    Phase.PRESENTING,
                    Phase.THINK,
                    Phase.SCAN,
                    Phase.DIALOGUE,
                    Phase.REVISE,
                    Phase.CURATE,
                    Phase.DISCUSSION_READY,
                    Phase.DISCUSSION,
                )
                want = ctype == "quiet_on"
                if room.quiet == want:
                    raise ApiError(409, "quiet_unchanged")
                room.quiet = want
                self._bump(s, room, "quiet_changed", eff, {"quiet": want})
            case "note":
                text = self._clean(str(args.get("text", "")), 300)
                if not text:
                    raise ApiError(400, "empty_note")
                s.add(
                    OpenQuestion(
                        room_id=room.id,
                        round_id=room.round_id,
                        text=text,
                        source="facilitator",
                        created_at=self.clock(),
                    )
                )
                self._bump(s, room, "note_added", eff)
            case "dismiss_knowledge":
                rnd = s.get(Round, room.round_id) if room.round_id else None
                ks = (
                    s.get(KnowledgeSnapshot, rnd.knowledge_snapshot_id)
                    if rnd and rnd.knowledge_snapshot_id
                    else None
                )
                if ks is None:
                    raise ApiError(409, "no_knowledge_scan")
                ks.status = "dismissed"
                for c in self._deck(s, room.id, "candidate"):
                    if c.type == "knowledge_reveal":
                        c.status = "discarded"  # unpublished only; shown slides stay frozen
                self._bump(s, room, "knowledge_dismissed", eff)
                eff.emit({"type": "slides_ready"}, INSTRUCTOR)
            case "dismiss_help":
                p = s.get(Participant, str(args.get("participant_id", "")))
                if p is None or p.room_id != room.id:
                    raise ApiError(404, "participant_not_found")
                p.help_requested_at = None
                eff.emit({"type": "help_changed"}, INSTRUCTOR)
            case _:
                raise ApiError(400, "unknown_command")

    def is_quiet(self, room: Room) -> bool:
        """Screens-down: explicit toggle, or DISCUSSION under the human_discourse strategy."""
        if room.quiet:
            return True
        return room.phase == Phase.DISCUSSION and self.lesson(room).policy.strategies.active(
            "human_discourse"
        )

    def _skip_scan(self, s: Session, room: Room, eff: Effects) -> None:
        rnd = s.get(Round, room.round_id) if room.round_id else None
        ks = (
            s.get(KnowledgeSnapshot, rnd.knowledge_snapshot_id)
            if rnd and rnd.knowledge_snapshot_id
            else None
        )
        if ks is not None and ks.status == "pending":
            ks.status = "skipped"
        self._leave_scan(s, room, eff)

    def _start_discussion(self, s: Session, room: Room, eff: Effects) -> None:
        cands = self._deck(s, room.id, "candidate")
        for c in cands:
            c.status = "deck"
        if cands:
            self._show(room, cands[0])
        self._set_phase(s, room, Phase.DISCUSSION, eff)

    # ------------------------------------------------------------------ scheduler
    async def tick(self) -> None:
        for room_id in list(self.active):
            try:
                await self.check_room(room_id)
            except Exception:  # noqa: BLE001 - one bad room must not stop the scheduler
                log.exception("tick failed for room %s", room_id)

    async def check_room(self, room_id: str) -> None:
        eff = Effects()
        async with self.lock(room_id):
            with self.db.session() as s:
                room = s.get(Room, room_id)
                if room is None or room.phase == Phase.ENDED:
                    self.active.discard(room_id)
                    return
                phase = Phase(room.phase)
                if room.paused or phase not in TIMED_PHASES or room.round_id is None:
                    return
                now = self.clock()
                due = room.deadline is not None and now >= room.deadline
                elapsed = now - (room.phase_started_at or now)
                rnd = s.get(Round, room.round_id)
                assert rnd is not None
                if phase == Phase.CURATE:
                    if due:
                        self._fallback_to_ready(
                            s, room, eff, "Curator took too long; using simple slides"
                        )
                elif phase == Phase.SCAN:
                    ks = (
                        s.get(KnowledgeSnapshot, rnd.knowledge_snapshot_id)
                        if rnd.knowledge_snapshot_id
                        else None
                    )
                    if ks is None or ks.status != "pending":
                        self._leave_scan(s, room, eff)  # e.g. finished while paused
                    elif due:
                        # Never hold the class for the AI; late results may still land.
                        ks.status = "timeout"
                        room.degraded = "Knowledge scan ran out of time; continuing"
                        eff.emit({"type": "degraded"}, INSTRUCTOR)
                        self._to_dialogue_or_revise(s, room, eff)
                else:
                    resp = self._responses(s, rnd)
                    facilitators = set(
                        s.scalars(
                            select(Participant.id).where(
                                Participant.id.in_(self._eligible(rnd)),
                                Participant.is_facilitator.is_(True),
                            )
                        )
                    )
                    # The facilitator may answer too, but never holds the room up (CR1-01).
                    rs = [
                        resp[p] for p in self._eligible(rnd) if p in resp and p not in facilitators
                    ]
                    if phase == Phase.THINK:
                        done = all(r.initial_status != "draft" for r in rs)
                        if due or (done and elapsed >= self.settings.min_think_seconds):
                            self._after_think(s, room, eff)
                    elif phase == Phase.DIALOGUE:
                        done = all(r.dialogue_done for r in rs)
                        if due or (done and elapsed >= self.settings.min_dialogue_seconds):
                            self._set_phase(s, room, Phase.REVISE, eff)
                    elif phase == Phase.REVISE:
                        done = all(r.revised_status != "draft" for r in rs)
                        if due or done:
                            self._enter_curate(s, room, eff)
        await self._apply(room_id, eff)

    # ------------------------------------------------------------------ participants
    def _participant_round(
        self, s: Session, room_id: str, pid: str, round_id: str, *phases: Phase
    ) -> tuple[Room, Round, Response]:
        room = self._room(s, room_id)
        if room.round_id is None or room.round_id != round_id:
            raise ApiError(409, "stale_round", "That round is no longer active")
        if Phase(room.phase) not in phases:
            raise ApiError(409, "wrong_phase", f"Not available during {room.phase}")
        rnd = s.get(Round, round_id)
        assert rnd is not None
        if pid not in self._eligible(rnd):
            raise ApiError(403, "not_eligible", "You joined after this round started")
        resp = s.scalar(
            select(Response).where(Response.round_id == round_id, Response.participant_id == pid)
        )
        assert resp is not None
        return room, rnd, resp

    def _clean(self, text: str, limit: int) -> str:
        text = text.replace("\x00", "").strip()
        if len(text) > limit:
            raise ApiError(400, "too_long", f"Limit is {limit} characters")
        return text

    async def participant_action(
        self,
        room_id: str,
        pid: str,
        round_id: str,
        action: str,
        text: str = "",
        disposition: str | None = None,
    ) -> None:
        eff = Effects()
        check = False
        async with self.lock(room_id):
            with self.db.session() as s:
                limit = self.settings.max_answer_chars
                if action == "draft_initial":
                    _, _, r = self._participant_round(s, room_id, pid, round_id, Phase.THINK)
                    if r.initial_status == "draft":
                        r.initial_text = self._clean(text, limit)
                    return
                if action == "draft_revised":
                    _, _, r = self._participant_round(s, room_id, pid, round_id, Phase.REVISE)
                    if r.revised_status == "draft":
                        r.revised_text = self._clean(text, limit)
                    return
                if action in ("submit_initial", "abstain_initial"):
                    _, _, r = self._participant_round(s, room_id, pid, round_id, Phase.THINK)
                    if r.initial_status != "draft":
                        raise ApiError(409, "already_submitted", "Your first answer is locked in")
                    # CR-004 dispositions: abstain_initial is the legacy name for a pass.
                    disp = "pass" if action == "abstain_initial" else (disposition or "answered")
                    if disp not in DISPOSITIONS:
                        raise ApiError(400, "unknown_disposition")
                    clean = "" if disp in NO_TEXT else self._clean(text, limit)
                    if disp in TEXT_REQUIRED and not clean:
                        raise ApiError(400, "empty_answer")
                    r.initial_text = clean
                    # Text-bearing dispositions are submissions; a bare pass/unknown is not.
                    r.initial_status = "submitted" if clean else "abstained"
                    r.initial_disposition = disp
                    p = s.get(Participant, pid)
                    if p is not None and p.is_facilitator:
                        r.exposure = FACILITATOR_EXPOSURE
                    r.initial_at = self.clock()
                    check = True
                elif action == "done":
                    _, _, r = self._participant_round(s, room_id, pid, round_id, Phase.DIALOGUE)
                    r.dialogue_done = True
                    check = True
                elif action in REVISED_ACTIONS:
                    _, _, r = self._participant_round(s, room_id, pid, round_id, Phase.REVISE)
                    if r.revised_status != "draft":
                        raise ApiError(409, "already_submitted")
                    r.revised_disposition = REVISED_ACTIONS[action]
                    if action == "undecided_revised":
                        # Undecided after discussion is a legitimate position (CR-004 §6.1).
                        r.revised_text = self._clean(text, limit)
                        r.revised_status = "submitted" if r.revised_text else "abstained"
                    elif action == "submit_revised":
                        clean = self._clean(text, limit)
                        if not clean:
                            raise ApiError(400, "empty_answer")
                        r.revised_text = clean
                        r.revised_status = "submitted"
                    elif action == "unchanged_revised":
                        if r.initial_status != "submitted":
                            raise ApiError(409, "no_initial_answer")
                        r.revised_text = r.initial_text
                        r.revised_unchanged = True
                        r.revised_status = "submitted"
                    else:
                        r.revised_status = "abstained"
                    r.revised_at = self.clock()
                    check = True
                else:
                    raise ApiError(400, "unknown_action")
                eff.emit({"type": "progress_changed"}, {"instructor", "projection"})
                eff.emit({"type": "self_changed"}, {"participant"}, pid)
        await self._apply(room_id, eff)
        if check:
            await self.check_room(room_id)

    async def request_help(self, room_id: str, pid: str, on: bool) -> None:
        async with self.lock(room_id):
            with self.db.session() as s:
                p = s.get(Participant, pid)
                assert p is not None
                p.help_requested_at = self.clock() if on else None
        await self.hub.publish(room_id, {"type": "help_requested"}, roles=INSTRUCTOR)

    async def set_consent(
        self,
        room_id: str,
        pid: str,
        ai: bool,
        share: bool,
        aggregate: bool = True,
        ai_scope: str | None = None,
    ) -> None:
        async with self.lock(room_id):
            with self.db.session() as s:
                p = s.get(Participant, pid)
                assert p is not None
                p.ai_consent, p.share_consent, p.aggregate_consent = ai, share, aggregate
                if ai_scope is not None and ai_scope != p.ai_scope:
                    p.ai_scope = ai_scope
                    # Narrowing the route drops an assignment it no longer permits; the next
                    # tutor request reassigns within the new scope (no silent cloud send).
                    rid = s.scalar(select(Room.round_id).where(Room.id == room_id))
                    a = s.scalar(
                        select(ModelAssignment).where(
                            ModelAssignment.round_id == rid, ModelAssignment.participant_id == pid
                        )
                    )
                    if a is not None and a.model_id not in self.ai_route(p):
                        s.delete(a)
                # Withdrawal applies to anything not yet shown: rebuild an unpublished reveal.
                room = s.get(Room, room_id)
                rnd = s.get(Round, room.round_id) if room and room.round_id else None
                if room is not None and rnd is not None:
                    for c in self._deck(s, room.id, "candidate"):
                        if c.type == "knowledge_reveal":
                            draft = self._reveal_draft(s, room, rnd)
                            if draft is None:
                                c.status = "discarded"
                            else:
                                c.content_json = json.dumps(draft.content)
                                c.presenter_notes = draft.presenter_notes
        await self.hub.publish(room_id, {"type": "progress_changed"}, roles=INSTRUCTOR)

    async def facilitator_participant(self, room_id: str) -> dict[str, str]:
        """CR1-01: a participant identity linked to the facilitator (one per room)."""
        async with self.lock(room_id):
            with self.db.session() as s:
                room = self._room(s, room_id)
                if room.phase == Phase.ENDED:
                    raise ApiError(409, "room_ended")
                token = new_token()
                p = s.scalar(
                    select(Participant).where(
                        Participant.room_id == room_id, Participant.is_facilitator.is_(True)
                    )
                )
                if p is None:
                    p = Participant(
                        id=new_id(),
                        room_id=room_id,
                        alias="Facilitator",
                        token_hash=hash_token(token),
                        ai_consent=True,
                        share_consent=True,
                        aggregate_consent=True,
                        is_facilitator=True,
                        joined_at=self.clock(),
                    )
                    s.add(p)
                else:  # re-issue: the old token stops working
                    p.token_hash = hash_token(token)
                    p.withdrawn = False
                pid = p.id
        await self.hub.publish(room_id, {"type": "progress_changed"}, roles=INSTRUCTOR)
        return {"participant_id": pid, "token": token}

    async def withdraw(self, room_id: str, pid: str) -> None:
        async with self.lock(room_id):
            with self.db.session() as s:
                p = s.get(Participant, pid)
                assert p is not None
                p.withdrawn = True
        await self.hub.publish(room_id, {"type": "progress_changed"}, roles=INSTRUCTOR)

    # ------------------------------------------------------------------ tutor
    def _focus(self, s: Session, rnd: Round, pid: str, node: Node) -> TutorFocus | None:
        if not rnd.knowledge_snapshot_id or node.knowledge_scan is None:
            return None
        ks = s.get(KnowledgeSnapshot, rnd.knowledge_snapshot_id)
        if ks is None or ks.status in ("dismissed", "skipped"):
            return None
        f = own_focus(s, ks, pid, node.knowledge_scan)
        return TutorFocus(demonstrated=f[0], to_explore=f[1]) if f else None

    async def dialogue(
        self,
        room_id: str,
        pid: str,
        round_id: str,
        request_id: str,
        message: str,
        move: str | None = None,
    ) -> dict[str, Any]:
        pending_key = f"{round_id}:{pid}"
        async with self.lock(room_id):
            with self.db.session() as s:
                if self.is_quiet(self._room(s, room_id)):
                    raise ApiError(409, "quiet_mode", "Screens down: the room is talking together")
                room, rnd, resp = self._participant_round(s, room_id, pid, round_id, Phase.DIALOGUE)
                existing = s.scalar(
                    select(DialogueTurn).where(
                        DialogueTurn.round_id == round_id,
                        DialogueTurn.participant_id == pid,
                        DialogueTurn.request_id == request_id,
                        DialogueTurn.role.in_(("tutor", "system")),
                    )
                )
                if existing is not None:  # idempotent replay; never re-bills
                    return _turn(existing)
                if room.paused:
                    raise ApiError(409, "paused", "The instructor paused the room")
                participant = s.get(Participant, pid)
                assert participant is not None
                if not participant.ai_consent:
                    raise ApiError(403, "ai_opt_out", "You chose to work without the AI tutor")
                if self.pool is None:
                    raise ApiError(409, "ai_unavailable")
                if pending_key in self._pending_tutor:
                    raise ApiError(409, "tutor_pending", "Still waiting on the previous reply")
                turns = list(
                    s.scalars(
                        select(DialogueTurn)
                        .where(
                            DialogueTurn.round_id == round_id, DialogueTurn.participant_id == pid
                        )
                        .order_by(DialogueTurn.id)
                    )
                )
                lesson = self.lesson(room)
                tutor_used = sum(1 for t in turns if t.role == "tutor")
                if tutor_used >= lesson.policy.max_tutor_turns:
                    raise ApiError(409, "turn_limit", "You've used all tutor turns this round")
                # Tutoring may never eat the tokens reserved for slide preparation.
                reserve = self.pool.cfg.budget.synthesis_reserve_tokens
                if room.tokens_used >= self.settings.room_token_budget - reserve:
                    raise ApiError(409, "budget_exhausted", "The class AI budget is used up")
                mid = self._tutor_model(s, rnd, participant)
                msg = self._clean(message, self.settings.max_message_chars)
                has_student_turn = any(
                    t.request_id == request_id and t.role == "student" for t in turns
                )
                if msg and not has_student_turn:
                    st = DialogueTurn(
                        round_id=round_id,
                        participant_id=pid,
                        role="student",
                        text=msg,
                        request_id=request_id,
                        created_at=self.clock(),
                    )
                    s.add(st)
                    turns.append(st)
                elif not msg and turns and move is None:
                    raise ApiError(400, "empty_message")
                if not has_student_turn:
                    if msg:
                        turns[-1].move = move  # the student turn added just above
                    elif move is not None:
                        # A ladder button with no text still counts as the learner's turn.
                        st = DialogueTurn(
                            round_id=round_id,
                            participant_id=pid,
                            role="student",
                            text=MOVE_TEXT[move],
                            request_id=request_id,
                            created_at=self.clock(),
                            move=move,
                        )
                        s.add(st)
                        turns.append(st)
                        msg = st.text
                node = lesson.node(room.node_id)
                objective = (
                    lesson.objective(node.objective_ids[0]).description
                    if node.objective_ids
                    else None
                )
                last_tutor = next((t for t in reversed(turns) if t.role == "tutor"), None)
                focus = self._focus(s, rnd, pid, node)
                decision = next_scaffold(
                    previous_level=last_tutor.scaffold_level if last_tutor else None,
                    previous_strategy=last_tutor.strategy_id if last_tutor else None,
                    message=msg,
                    move=move,
                    readiness=last_tutor.readiness if last_tutor else None,
                    all_demonstrated=bool(focus and focus.demonstrated and not focus.to_explore),
                    settings=lesson.policy.strategies,
                )
                ctx = TutorContext(
                    question=node.question or node.title,
                    objective=objective,
                    context=node.context,
                    original_answer=resp.initial_text if resp.initial_status == "submitted" else "",
                    answer_status=resp.initial_status,  # type: ignore[arg-type]
                    disposition=resp.initial_disposition,
                    dialogue=[
                        TutorTurn(
                            role=t.role,  # type: ignore[arg-type]
                            text=t.text,
                            mode=t.mode,
                            readiness=t.readiness,
                        )
                        for t in turns
                        if t.role in ("student", "tutor")
                    ],
                    tutor_turns_used=tutor_used,
                    max_turns=lesson.policy.max_tutor_turns,
                    focus=focus,
                    remaining_seconds=int(max(0, (room.deadline or self.clock()) - self.clock())),
                    scaffold_level=decision.level,
                    strategy=decision.strategy,
                    strategy_guidance=(
                        "Stretch: offer a boundary case, counterexample or tradeoff."
                        if decision.strategy == "extension_question"
                        else LADDER[decision.level]
                    ),
                    learner_move=move,  # type: ignore[arg-type]
                )
                self._pending_tutor.add(pending_key)

        recorded = switched = False
        try:
            out, usage, status, latency = await self._call_tutor(mid, ctx)
            if out is None:
                alt = None
                async with self.lock(room_id):
                    with self.db.session() as s:
                        failed_room = self._room(s, room_id)
                        self._record_usage(s, failed_room, "tutor", usage, status, latency, mid)
                        recorded = True
                        rnd_obj = s.get(Round, round_id)
                        p_obj = s.get(Participant, pid)
                        a = s.scalar(
                            select(ModelAssignment).where(
                                ModelAssignment.round_id == round_id,
                                ModelAssignment.participant_id == pid,
                            )
                        )
                        if rnd_obj is not None and p_obj is not None and a is not None:
                            alt = self._switch_model(s, rnd_obj, p_obj, a, status)
                if alt is not None:
                    mid, switched, recorded = alt, True, False
                    out, usage, status, latency = await self._call_tutor(mid, ctx)
        finally:
            self._pending_tutor.discard(pending_key)

        degraded = False
        async with self.lock(room_id):
            with self.db.session() as s:
                room_obj = s.get(Room, room_id)
                if room_obj is None:
                    raise ApiError(404, "room_not_found")
                if not recorded:
                    self._record_usage(s, room_obj, "tutor", usage, status, latency, mid)
                if out is not None:
                    turn = DialogueTurn(
                        round_id=round_id,
                        participant_id=pid,
                        role="tutor",
                        text=out.message,
                        request_id=request_id,
                        mode=out.mode,
                        readiness=out.readiness,
                        model=usage.model,
                        pool_model=mid,
                        created_at=self.clock(),
                        scaffold_level=ctx.scaffold_level,
                        strategy_id=ctx.strategy,
                    )
                else:
                    turn = DialogueTurn(
                        round_id=round_id,
                        participant_id=pid,
                        role="system",
                        text=TUTOR_UNAVAILABLE,
                        request_id=request_id,
                        created_at=self.clock(),
                    )
                if (out is None or switched) and not room_obj.degraded:
                    room_obj.degraded = (
                        "Some tutor requests failed"
                        if out is None
                        else "A tutor model failed; affected learners were moved to another"
                    )
                    degraded = True
                s.add(turn)
                s.flush()
                result = _turn(turn)
        if degraded:
            await self.hub.publish(room_id, {"type": "degraded"}, roles=INSTRUCTOR)
        return result


MOVE_TEXT = {
    "hint": "Could I have a hint?",
    "explain_basics": "Can you explain the basics I need first?",
    "harder": "Give me something harder to think about.",
}


def _describe(exc: Exception) -> str:
    """Error summary safe for logs: field locations only, never student text."""
    if isinstance(exc, ValidationError):
        locs = {".".join(str(x) for x in e["loc"]) for e in exc.errors(include_input=False)}
        return f"ValidationError at {sorted(locs)[:5]}"
    return f"{type(exc).__name__}: {exc}"[:200]


def _turn(t: DialogueTurn) -> dict[str, Any]:
    return {"role": t.role, "text": t.text, "mode": t.mode, "request_id": t.request_id}
