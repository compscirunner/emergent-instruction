"""Role-filtered read models. Each role gets exactly what it may see, built server-side.

Projection: public slide content, phase prompt, timer, aggregate counts. Nothing else.
Participant: their own answers and dialogue only.
Instructor: orchestration state; no raw private dialogue.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    DialogueTurn,
    KnowledgeSnapshot,
    ModelAssignment,
    OpenQuestion,
    Participant,
    Response,
    Room,
    Round,
    Slide,
)
from app.domain.knowledge import BAND_LABELS, BANDS, band_counts, coverage, median_band, tally
from app.domain.phases import PHASE_PROMPTS, SLIDE_PHASES, Phase
from app.services.engine import REFLECTION_PROMPTS, Engine
from app.services.knowledge import load_assessed


def _remaining(room: Room, now: float) -> float | None:
    if room.paused:
        return room.pause_remaining
    if room.deadline is not None:
        return max(0.0, room.deadline - now)
    return None


def _room_common(engine: Engine, room: Room) -> dict[str, Any]:
    lesson = engine.lesson(room)
    node = lesson.node(room.node_id)
    phase = Phase(room.phase)
    return {
        "id": room.id,
        "code": room.code,
        "title": lesson.title,
        "phase": phase.value,
        "phase_prompt": PHASE_PROMPTS.get(phase),
        "revision": room.revision,
        "paused": room.paused,
        "remaining_seconds": _remaining(room, engine.clock()),
        "round_id": room.round_id,
        "quiet": engine.is_quiet(room),
        "node": {
            "id": node.id,
            "title": node.title,
            "type": node.type,
            "question": node.question,
        },
    }


def _public_slide(s: Session, room: Room) -> dict[str, Any] | None:
    if Phase(room.phase) not in SLIDE_PHASES or room.current_slide_id is None:
        return None
    sl = s.get(Slide, room.current_slide_id)
    if sl is None:
        return None
    return {"id": sl.id, "content": json.loads(sl.content_json)}


def _presenter_slide(sl: Slide | None, index: int | None = None, total: int | None = None):
    if sl is None:
        return None
    return {
        "id": sl.id,
        "content": json.loads(sl.content_json),
        "presenter_notes": sl.presenter_notes,
        "provenance": sl.provenance,
        "move": sl.move,
        "source_count": len(json.loads(sl.source_ids_json)),
        "index": index,
        "total": total,
    }


def _progress(s: Session, engine: Engine, room: Room) -> dict[str, Any]:
    joined = (
        s.scalar(
            select(func.count())
            .select_from(Participant)
            .where(Participant.room_id == room.id, Participant.withdrawn.is_(False))
        )
        or 0
    )
    out: dict[str, Any] = {
        "joined": joined,
        "connected": engine.hub.count(room.id, "participant"),
        "eligible": 0,
        "submitted": 0,
        "abstained": 0,
        "dialogue_done": 0,
        "revised": 0,
        "ai_opt_out": 0,
        # CR-004: how people chose to respond (counts only; never who). Pass is not wrong.
        "dispositions": {},
        "revised_dispositions": {},
    }
    if room.round_id:
        rnd = s.get(Round, room.round_id)
        assert rnd is not None
        eligible = json.loads(rnd.eligible_json)
        rs = list(s.scalars(select(Response).where(Response.round_id == rnd.id)))
        out["eligible"] = len(eligible)
        out["submitted"] = sum(r.initial_status == "submitted" for r in rs)
        out["abstained"] = sum(r.initial_status == "abstained" for r in rs)
        out["dialogue_done"] = sum(r.dialogue_done for r in rs)
        out["revised"] = sum(r.revised_status != "draft" for r in rs)
        for r in rs:
            if r.initial_disposition:
                d = out["dispositions"]
                d[r.initial_disposition] = d.get(r.initial_disposition, 0) + 1
            if r.revised_disposition:
                d = out["revised_dispositions"]
                d[r.revised_disposition] = d.get(r.revised_disposition, 0) + 1
        out["ai_opt_out"] = (
            s.scalar(
                select(func.count())
                .select_from(Participant)
                .where(Participant.id.in_(eligible), Participant.ai_consent.is_(False))
            )
            or 0
        )
    return out


def _knowledge(s: Session, engine: Engine, room: Room) -> dict[str, Any] | None:
    """Presenter-only aggregate knowledge state. Never individual answers or names."""
    if not room.round_id:
        return None
    rnd = s.get(Round, room.round_id)
    if rnd is None or not rnd.knowledge_snapshot_id:
        return None
    ks = s.get(KnowledgeSnapshot, rnd.knowledge_snapshot_id)
    if ks is None:
        return None
    lesson = engine.lesson(room)
    scan = lesson.node(rnd.node_id).knowledge_scan
    counts = json.loads(ks.counts_json)
    out: dict[str, Any] = {
        "status": ks.status,
        "rubric_version": ks.rubric_version,
        "provenance": ks.provenance,
        "counts": counts,
        "concepts": [],
        "bands": [],
        "coverage": None,
        "public_count": 0,
        "typical_band": None,
        "caveat": "Provisional assessment of answers (not people) by "
        + (ks.provenance or "the assessor")
        + ". Not grades; correct or dismiss if it looks wrong.",
    }
    if scan is None or ks.status not in ("complete", "partial", "dismissed"):
        return out
    answers = load_assessed(s, ks)
    tallies = tally(scan.concepts, answers)
    cov = coverage(tallies, len(answers))
    labels = BAND_LABELS[lesson.policy.band_labels]
    bc = band_counts(answers)
    typical = median_band(answers)
    out.update(
        assessed=len(answers),
        public_count=sum(a.public for a in answers),
        coverage={"demonstrated": cov[0], "total": cov[1]} if cov else None,
        bands=[{"band": b, "label": labels[b], "count": bc[b]} for b in BANDS],
        typical_band=labels[typical] if typical else None,
        concepts=[
            {
                "id": t.concept_id,
                "description": t.description,
                "counts": t.counts,
                "public_status": t.public_status,
            }
            for t in tallies
        ],
    )
    return out


def instructor_view(s: Session, engine: Engine, room: Room) -> dict[str, Any]:
    lesson = engine.lesson(room)
    node = lesson.node(room.node_id)
    deck = engine._deck(s, room.id)
    cands = engine._deck(s, room.id, "candidate")
    idx = next((i for i, d in enumerate(deck) if d.id == room.current_slide_id), None)
    current = deck[idx] if idx is not None else None
    phase = Phase(room.phase)
    nxt = None
    if phase == Phase.DISCUSSION_READY and cands:
        nxt = _presenter_slide(cands[0])  # what "Start discussion" will put on screen
    elif phase in (Phase.PRESENTING, Phase.DISCUSSION) and idx is not None and idx + 1 < len(deck):
        nxt = _presenter_slide(deck[idx + 1], idx + 1, len(deck))
    covered = engine._covered(s, room.id)
    help_rows = s.scalars(
        select(Participant)
        .where(Participant.room_id == room.id, Participant.help_requested_at.is_not(None))
        .order_by(Participant.help_requested_at)
    )
    questions = s.scalars(
        select(OpenQuestion.text).where(OpenQuestion.room_id == room.id).order_by(OpenQuestion.id)
    )
    return {
        "role": "instructor",
        "room": _room_common(engine, room),
        "ai": {
            "enabled": engine.ai_enabled,
            "provider": engine.provider.name if engine.provider else "none",
            **_pool_summary(s, engine, room),
        },
        "slide": _presenter_slide(current, idx, len(deck)),
        "next_slide": nxt,
        "candidates": [_presenter_slide(c) for c in cands],
        "cue": room.presenter_cue or (current.presenter_notes if current is not None else None),
        "progress": _progress(s, engine, room),
        "help": [
            {"participant_id": p.id, "alias": p.alias, "since": p.help_requested_at}
            for p in help_rows
        ],
        "objectives": [
            {
                "id": o.id,
                "description": o.description,
                "required": o.required,
                "covered": o.id in covered,
            }
            for o in lesson.objectives
        ],
        "next_nodes": [
            {
                "id": n.id,
                "title": n.title,
                "type": n.type,
                "recommended": n.id == room.recommended_node_id,
            }
            for n in (lesson.node(i) for i in node.next)
        ],
        "all_nodes": [{"id": n.id, "title": n.title, "type": n.type} for n in lesson.nodes],
        "open_questions": list(questions),
        "degraded": room.degraded,
        "usage": {"tokens_used": room.tokens_used, "budget": engine.settings.room_token_budget},
        "knowledge": _knowledge(s, engine, room),
    }


def _pool_summary(s: Session, engine: Engine, room: Room) -> dict[str, Any]:
    """Counts only. Model ids stay out of the presenter view, so the person leading the
    discussion is not nudged by which model helped whom (CR-002 §5.3)."""
    if engine.pool is None:
        return {}
    out: dict[str, Any] = {
        "single_model": engine.pool.single_model,
        "models": len(engine.pool.model_ids),
        "local_only_available": engine.pool.has_local(),
    }
    if room.round_id:
        rows = s.scalars(
            select(ModelAssignment).where(ModelAssignment.round_id == room.round_id)
        ).all()
        out["assigned"] = len(rows)
        out["switched"] = sum(1 for a in rows if a.switched_from)
    return out


def participant_view(s: Session, engine: Engine, room: Room, pid: str) -> dict[str, Any]:
    p = s.get(Participant, pid)
    assert p is not None
    lesson = engine.lesson(room)
    node = lesson.node(room.node_id)
    rnd_view = None
    if room.round_id:
        rnd = s.get(Round, room.round_id)
        assert rnd is not None
        eligible = pid in json.loads(rnd.eligible_json)
        r = s.scalar(
            select(Response).where(Response.round_id == rnd.id, Response.participant_id == pid)
        )
        turns = list(
            s.scalars(
                select(DialogueTurn)
                .where(DialogueTurn.round_id == rnd.id, DialogueTurn.participant_id == pid)
                .order_by(DialogueTurn.id)
            )
        )
        used = sum(t.role == "tutor" for t in turns)
        route = engine.ai_route(p)
        tutor_ok = bool(route) and rnd.kind != "retrieval"
        assigned = s.scalar(
            select(ModelAssignment.model_id).where(
                ModelAssignment.round_id == rnd.id, ModelAssignment.participant_id == pid
            )
        )
        rnd_view = {
            "id": rnd.id,
            "eligible": eligible,
            "question": node.question,
            "initial": (
                {
                    "text": r.initial_text,
                    "status": r.initial_status,
                    "disposition": r.initial_disposition,
                    "exposure": r.exposure,
                }
                if r
                else None
            ),
            "revised": (
                {
                    "text": r.revised_text,
                    "status": r.revised_status,
                    "unchanged": r.revised_unchanged,
                    "disposition": r.revised_disposition,
                }
                if r
                else None
            ),
            "dialogue": [{"role": t.role, "text": t.text, "mode": t.mode} for t in turns],
            "dialogue_done": bool(r and r.dialogue_done),
            "tutor_turns_left": max(0, lesson.policy.max_tutor_turns - used),
            "kind": rnd.kind,
            "tutor_available": tutor_ok,
            # Neutral by default (blind mode): never a model id in a participant payload.
            "assistant_name": (
                engine.pool.public_name(assigned, rnd.id) if engine.pool and tutor_ok else None
            ),
            "ai_note": (
                "No AI model here matches your privacy choice, so you'll work with prompts."
                if p.ai_consent and engine.ai_enabled and not route and rnd.kind != "retrieval"
                else None
            ),
            "reflection_prompts": (
                REFLECTION_PROMPTS if not tutor_ok and rnd.kind != "retrieval" else []
            ),
        }
    return {
        "role": "participant",
        "room": _room_common(engine, room),
        "me": {
            "id": p.id,
            "alias": p.alias,
            "ai_consent": p.ai_consent,
            "share_consent": p.share_consent,
            "aggregate_consent": p.aggregate_consent,
            "ai_scope": p.ai_scope,
            "is_facilitator": p.is_facilitator,
            "help_requested": p.help_requested_at is not None,
        },
        "slide": _public_slide(s, room),
        "round": rnd_view,
    }


def projection_view(s: Session, engine: Engine, room: Room) -> dict[str, Any]:
    prog = _progress(s, engine, room)
    return {
        "role": "projection",
        "room": _room_common(engine, room),
        "slide": _public_slide(s, room),
        "counts": {
            "joined": prog["joined"],
            "eligible": prog["eligible"],
            "submitted": prog["submitted"] + prog["abstained"],
            "revised": prog["revised"],
        },
    }
