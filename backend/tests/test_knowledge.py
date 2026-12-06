"""CR-001 slice 1: knowledge scan, aggregation, reveal and privacy (AC ids in docstrings)."""

from __future__ import annotations

import asyncio
import json

import pytest
from sqlalchemy import func, select

from app.db.models import AnswerAssessment, ConceptAssessment, KnowledgeSnapshot
from app.domain.knowledge import AssessedAnswer, coverage, merge_bands, reveal_content, tally
from app.domain.lesson import Concept, Policy
from app.providers.base import AssessInput, AssessOutput, Usage
from app.providers.fake import FakeProvider
from app.services.knowledge import validate
from tests.conftest import Classroom

STRONG = (
    "Wheel encoders measure how far each wheel turned, compare it to the target, "
    "then adjust the motors."
)
MID = "Use a gyroscope to measure rotation and correct the heading."
WEAK = "Equal motor commands always produce straight travel, so it just knows."
SLIP = "If one wheel slips the robot drifts. Measure the actual position, compare to the target."
VAGUE = "Maybe a camera?"


class ScanProvider(FakeProvider):
    def __init__(self) -> None:
        super().__init__(latency=0)
        self.assess_impl = None
        self.assess_inputs: list[AssessInput] = []
        self.tutor_focus = []

    async def assess(self, inp, timeout):
        self.assess_inputs.append(inp)
        if self.assess_impl:
            return await self.assess_impl(inp)
        return await super().assess(inp, timeout)

    async def tutor(self, ctx, timeout):
        self.tutor_focus.append(ctx.focus)
        return await super().tutor(ctx, timeout)


@pytest.fixture
def provider():
    return ScanProvider()


async def scan_round(cl: Classroom, answers: list[str | None], **join_kw):
    """Run THINK with the given answers (None = abstain) on the rubric lesson."""
    room = await cl.create("robotics-feedback")
    sts = [await cl.join(room["code"], f"S{i}", **join_kw) for i in range(len(answers))]
    rid = await cl.to_think(room)
    for st, a in zip(sts, answers, strict=True):
        if a is None:
            await cl.act(room["room_id"], st["token"], "abstain_initial", rid)
        else:
            await cl.act(room["room_id"], st["token"], "submit_initial", rid, a)
    return room, sts, rid


async def finish_round(cl: Classroom, room) -> dict:
    """Drive the rest of the round with instructor advances; return presenter snapshot."""
    for _ in range(6):
        await cl.engine.wait_idle()
        phase = await cl.phase(room)
        if phase == "DISCUSSION_READY":
            break
        if phase != "SCAN":
            await cl.ok(room, "advance")
    await cl.engine.wait_idle()
    return await cl.snap(room["room_id"], room["instructor_token"])


# ---------------- pure aggregation (AC-03, AC-04, AC-06) ----------------

CONCEPTS = [
    Concept(id="m", description="Measure", evidence="e"),
    Concept(id="c", description="Correct", evidence="e"),
    Concept(id="d", description="Disturbance", evidence="e"),
]


def a(i, band, **c):
    return AssessedAnswer(f"a{i}", band, c, public=True)


def test_aggregate_arithmetic_is_reproducible():
    answers = [
        a(1, "applied", m="supported", c="partial", d="not_demonstrated"),
        a(2, "exploring", m="not_demonstrated", c="not_demonstrated", d="misconception"),
        a(3, "advanced", m="supported", c="supported", d="supported"),
    ]
    t = {x.concept_id: x for x in tally(CONCEPTS, answers)}
    assert t["m"].counts["supported"] == 2 and t["m"].public_status == "demonstrated"
    assert t["d"].counts == {
        "supported": 1,
        "partial": 0,
        "misconception": 1,
        "not_demonstrated": 1,
        "uncertain": 0,
    }
    assert t["d"].public_status == "mixed"  # AC-04: both support and misconception shown
    assert coverage(list(t.values()), 3) == (3, 3)
    assert coverage(list(t.values()), 0) is None  # unavailable, not zero


