"""Knowledge scan service (CR-001 §4–5, §10): snapshot, validate, persist, load.

The assessor is a model and is not trusted. Its output is accepted only if:
* snapshot id and rubric version match;
* every answer id belongs to the batch and appears once;
* every concept id is in the rubric and appears once per answer;
* every supported / partial / misconception claim cites an excerpt that really occurs in
  the answer (otherwise that concept is downgraded to "uncertain").
Absent concepts become "uncertain"; answers the assessor skipped become unassessed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnswerAssessment, ConceptAssessment, KnowledgeSnapshot, Participant
from app.domain.knowledge import BANDS, AssessedAnswer, ConceptStatus
from app.domain.lesson import KnowledgeScan
from app.providers.base import AnswerToAssess, AssessInput, AssessOutput, RubricConcept

PROMPT_VERSION = "assess-v1"
BATCH_SIZE = 12
EVIDENCE_STATUSES = {"supported", "partial", "misconception"}


class AssessmentRejected(ValueError):
    pass


@dataclass
class ValidatedAnswer:
    band: str
    concepts: dict[str, tuple[ConceptStatus, str | None, bool | None]]
    uncertainty: str | None


def _norm(text: str) -> str:
    text = text.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip()


def excerpt_in(excerpt: str, answer: str) -> bool:
    e = _norm(excerpt).strip(" .,;:!?\"'…")
    return len(e) >= 3 and e in _norm(answer)


def build_input(
    snapshot_id: str, question: str, scan: KnowledgeScan, batch: list[tuple[str, str]]
) -> AssessInput:
    return AssessInput(
        snapshot_id=snapshot_id,
        rubric_version=scan.rubric_version,
        question=question,
        concepts=[
            RubricConcept(
                id=c.id,
                description=c.description,
                evidence=c.evidence,
                misconception_examples=c.misconception_examples,
            )
            for c in scan.concepts
        ],
        reference_explanation=scan.reference_explanation,
        answers=[AnswerToAssess(id=aid, text=text) for aid, text in batch],
    )


def validate(
    out: AssessOutput, snapshot_id: str, scan: KnowledgeScan, batch: dict[str, str]
) -> dict[str, ValidatedAnswer]:
    if out.snapshot_id != snapshot_id:
        raise AssessmentRejected("snapshot id mismatch")
    if out.rubric_version != scan.rubric_version:
        raise AssessmentRejected("rubric version mismatch")
    ids = [a.answer_id for a in out.assessments]
    if len(ids) != len(set(ids)):
        raise AssessmentRejected("duplicate answer ids")
    unknown = [i for i in ids if i not in batch]
    if unknown:
        raise AssessmentRejected(f"unknown answer ids: {unknown[:5]}")
    concept_ids = [c.id for c in scan.concepts]
    result: dict[str, ValidatedAnswer] = {}
    for a in out.assessments:
        if a.band == "unassessed":
            continue
        seen: dict[str, tuple[ConceptStatus, str | None, bool | None]] = {}
        ok = True
        for c in a.concepts:
            if c.concept_id not in concept_ids or c.concept_id in seen:
                ok = False  # ambiguous: leave this answer unassessed
                break
            status: ConceptStatus = c.status
            excerpt = c.evidence_excerpt
            verified: bool | None = None
            if status in EVIDENCE_STATUSES:
                verified = bool(excerpt) and excerpt_in(excerpt or "", batch[a.answer_id])
                if not verified:
                    status = "uncertain"  # never count unevidenced support
            seen[c.concept_id] = (status, excerpt, verified)
        if not ok:
            continue
        for cid in concept_ids:
            seen.setdefault(cid, ("uncertain", None, None))
        result[a.answer_id] = ValidatedAnswer(a.band, seen, a.uncertainty)
    return result


def persist(
    s: Session,
    ks: KnowledgeSnapshot,
    validated: dict[str, ValidatedAnswer],
    failures: dict[str, str],
    provenance: str,
) -> None:
    """Write one AnswerAssessment per frozen answer (assessed or not)."""
    answers = json.loads(ks.answers_json)
    existing = {
        a.answer_id
        for a in s.scalars(select(AnswerAssessment).where(AnswerAssessment.snapshot_id == ks.id))
    }
    for a in answers:
        aid = a["answer_id"]
        if aid in existing:
            continue
        v = validated.get(aid)
        row = AnswerAssessment(
            snapshot_id=ks.id,
            answer_id=aid,
            participant_id=a["participant_id"],
            status="assessed" if v else "unassessed",
            reason=None if v else (a.get("exclude") or failures.get(aid) or "missing"),
            band=v.band if v else None,
            uncertainty=(v.uncertainty or None) if v else None,
            provenance=provenance if v else None,
        )
        s.add(row)
        if v:
            s.flush()
            for cid, (status, excerpt, verified) in v.concepts.items():
                s.add(
                    ConceptAssessment(
                        answer_assessment_id=row.id,
                        concept_id=cid,
                        status=status,
                        evidence_excerpt=(excerpt or None) and excerpt[:300],
                        evidence_verified=verified,
                    )
                )


def load_assessed(s: Session, ks: KnowledgeSnapshot) -> list[AssessedAnswer]:
    """Assessed answers with *current* consent (withdrawal applies to unpublished output)."""
    rows = list(
        s.scalars(
            select(AnswerAssessment).where(
                AnswerAssessment.snapshot_id == ks.id, AnswerAssessment.status == "assessed"
            )
        )
    )
    if not rows:
        return []
    people = {
        p.id: p
        for p in s.scalars(
            select(Participant).where(Participant.id.in_([r.participant_id for r in rows]))
        )
    }
    concepts: dict[int, dict[str, ConceptStatus]] = {}
    for c in s.scalars(
        select(ConceptAssessment).where(
            ConceptAssessment.answer_assessment_id.in_([r.id for r in rows])
        )
    ):
        concepts.setdefault(c.answer_assessment_id, {})[c.concept_id] = c.status  # type: ignore[assignment]
    out = []
    for r in rows:
        p = people.get(r.participant_id)
        if p is None or p.withdrawn or not p.ai_consent or r.band not in BANDS:
            continue  # consent withdrawn since the scan: drop from all aggregates
        out.append(
            AssessedAnswer(
                answer_id=r.answer_id,
                band=r.band,  # type: ignore[arg-type]
                concepts=concepts.get(r.id, {}),
                public=bool(p.aggregate_consent),
            )
        )
    return out


def own_focus(
    s: Session, ks: KnowledgeSnapshot, participant_id: str, scan: KnowledgeScan
) -> tuple[list[str], list[str]] | None:
    """(demonstrated, to_explore) concept descriptions for ONE student's own answer."""
    row = s.scalar(
        select(AnswerAssessment).where(
            AnswerAssessment.snapshot_id == ks.id,
            AnswerAssessment.participant_id == participant_id,
            AnswerAssessment.status == "assessed",
        )
    )
    if row is None:
        return None
    statuses = {
        c.concept_id: c.status
        for c in s.scalars(
            select(ConceptAssessment).where(ConceptAssessment.answer_assessment_id == row.id)
        )
    }
    demonstrated = [c.description for c in scan.concepts if statuses.get(c.id) == "supported"]
    to_explore = [c.description for c in scan.concepts if statuses.get(c.id) != "supported"]
    return demonstrated, to_explore
