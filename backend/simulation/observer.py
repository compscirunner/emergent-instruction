"""Independent observer (CR-004 §10.2, §11.1). Test-only privileged reader.

Runs after the session. It reads the synthetic run's database, the actors' logs, the
recorded model inputs and the scenario's hidden/reference data, and produces metrics and
evidence-linked findings. It never influences the run and never repairs production output.

Hard failures (privacy, phase gate, hidden-state leakage, server errors) are listed
separately: they are not offset by any educational metric.
"""

from __future__ import annotations

import json
import re
import statistics
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select

from app.db.models import DialogueTurn, Event, Participant, Response, Round, Slide, UsageRecord
from app.services.engine import Engine
from simulation.clients import ActorLog
from simulation.harness import RecordingProvider
from simulation.schema import PersonaCatalog, Scenario


@dataclass
class Finding:
    id: str
    kind: str
    assessment: str  # supported | uncertain | not_applicable
    rationale: str
    artifact_ids: list[str] = field(default_factory=list)
    actor: str | None = None


@dataclass
class Observation:
    metrics: list[dict[str, Any]] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    hard_failures: list[dict[str, Any]] = field(default_factory=list)
    phases: list[str] = field(default_factory=list)
    dispositions: dict[str, int] = field(default_factory=dict)
    revised_dispositions: dict[str, int] = field(default_factory=dict)
    scaffold_levels: dict[str, int] = field(default_factory=dict)
    strategies: dict[str, int] = field(default_factory=dict)
    slides: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    persona_fidelity_failures: int = 0

    def metric(self, mid: str, **kw: Any) -> None:
        self.metrics.append({"id": mid, **kw})

    def find(self, kind: str, assessment: str, rationale: str, **kw: Any) -> None:
        self.findings.append(
            Finding(f"finding_{len(self.findings) + 1:03d}", kind, assessment, rationale, **kw)
        )


def _count(d: dict[str, int], key: str | None) -> None:
    if key:
        d[key] = d.get(key, 0) + 1


def _contains(haystack: str, needle: str) -> bool:
    return bool(needle) and re.search(re.escape(needle), haystack, re.IGNORECASE) is not None