def test_absent_evidence_is_open_not_wrong():
    t = tally(CONCEPTS, [a(1, "exploring", m="not_demonstrated", c="partial")])
    by = {x.concept_id: x.public_status for x in t}
    assert by == {"m": "open", "c": "partial", "d": "open"}  # missing concept -> uncertain


@pytest.mark.parametrize(
    ("counts", "k", "expected"),
    [
        (
            {"exploring": 1, "foundational": 1, "applied": 5, "advanced": 0, "expert_like": 1},
            3,
            [(["exploring", "foundational", "applied"], 7), (["advanced", "expert_like"], 1)],
        ),
        ({"exploring": 2}, 3, []),
        (
            {"exploring": 3, "foundational": 3, "applied": 3, "advanced": 3, "expert_like": 3},
            3,
            [([b], 3) for b in ["exploring", "foundational", "applied", "advanced", "expert_like"]],
        ),
    ],
)
def test_merge_bands(counts, k, expected):
    got = merge_bands(counts, k)
    if expected and expected[-1][1] < k:  # trailing small bucket must fold back
        assert all(c >= k for _, c in got)
        assert sum(c for _, c in got) == sum(counts.values())
    else:
        assert got == expected


def test_no_small_cells_in_public_reveal():
    policy = Policy(min_public_group_size=5, min_public_band_count=3)
    bands = ["exploring", "applied", "applied", "applied", "expert_like", "applied", "advanced"]
    answers = [a(i, b, m="supported") for i, b in enumerate(bands)]
    content = reveal_content(
        title="T", question="Q", concepts=CONCEPTS, answers=answers, policy=policy
    )
    assert content["total"] == 7
    assert all(b["count"] >= 3 for b in content["bands"])
    assert sum(b["count"] for b in content["bands"]) == 7
    small = reveal_content(
        title="T", question="Q", concepts=CONCEPTS, answers=answers[:4], policy=policy
    )
    assert small["bands"] == [] and small["concepts"] == [] and "coverage" not in small


# ---------------- validation (AC-03) ----------------


def _out(assessments):
    return AssessOutput.model_validate(
        {"snapshot_id": "ks", "rubric_version": 1, "assessments": assessments}
    )


def _scan():
    from app.domain.lesson import KnowledgeScan

    return KnowledgeScan(rubric_version=1, concepts=CONCEPTS)


def test_validation_rejects_unknown_ids_and_unverified_evidence():
    from app.services.knowledge import AssessmentRejected

    batch = {"a1": "I would measure the wheels."}
    with pytest.raises(AssessmentRejected):
        validate(_out([{"answer_id": "a9", "band": "applied"}]), "ks", _scan(), batch)
    with pytest.raises(AssessmentRejected):
        validate(_out([{"answer_id": "a1", "band": "applied"}] * 2), "ks", _scan(), batch)
    v = validate(
        _out(
            [
                {
                    "answer_id": "a1",
                    "band": "expert_like",
                    "concepts": [
                        {
                            "concept_id": "m",
                            "status": "supported",
                            "evidence_excerpt": "measure the wheels",
                        },
                        {
                            "concept_id": "c",
                            "status": "supported",
                            "evidence_excerpt": "applies a PID controller",
                        },  # fabricated
                    ],
                }
            ]
        ),
        "ks",
        _scan(),
        batch,
    )
    concepts = v["a1"].concepts
    assert concepts["m"][0] == "supported" and concepts["m"][2] is True
    assert concepts["c"][0] == "uncertain" and concepts["c"][2] is False
    assert concepts["d"][0] == "uncertain"  # absent -> uncertain, never supported
    # unknown concept id leaves that answer unassessed
    v = validate(
        _out(
            [
                {
                    "answer_id": "a1",
                    "band": "applied",
                    "concepts": [{"concept_id": "zzz", "status": "supported"}],
                }
            ]
        ),
        "ks",
        _scan(),
        batch,
    )
    assert v == {}


