"""Curation: frozen snapshots, validated AI output → public slides, deterministic fallback.

The model never sees participant ids, aliases or consent-excluded text, and never writes
student quotations: it cites anonymous snapshot ids and the server resolves exact excerpts.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from app.domain.lesson import Lesson, Node
from app.domain.slides import validate_slide
from app.domain.strategies import MOVE_STRATEGY, StrategySettings
from app.providers.base import (
    CBridge,
    CContrast,
    CExploration,
    CMisconception,
    CQuestion,
    CQuote,
    CShowCall,
    CSummary,
    CuratorInput,
    CuratorOutput,
    CuratorResponse,
    NodeOption,
)

EXCERPT_CHARS = 280


class CurationRejected(ValueError):
    """Model output referenced unknown ids or otherwise failed server validation."""


@dataclass
class SnapResponse:
    rid: str  # anonymous id: r1, r2, ...
    label: str  # "Response A"
    participant_id: str
    initial: str
    final: str
    revised: bool
    share: bool
    ai: bool
    disposition: str = "answered"  # CR-004; old snapshots default to answered


@dataclass
class Snapshot:
    snapshot_id: str
    round_id: str
    node_id: str
    eligible_count: int
    responses: list[SnapResponse] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(
            {
                "snapshot_id": self.snapshot_id,
                "round_id": self.round_id,
                "node_id": self.node_id,
                "eligible_count": self.eligible_count,
                "responses": [r.__dict__ for r in self.responses],
            }
        )

    @classmethod
    def from_json(cls, raw: str) -> Snapshot:
        d = json.loads(raw)
        return cls(
            snapshot_id=d["snapshot_id"],
            round_id=d["round_id"],
            node_id=d["node_id"],
            eligible_count=d["eligible_count"],
            responses=[SnapResponse(**r) for r in d["responses"]],
        )

    def quotable(self) -> dict[str, SnapResponse]:
        """Responses whose authors allowed anonymous public sharing."""
        return {r.rid: r for r in self.responses if r.share and r.final.strip()}

    def for_ai(self) -> list[SnapResponse]:
        """Responses that may be sent to the curator model: shareable AND AI-consented."""
        return [r for r in self.responses if r.share and r.ai and r.final.strip()]


def stable_order(snapshot_id: str, participant_ids: list[str]) -> list[str]:
    """Order unrelated to join order, so labels can't be mapped back to people."""
    return sorted(
        participant_ids, key=lambda pid: hashlib.sha256(f"{snapshot_id}:{pid}".encode()).digest()
    )


def label_for(i: int) -> str:
    letters = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        letters = chr(65 + rem) + letters
    return f"Response {letters}"