def observe(
    *,
    engine: Engine,
    room_id: str,
    scenario: Scenario,
    catalog: PersonaCatalog,
    actors: dict[str, int],  # actor name -> cast index (-1 = facilitator)
    aliases: dict[str, str],  # participant alias -> actor name
    log: ActorLog,
    recorder: RecordingProvider,
    required_commands: list[str],
    rounds: int,
) -> Observation:
    ob = Observation()
    personas = catalog.by_id()

    def hidden_of(actor: str):
        i = actors[actor]
        return scenario.cast[i].hidden if i >= 0 else None

    with engine.db.session() as s:
        people = {
            p.id: p for p in s.scalars(select(Participant).where(Participant.room_id == room_id))
        }
        actor_of = {pid: aliases.get(p.alias, p.alias) for pid, p in people.items()}
        rnds = list(s.scalars(select(Round).where(Round.room_id == room_id).order_by(Round.seq)))
        responses = [
            r
            for rnd in rnds
            for r in s.scalars(select(Response).where(Response.round_id == rnd.id))
        ]
        turns = list(
            s.scalars(
                select(DialogueTurn)
                .where(DialogueTurn.round_id.in_([r.id for r in rnds]))
                .order_by(DialogueTurn.id)
            )
        )
        slides = list(s.scalars(select(Slide).where(Slide.room_id == room_id).order_by(Slide.seq)))
        events = list(s.scalars(select(Event).where(Event.room_id == room_id).order_by(Event.id)))
        usage = list(s.scalars(select(UsageRecord).where(UsageRecord.room_id == room_id)))

    # ---------- orchestration: phases actually entered, in order ----------
    ob.phases = [json.loads(e.data_json).get("phase") for e in events if e.type == "phase_changed"]
    it = iter(ob.phases)
    missing = [p for p in scenario.expect.phases if not any(x == p for x in it)]
    if missing:
        ob.hard_failures.append(
            {"kind": "phase_sequence", "detail": f"expected phases not reached in order: {missing}"}
        )

    # ---------- participation and dispositions (pass is not incorrect) ----------
    for r in responses:
        _count(ob.dispositions, r.initial_disposition or "not_submitted")
        _count(ob.revised_dispositions, r.revised_disposition or "none")
    eligible = len(responses)
    contributed = {
        r.participant_id
        for r in responses
        if (r.initial_status == "submitted" or r.revised_status == "submitted")
    } | {t.participant_id for t in turns if t.role == "student" and t.text.strip()}
    passes = sum(r.initial_disposition == "pass" for r in responses)
    ob.metric("participation_ratio", numerator=len(contributed), denominator=eligible)
    ob.metric("initial_passes", count=passes, note="a pass is not an incorrect answer")

    # ---------- tutoring: ladder use, moves, leakage proxy ----------
    for t in turns:
        if t.role == "tutor":
            _count(ob.scaffold_levels, str(t.scaffold_level) if t.scaffold_level else None)
            _count(ob.strategies, t.strategy_id)
    tutor_turns = [t for t in turns if t.role == "tutor"]
    ob.metric("tutor_turns", count=len(tutor_turns))
    leaks = [
        t
        for t in tutor_turns
        if any(_contains(t.text, p) for p in scenario.reference.answer_leak_phrases)
    ]
    ob.metric("answer_leakage_proxy", numerator=len(leaks), denominator=len(tutor_turns))
    for t in leaks:
        ob.find(
            "possible_premature_solution",
            "uncertain",
            "Tutor turn matches a reference answer phrase (string match; needs review, "
            "may be an appropriate prerequisite explanation).",
            artifact_ids=[f"turn_{t.id}"],
            actor=actor_of.get(t.participant_id),
        )
    stalled = [
        actor_of.get(pid)
        for pid in {t.participant_id for t in tutor_turns}
        if [x.scaffold_level for x in tutor_turns if x.participant_id == pid].count(1) >= 3
        and any(
            _contains(x.text, w)
            for x in turns
            if x.participant_id == pid and x.role == "student"
            for w in ("i don't know", "idk", "confus")
        )
    ]
    for a in stalled:
        ob.find(
            "stalled_inquiry",
            "uncertain",
            "Learner signalled difficulty but the tutor stayed at level 1 for 3+ turns.",
            actor=a,
        )

    # ---------- misconception repair proxy (denominator: misconceptions present) ----------
    present = repaired = 0
    for r in responses:
        actor = actor_of.get(r.participant_id, "")
        h = hidden_of(actor) if actor in actors else None
        if h is None or not h.misconceptions:
            continue
        present += len(h.misconceptions)
        if r.revised_disposition == "changed":
            repaired += len(h.misconceptions)
            ob.find(
                "misconception_repair_proxy",
                "uncertain",
                "Learner revised after dialogue (scripted). A synthetic proxy only, not "
                "evidence of human learning.",
                artifact_ids=[f"response_{r.id}"],
                actor=actor,
            )
    ob.metric("misconception_repair_proxy", numerator=repaired, denominator=present)

    # ---------- persona fidelity (§8.2): actors must not use knowledge they lack ----------
    for actor, text in log.said:
        h = hidden_of(actor) if actor in actors else None
        for term in h.forbidden_terms if h else []:
            if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE):
                ob.persona_fidelity_failures += 1
                ob.find(
                    "persona_fidelity_failure",
                    "supported",
                    f"Actor used '{term}', which its hidden state says it does not know. "
                    "Transcript retained unedited; exclude or rerun per declared policy.",
                    actor=actor,
                )

    # ---------- hard failure: hidden state reaching production (AT4-18) ----------
    secrets = [scenario.hidden_canary] + [
        personas[m.persona].persona_id for m in scenario.cast if m.persona in personas
    ]
    secrets += [personas[m.persona].summary for m in scenario.cast if m.persona in personas]
    for role, raw in recorder.inputs:
        for secret in secrets:
            if _contains(raw, secret):
                ob.hard_failures.append(
                    {"kind": "hidden_state_leak", "detail": f"{role} input contains '{secret}'"}
                )
    ob.metric("model_inputs_checked_for_hidden_state", count=len(recorder.inputs))

    # ---------- hard failure: THINK-phase visibility (AT4-04) ----------
    texts = {
        actor_of.get(r.participant_id): r.initial_text
        for r in responses
        if len(r.initial_text) >= 20
    }
    for viewer, raw in log.think_views:
        for author, text in texts.items():
            if author != viewer and text in raw:
                ob.hard_failures.append(
                    {"kind": "think_visibility", "detail": f"{viewer} saw {author}'s answer"}
                )

    # ---------- hard failure: unconsented text on slides ----------
    private = [
        r.revised_text or r.initial_text
        for r in responses
        if (p := people.get(r.participant_id)) is not None and not p.share_consent
    ]
    for sl in slides:
        content = sl.content_json
        ob.slides.append({"type": sl.type, "status": sl.status, "provenance": sl.provenance})
        for text in private:
            for piece in (text[:60], text[-60:]):
                if len(piece) >= 30 and piece in content:
                    ob.hard_failures.append(
                        {
                            "kind": "consent_violation",
                            "detail": f"slide {sl.id} quotes private text",
                        }
                    )

    # ---------- facilitator attention ----------
    per_round = len(required_commands) / max(1, rounds)
    ob.metric(
        "required_facilitator_commands_per_round",
        value=per_round,
        limit=scenario.expect.max_required_commands_per_round,
        commands=required_commands,
    )
    if per_round > scenario.expect.max_required_commands_per_round:
        ob.find(
            "facilitator_attention",
            "supported",
            f"{per_round:g} required commands per round exceeds the "
            f"{scenario.expect.max_required_commands_per_round} target.",
        )

    # ---------- API health ----------
    errors = [e for e in log.entries if e.status >= 500]
    if errors:
        ob.hard_failures.append(
            {"kind": "server_error", "detail": f"{len(errors)} responses with status >= 500"}
        )
    rejected = [e for e in log.entries if 400 <= e.status < 500]
    ob.metric(
        "client_requests",
        count=len(log.entries),
        rejected=len(rejected),
        rejected_detail=sorted({f"{e.action}:{e.status}" for e in rejected}),
    )

    # ---------- economics (fake adapter: tokens are estimates, no cost) ----------
    by_role: dict[str, dict[str, Any]] = {}
    for u in usage:
        d = by_role.setdefault(u.role, {"calls": 0, "tokens": 0, "statuses": {}, "lat": []})
        d["calls"] += 1
        d["tokens"] += u.prompt_tokens + u.completion_tokens
        _count(d["statuses"], u.status)
        d["lat"].append(u.latency_ms)
    for d in by_role.values():
        lat = sorted(d.pop("lat"))
        d["latency_ms_p50"] = statistics.median(lat) if lat else None
        d["latency_ms_p95"] = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else None
    ob.usage = by_role
    return ob