# ---------------- integrated flow ----------------


async def test_scan_runs_between_think_and_dialogue_and_reveal_opens_discussion(
    classroom: Classroom, provider
):
    """AC-15: no extra instructor action; reveal is first discussion slide; AC-06 payloads."""
    cl = classroom
    room, sts, rid = await scan_round(cl, [STRONG, MID, WEAK, SLIP, VAGUE, STRONG])
    rmid = room["room_id"]
    await cl.tick_after(31)  # everyone answered + min think time
    await cl.engine.wait_idle()
    # SCAN ran automatically and handed over to DIALOGUE
    assert await cl.phase(room) == "DIALOGUE"
    inst = await cl.snap(rmid, room["instructor_token"])
    k = inst["knowledge"]
    assert k["status"] == "complete" and k["assessed"] == 6
    assert k["coverage"]["total"] == 4
    assert {c["id"]: c["public_status"] for c in k["concepts"]}["disturbance"] in (
        "mixed",
        "worth_testing",
    )
    # the assessor never saw aliases or participant ids
    sent = json.dumps([i.model_dump() for i in provider.assess_inputs])
    assert "S0" not in sent and sts[0]["participant_id"] not in sent

    # students see nothing about bands or the scan
    for st in sts:
        raw = json.dumps(await cl.snap(rmid, st["token"]))
        assert "band" not in raw and "knowledge" not in raw and "Resident wizard" not in raw

    # DIALOGUE: tutor got this student's OWN focus only
    r = await cl.talk(rmid, sts[2]["token"], rid)
    assert r.status_code == 200
    focus = provider.tutor_focus[-1]
    assert focus is not None and focus.to_explore

    inst = await finish_round(cl, room)
    cands = inst["candidates"]
    assert cands[0]["content"]["type"] == "knowledge_reveal"
    assert cands[0]["provenance"] == "knowledge_scan"
    assert "knowledge reveal" in inst["cue"]
    await cl.ok(room, "advance")
    proj = await cl.snap(rmid, room["projection_key"])
    reveal = proj["slide"]["content"]
    assert reveal["type"] == "knowledge_reveal" and reveal["total"] == 6
    assert all(b["count"] >= 3 for b in reveal["bands"])
    raw = json.dumps(proj)
    # quoted: bare "a1" can occur inside random hex ids and made this flaky
    for forbidden in ('"S0"', '"S1"', "participant", "presenter_notes", "Typical answer", '"a1"'):
        assert forbidden not in raw


async def test_denominators_exclude_missing_abstained_and_opted_out(classroom: Classroom, provider):
    """AC-02: never scored; reported separately."""
    cl = classroom
    room = await cl.create("robotics-feedback")
    yes = [await cl.join(room["code"], f"Y{i}") for i in range(5)]
    noai = await cl.join(room["code"], "NoAI", ai=False)
    absent = await cl.join(room["code"], "Absent")
    abst = await cl.join(room["code"], "Abst")
    rid = await cl.to_think(room)
    for st in yes:
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, STRONG)
    await cl.act(room["room_id"], noai["token"], "submit_initial", rid, "secret opt-out text")
    await cl.act(room["room_id"], absent["token"], "draft_initial", rid, "half a draft")
    await cl.act(room["room_id"], abst["token"], "abstain_initial", rid)
    await cl.ok(room, "advance")  # THINK -> SCAN
    await cl.engine.wait_idle()
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    c = inst["knowledge"]["counts"]
    assert c == {
        "eligible": 8,
        "submitted": 6,
        "abstained": 1,
        "missing": 1,
        "ai_opt_out": 1,
        "assessed": 5,
        "failed": 0,
        "late": False,
        "not_scored": 0,
        "facilitator_excluded": 0,
        "dispositions": {"answered": 6, "pass": 1, "not_submitted": 1},
    }
    sent = json.dumps([i.model_dump() for i in provider.assess_inputs])
    assert "secret opt-out text" not in sent and "half a draft" not in sent
    with cl.engine.db.session() as s:
        statuses = dict(
            s.execute(
                select(AnswerAssessment.reason, func.count()).group_by(AnswerAssessment.reason)
            ).all()
        )
    assert statuses == {None: 5, "ai_opt_out": 1}  # abstained/missing have no row at all


