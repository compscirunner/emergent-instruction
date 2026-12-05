"""Collective knowledge state (CR-001 §4.3, §5). Pure functions over validated assessments.

All counts are computed here, in application code, from validated per-answer assessments.
Nothing in this module trusts a model-supplied number. Bands describe the reasoning
demonstrated in one *answer* to one question; they are never attached to a person.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.domain.lesson import Concept, Policy

Band = Literal["exploring", "foundational", "applied", "advanced", "expert_like"]
BANDS: list[Band] = ["exploring", "foundational", "applied", "advanced", "expert_like"]
ConceptStatus = Literal["supported", "partial", "misconception", "not_demonstrated", "uncertain"]
STATUSES: list[ConceptStatus] = [
    "supported",
    "partial",
    "misconception",
    "not_demonstrated",
    "uncertain",
]
PublicStatus = Literal["demonstrated", "partial", "mixed", "worth_testing", "open"]

BAND_LABELS: dict[str, dict[str, str]] = {
    "playful": {
        "exploring": "Fresh explorer",
        "foundational": "Curious tinkerer",
        "applied": "Competent builder",
        "advanced": "Seasoned problem-solver",
        "expert_like": "Resident wizard",
    },
    "neutral": {
        "exploring": "Getting started",
        "foundational": "Foundational",
        "applied": "Applied",
        "advanced": "Advanced",
        "expert_like": "Expert-like",
    },
}


@dataclass
class AssessedAnswer:
    answer_id: str
    band: Band
    concepts: dict[str, ConceptStatus]
    public: bool  # author allows inclusion in public aggregates


@dataclass
class ConceptTally:
    concept_id: str
    description: str
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STATUSES, 0))
    answer_ids: dict[str, list[str]] = field(default_factory=dict)  # presenter only

    @property
    def public_status(self) -> PublicStatus:
        c = self.counts
        if c["supported"] and c["misconception"]:
            return "mixed"  # never hide a misconception because someone else understands
        if c["supported"]:
            return "demonstrated"
        if c["misconception"]:
            return "worth_testing"
        if c["partial"]:
            return "partial"
        return "open"


def tally(concepts: list[Concept], answers: list[AssessedAnswer]) -> list[ConceptTally]:
    out = []
    for concept in concepts:
        t = ConceptTally(concept.id, concept.description)
        for a in answers:
            status = a.concepts.get(concept.id, "uncertain")
            t.counts[status] += 1
            t.answer_ids.setdefault(status, []).append(a.answer_id)
        out.append(t)
    return out


def coverage(tallies: list[ConceptTally], n_answers: int) -> tuple[int, int] | None:
    """(concepts supported by >= 1 assessed answer, total concepts). None = unavailable."""
    if not tallies or n_answers == 0:
        return None
    return sum(1 for t in tallies if t.counts["supported"]), len(tallies)


def band_counts(answers: list[AssessedAnswer]) -> dict[str, int]:
    counts: dict[str, int] = dict.fromkeys(BANDS, 0)
    for a in answers:
        counts[a.band] += 1
    return counts


def median_band(answers: list[AssessedAnswer]) -> Band | None:
    if not answers:
        return None
    ordered = sorted(BANDS.index(a.band) for a in answers)
    return BANDS[ordered[(len(ordered) - 1) // 2]]


def merge_bands(counts: dict[str, int], k: int) -> list[tuple[list[str], int]]:
    """Merge adjacent bands so every displayed bucket holds at least k answers.

    Buckets partition all bands, so no small cell can be recovered from the total or
    from complementary buckets. Returns [] when the total itself is below k.
    """
    total = sum(counts.values())
    if total < k:
        return []
    groups: list[tuple[list[str], int]] = []
    cur: list[str] = []
    n = 0
    for band in BANDS:
        cur.append(band)
        n += counts.get(band, 0)
        if n >= k:
            groups.append((cur, n))
            cur, n = [], 0
    if cur:  # trailing remainder (< k) folds into the previous bucket
        if groups:
            last_bands, last_n = groups.pop()
            groups.append((last_bands + cur, last_n + n))
        else:  # pragma: no cover - impossible when total >= k
            groups.append((cur, n))
    # Drop empty edge buckets only if they are empty bands at the extremes; the
    # remaining buckets still partition every *answer*, so nothing is revealed.
    return [(b, c) for b, c in groups if c > 0]


def bucket_label(bands: list[str], style: str) -> str:
    labels = BAND_LABELS.get(style, BAND_LABELS["playful"])
    if len(bands) == 1:
        return labels[bands[0]]
    return f"{labels[bands[0]]} – {labels[bands[-1]]}"


def reveal_content(
    *,
    title: str,
    question: str,
    concepts: list[Concept],
    answers: list[AssessedAnswer],
    policy: Policy,
) -> dict:
    """Public knowledge_reveal slide built only from public-aggregate-eligible answers."""
    public = [a for a in answers if a.public]
    n = len(public)
    if n < policy.min_public_group_size:
        return {
            "type": "knowledge_reveal",
            "title": f"What we know: {title}"[:100],
            "question": question,
            "total": n,
            "bands": [],
            "concepts": [],
            "prompt": "A small group today, so no breakdown. Let's hear a few ideas aloud.",
            "note": "Breakdown hidden for small groups to protect privacy",
        }
    tallies = tally(concepts, public)
    cov = coverage(tallies, n)
    buckets = merge_bands(band_counts(public), policy.min_public_band_count)
    return {
        "type": "knowledge_reveal",
        "title": f"What we know: {title}"[:100],
        "question": question,
        "total": n,
        "bands": [{"label": bucket_label(b, policy.band_labels), "count": c} for b, c in buckets],
        "concepts": [{"label": t.description, "status": t.public_status} for t in tallies],
        "coverage": {"demonstrated": cov[0], "total": cov[1]} if cov else None,
        "prompt": "Which of these ideas could someone here explain?",
        "note": "Anonymous and provisional: describes answers, not people. Not grades.",
    }