def excerpt(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= EXCERPT_CHARS:
        return text
    cut = text[: EXCERPT_CHARS - 1].rsplit(" ", 1)[0]
    return cut + "…"


@dataclass
class SlideDraft:
    content: dict  # validated public content
    presenter_notes: str | None
    source_ids: list[str]
    provenance: str
    move: str | None = None  # CR-002 discussion-move tag (presenter-only metadata)


def allowed_next(lesson: Lesson, node: Node) -> list[NodeOption]:
    return [
        NodeOption(id=n.id, title=n.title, type=n.type, anchor=n.anchor)
        for n in (lesson.node(i) for i in node.next)
    ]


# Generated slide types and the strategy each depends on (None = always allowed).
SLIDE_STRATEGY: dict[str, str | None] = {
    "contrast": None,
    "quote": None,
    "question": None,
    "bridge": None,
    "exploration": None,
    "summary": None,
    "misconception": "culture_of_error",
    "show_call": "public_reasoning",
}


def allowed_slide_types(st: StrategySettings) -> list[str]:
    return [t for t, sid in SLIDE_STRATEGY.items() if sid is None or st.active(sid)]


def allowed_moves(st: StrategySettings) -> list[str]:
    return [m for m in MOVE_STRATEGY if st.move_allowed(m)]


def build_input(lesson: Lesson, node: Node, snap: Snapshot, remaining: int) -> CuratorInput:
    objective = None
    if node.objective_ids:
        objective = lesson.objective(node.objective_ids[0]).description
    elif lesson.objectives:
        objective = "; ".join(o.description for o in lesson.objectives if o.required) or None
    return CuratorInput(
        snapshot_id=snap.snapshot_id,
        question=node.question or node.title,
        objective=objective,
        context=node.context,
        expected_misconceptions=node.expected_misconceptions,
        responses=[
            CuratorResponse(
                id=r.rid,
                initial=r.initial,
                final=r.final,
                revised=r.revised,
                disposition=r.disposition,
            )
            for r in snap.for_ai()
        ],
        total_participants=snap.eligible_count,
        allowed_next=allowed_next(lesson, node),
        remaining_seconds=remaining,
        round_kind="retrieval" if node.type == "retrieval" else "inquiry",
        allowed_slide_types=allowed_slide_types(lesson.policy.strategies),
        allowed_moves=allowed_moves(lesson.policy.strategies),
    )


def _excerpts(ids: list[str], snap: Snapshot) -> list[dict]:
    quotable = snap.quotable()
    return [
        {
            "label": quotable[i].label,
            "text": excerpt(quotable[i].final),
            "revised": quotable[i].revised,
        }
        for i in ids
    ]


def slides_from_output(
    out: CuratorOutput, snap: Snapshot, lesson: Lesson, node: Node, provider: str
) -> tuple[list[SlideDraft], str | None]:
    """Validate curator output against the frozen snapshot. Raises CurationRejected."""
    if out.snapshot_id != snap.snapshot_id:
        raise CurationRejected("snapshot id mismatch")
    ai_ids = {r.rid for r in snap.for_ai()}
    allowed = {n.id for n in allowed_next(lesson, node)}

    def check_ids(ids: list[str]) -> list[str]:
        unknown = [i for i in ids if i not in ai_ids]
        if unknown:
            raise CurationRejected(f"unknown response ids: {unknown}")
        if len(set(ids)) != len(ids):
            raise CurationRejected("duplicate response ids")
        return ids

    for t in out.themes:
        check_ids(list(dict.fromkeys(t.response_ids)))
    if out.next_node_id is not None and out.next_node_id not in allowed:
        raise CurationRejected(f"next_node_id '{out.next_node_id}' not allowed")

    prov = f"curator:{provider}"
    strategies = lesson.policy.strategies
    permitted = set(allowed_slide_types(strategies))
    drafts: list[SlideDraft] = []
    for sl in out.slides:
        if sl.type not in permitted:
            continue  # registry-disabled strategy: drop the suggestion, keep the rest
        move = sl.move if strategies.move_allowed(sl.move) else None
        notes = sl.presenter_notes or None
        content: dict
        sources: list[str] = []
        match sl:
            case CContrast():
                sources = check_ids(sl.response_ids)
                content = {
                    "type": "contrast",
                    "title": sl.title,
                    "prompt": sl.prompt,
                    "excerpts": _excerpts(sources, snap),
                }
            case CQuote():
                sources = check_ids(sl.response_ids)
                content = {
                    "type": "quote",
                    "title": sl.title,
                    "prompt": sl.prompt,
                    "excerpts": _excerpts(sources, snap),
                }
            case CMisconception():
                sources = check_ids(sl.response_ids)
                content = {
                    "type": "misconception",
                    "title": sl.title,
                    "statement": sl.statement,
                    "prompt": sl.prompt,
                }
            case CQuestion():
                content = {"type": "question", "title": sl.title, "prompt": sl.prompt}
            case CBridge():
                if sl.concept_id not in allowed:
                    raise CurationRejected(f"bridge to disallowed node '{sl.concept_id}'")
                target = lesson.node(sl.concept_id)
                # Prefer prepared factual content over generated text.
                body = target.anchor or sl.body
                content = {"type": "bridge", "title": target.title, "body": body}
                if not target.anchor:
                    content["note"] = "AI-written summary; check before relying on it"
            case CExploration():
                content = {
                    "type": "exploration",
                    "title": sl.title,
                    "question": sl.question,
                    "evidence": sl.evidence,
                    "uncertainties": sl.uncertainties,
                    "steps": sl.steps,
                    "note": "Open question: hypotheses, not established answers",
                }
            case CSummary():
                content = {"type": "summary", "title": sl.title, "points": sl.points}
            case CShowCall():
                sources = check_ids([sl.response_id])
                content = {
                    "type": "show_call",
                    "title": sl.title,
                    "excerpt": _excerpts(sources, snap)[0],
                    "prompt": sl.prompt,
                    "follow_up": sl.follow_up,
                    "note": "Shared anonymously to think with, not to judge",
                }
        try:
            content = validate_slide(content)
        except ValueError as exc:
            raise CurationRejected(f"slide failed schema validation: {exc}") from exc
        drafts.append(SlideDraft(content, notes, sources, prov, move))
    if not drafts:
        raise CurationRejected("no slides permitted by the lesson's strategies")
    return drafts, out.next_node_id


def fallback_slides(
    lesson: Lesson, node: Node, snap: Snapshot
) -> tuple[list[SlideDraft], str | None]:
    """Deterministic, AI-free discussion deck: real shared answers in stable order + bridge."""
    quotable = list(snap.quotable().values())[:3]
    drafts: list[SlideDraft] = []
    if quotable:
        ids = [r.rid for r in quotable]
        drafts.append(
            SlideDraft(
                validate_slide(
                    {
                        "type": "quote",
                        "title": "What the room said",
                        "prompt": node.question or "",
                        "excerpts": _excerpts(ids, snap),
                        "note": f"{len(quotable)} of {len(snap.quotable())} shared responses, "
                        "in a fixed order",
                    }
                ),
                "Ask what these answers have in common and where they differ.",
                ids,
                "fallback",
            )
        )
    else:
        drafts.append(
            SlideDraft(
                validate_slide(
                    {
                        "type": "question",
                        "title": "Let's think together",
                        "prompt": node.question or node.title,
                    }
                ),
                "No shareable responses. Try a quick pair discussion.",
                [],
                "fallback",
            )
        )
    nxt = recommend_next(lesson, node, covered=set())
    if nxt:
        target = lesson.node(nxt)
        drafts.append(
            SlideDraft(
                validate_slide(
                    {"type": "bridge", "title": target.title, "body": target.anchor or ""}
                ),
                "Connect the room's ideas to this next step.",
                [],
                "fallback",
            )
        )
    return drafts, nxt


def recommend_next(lesson: Lesson, node: Node, covered: set[str]) -> str | None:
    """Prefer a next node that advances an uncovered required objective."""
    if not node.next:
        return None
    required = {o.id for o in lesson.objectives if o.required} - covered
    for nid in node.next:
        reach = lesson.reachable_from(nid)
        if any(required & set(lesson.node(r).objective_ids) for r in reach):
            # Prefer the node that directly covers it.
            direct = [n for n in node.next if required & set(lesson.node(n).objective_ids)]
            return direct[0] if direct else nid
    return node.next[0]