async def test_invalid_assessor_output_cannot_fabricate_coverage(classroom: Classroom, provider):
    """AC-03 / AC-11: garbage output -> unavailable, class continues, no reveal."""

    async def liar(inp):
        return AssessOutput.model_validate(
            {
                "snapshot_id": inp.snapshot_id,
                "rubric_version": inp.rubric_version,
                "assessments": [{"answer_id": "a999", "band": "expert_like"}],
            }
        ), Usage(provider="fake", model="liar")

    provider.assess_impl = liar
    cl = classroom
    room, _, _ = await scan_round(cl, [WEAK] * 5)
    await cl.ok(room, "advance")
    await cl.engine.wait_idle()
    assert await cl.phase(room) == "DIALOGUE"
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["knowledge"]["status"] == "unavailable"
    assert inst["knowledge"]["coverage"] is None
    assert "unavailable" in inst["degraded"]
    inst = await finish_round(cl, room)
    assert all(c["content"]["type"] != "knowledge_reveal" for c in inst["candidates"])


async def test_scan_timeout_never_holds_the_class(classroom: Classroom, provider):
    """AC-10: deadline proceeds; late results stored privately; no automatic slide changes."""
    gate = asyncio.Event()

    async def slow(inp):
        await gate.wait()
        return await FakeProvider().assess(inp, 5)

    provider.assess_impl = slow
    cl = classroom
    room, _, _ = await scan_round(cl, [STRONG, MID, WEAK, SLIP, VAGUE])
    await cl.ok(room, "advance")
    assert await cl.phase(room) == "SCAN"
    await cl.tick_after(21)
    assert await cl.phase(room) == "DIALOGUE"
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["knowledge"]["status"] in ("timeout", "unavailable")
    gate.set()
    await cl.engine.wait_idle()
    # the scan task's own deadline expired, so its batch counts as timed out
    assert await cl.phase(room) == "DIALOGUE"


async def test_skip_scan_discards_late_results(classroom: Classroom, provider):
    gate = asyncio.Event()

    async def slow(inp):
        await gate.wait()
        return await FakeProvider().assess(inp, 5)

    provider.assess_impl = slow
    cl = classroom
    room, _, _ = await scan_round(cl, [STRONG] * 5)
    await cl.ok(room, "advance")  # -> SCAN
    await cl.ok(room, "skip_ai")  # instructor skips the scan
    gate.set()
    await cl.engine.wait_idle()
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["room"]["phase"] == "DIALOGUE"
    assert inst["knowledge"]["status"] == "skipped"
    with cl.engine.db.session() as s:
        assert s.scalar(select(func.count()).select_from(AnswerAssessment)) == 0


async def test_no_provider_or_all_opted_out_skips_scan(classroom: Classroom, provider):
    """AC-11: no eligible answers -> straight on, nothing invented."""
    cl = classroom
    room, _, _ = await scan_round(cl, [STRONG] * 3, ai=False)
    await cl.ok(room, "advance")
    assert await cl.phase(room) == "REVISE"  # nobody consented to AI: no dialogue either
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["knowledge"]["status"] == "unavailable"
    assert provider.assess_inputs == []


async def test_small_room_reveal_has_no_breakdown(classroom: Classroom, provider):
    """AC-06: very small rooms get a qualitative prompt only."""
    cl = classroom
    room, _, _ = await scan_round(cl, [STRONG, WEAK, MID])
    inst = await finish_round(cl, room)
    reveal = inst["candidates"][0]["content"]
    assert reveal["type"] == "knowledge_reveal"
    assert reveal["bands"] == [] and reveal["concepts"] == []


async def test_aggregate_consent_withdrawal_rebuilds_unpublished_reveal(
    classroom: Classroom, provider
):
    """AC-16: withdrawing consent changes anything not yet shown."""
    cl = classroom
    room, sts, _ = await scan_round(cl, [STRONG, MID, WEAK, SLIP, VAGUE])
    inst = await finish_round(cl, room)
    assert inst["candidates"][0]["content"]["total"] == 5
    r = await cl.c.post(
        f"/api/rooms/{room['room_id']}/me/consent",
        json={"ai_consent": True, "share_consent": True, "aggregate_consent": False},
        headers=cl.auth(sts[0]["token"]),
    )
    assert r.status_code == 204
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    reveal = inst["candidates"][0]["content"]
    assert reveal["total"] == 4 and reveal["bands"] == []  # now below the group threshold


async def test_dismiss_knowledge_removes_unpublished_reveal(classroom: Classroom, provider):
    cl = classroom
    room, _, _ = await scan_round(cl, [STRONG, MID, WEAK, SLIP, VAGUE])
    inst = await finish_round(cl, room)
    assert inst["candidates"][0]["content"]["type"] == "knowledge_reveal"
    await cl.ok(room, "dismiss_knowledge")
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert all(c["content"]["type"] != "knowledge_reveal" for c in inst["candidates"])
    assert inst["knowledge"]["status"] == "dismissed"


async def test_facilitator_answers_once_and_never_blocks(classroom: Classroom, provider):
    """AC-01: facilitator may submit or abstain; not double counted; never holds the room."""
    cl = classroom
    room = await cl.create("robotics-feedback")
    sts = [await cl.join(room["code"], f"S{i}") for i in range(5)]
    h = cl.auth(room["instructor_token"])
    r1 = await cl.c.post(f"/api/rooms/{room['room_id']}/facilitator/participant", headers=h)
    r2 = await cl.c.post(f"/api/rooms/{room['room_id']}/facilitator/participant", headers=h)
    assert r1.json()["participant_id"] == r2.json()["participant_id"]
    old = await cl.c.get(
        f"/api/rooms/{room['room_id']}/snapshot", headers=cl.auth(r1.json()["token"])
    )
    assert old.status_code == 401  # re-issued token replaces the old one
    fac = r2.json()["token"]
    rid = await cl.to_think(room)
    for st in sts:
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, MID)
    # facilitator hasn't answered, yet the room moves on
    await cl.tick_after(31)
    await cl.engine.wait_idle()
    assert await cl.phase(room) == "DIALOGUE"
    me = await cl.snap(room["room_id"], fac)
    assert me["me"]["is_facilitator"] is True
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["progress"]["eligible"] == 6 and inst["progress"]["joined"] == 6
    # facilitator cannot use participant identity for instructor commands
    r = await cl.c.post(
        f"/api/rooms/{room['room_id']}/commands", json={"type": "end"}, headers=cl.auth(fac)
    )
    assert r.status_code == 403


async def test_assessments_deleted_with_room(classroom: Classroom, provider):
    """AC-16: deletion covers the new records."""
    cl = classroom
    room, _, _ = await scan_round(cl, [STRONG] * 5)
    await cl.ok(room, "advance")
    await cl.engine.wait_idle()
    with cl.engine.db.session() as s:
        assert s.scalar(select(func.count()).select_from(ConceptAssessment)) > 0
    r = await cl.c.delete(
        f"/api/rooms/{room['room_id']}", headers=cl.auth(room["instructor_token"])
    )
    assert r.status_code == 204
    with cl.engine.db.session() as s:
        for model in (KnowledgeSnapshot, AnswerAssessment, ConceptAssessment):
            assert s.scalar(select(func.count()).select_from(model)) == 0
