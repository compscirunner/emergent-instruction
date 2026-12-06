"""CR-004 slice 1: dispositions, facilitator exposure and THINK-phase concealment.

AT ids refer to emergent-instruction-cr-004.md §14.
"""

from __future__ import annotations

import json

import pytest

from app.providers.base import CuratorInput
from app.providers.fake import FakeProvider
from tests.conftest import Classroom
from tests.test_knowledge import MID, STRONG, finish_round

CHALLENGE = (
    "The question assumes the robot has no sensors at all. If that is true it cannot know, "
    "so what are we really asking?"
)


class RecordingProvider(FakeProvider):
    def __init__(self) -> None:
        super().__init__(latency=0)
        self.curator_inputs: list[CuratorInput] = []
        self.tutor_dispositions: list[str | None] = []

    async def curate(self, inp, timeout):
        self.curator_inputs.append(inp)
        return await super().curate(inp, timeout)

    async def tutor(self, ctx, timeout):
        self.tutor_dispositions.append(ctx.disposition)
        return await super().tutor(ctx, timeout)


@pytest.fixture
def provider():
    return RecordingProvider()


async def submit(cl: Classroom, room_id: str, token: str, rid: str, disposition: str, text=""):
    return await cl.c.post(
        f"/api/rooms/{room_id}/me/act/submit_initial",
        json={"round_id": rid, "text": text, "disposition": disposition},
        headers=cl.auth(token),
    )


async def test_dispositions_keep_distinct_semantics(classroom: Classroom, provider):
    """AT4-09: pass, uncertain, premise challenge and no submission stay distinct."""
    cl = classroom
    room = await cl.create("robotics-feedback")
    rmid = room["room_id"]
    sts = [await cl.join(room["code"], f"P{i}") for i in range(7)]
    rid = await cl.to_think(room)
    tok = [st["token"] for st in sts]

    # An answer still needs text; an unknown disposition is rejected at the boundary.
    assert (await submit(cl, rmid, tok[0], rid, "answered")).status_code == 400
    assert (await submit(cl, rmid, tok[0], rid, "noob")).status_code == 422

    assert (await submit(cl, rmid, tok[0], rid, "answered", STRONG)).status_code == 204
    assert (await submit(cl, rmid, tok[1], rid, "uncertain", MID)).status_code == 204
    assert (await submit(cl, rmid, tok[2], rid, "uncertain")).status_code == 204  # no text
    assert (await submit(cl, rmid, tok[3], rid, "premise_challenged", CHALLENGE)).status_code == 204
    # A pass carries no text, even if some was sent.
    assert (await submit(cl, rmid, tok[4], rid, "pass", "ignored")).status_code == 204
    assert (await cl.act(rmid, tok[5], "abstain_initial", rid)).status_code == 204  # legacy pass
    await cl.act(rmid, tok[6], "draft_initial", rid, "never sent")

    mine = [(await cl.snap(rmid, t))["round"]["initial"] for t in tok[:5]]
    assert [m["disposition"] for m in mine] == [
        "answered",
        "uncertain",
        "uncertain",
        "premise_challenged",
        "pass",
    ]
    assert [m["status"] for m in mine] == [
        "submitted",
        "submitted",
        "abstained",
        "submitted",
        "abstained",
    ]
    assert mine[4]["text"] == ""

    inst = await cl.snap(rmid, room["instructor_token"])
    assert inst["progress"]["dispositions"] == {
        "answered": 1,
        "uncertain": 2,
        "premise_challenged": 1,
        "pass": 2,
    }

    await cl.ok(room, "advance")  # THINK -> SCAN
    await cl.engine.wait_idle()
    c = (await cl.snap(rmid, room["instructor_token"]))["knowledge"]["counts"]
    # Only answers (incl. hedged ones) are scored; the challenge is counted, never banded.
    assert c["submitted"] == 2 and c["not_scored"] == 1 and c["abstained"] == 3
    assert c["missing"] == 1
    assert c["dispositions"] == {
        "answered": 1,
        "uncertain": 2,
        "premise_challenged": 1,
        "pass": 2,
        "not_submitted": 1,
    }
    draft = (await cl.snap(rmid, tok[6]))["round"]["initial"]
    assert draft["disposition"] == "not_submitted" and draft["status"] == "draft"

    # The tutor is told how each person chose to respond.
    await cl.talk(rmid, tok[3], rid, "", "open-challenge")
    assert provider.tutor_dispositions[-1] == "premise_challenged"
    turns = (await cl.snap(rmid, tok[3]))["round"]["dialogue"]
    assert "questioned the question" in turns[-1]["text"]

    # Revision: change, keep, or stay undecided (no forced consensus).
    while await cl.phase(room) != "REVISE":
        await cl.ok(room, "advance")
    for t in tok:
        await cl.act(rmid, t, "undecided_revised", rid, "Still weighing both ideas.")
    inst = await cl.snap(rmid, room["instructor_token"])
    assert inst["progress"]["revised_dispositions"] == {"undecided": 7}

    snap = await finish_round(cl, room)
    sent = provider.curator_inputs[-1]
    by_disp = {r.disposition for r in sent.responses}
    assert "premise_challenged" in by_disp
    titles = [c["content"]["title"] for c in snap["candidates"]]
    assert "Someone questioned the question" in titles
    for cand in snap["candidates"]:
        if cand["content"]["type"] == "misconception":
            challenge_rid = next(
                r.id for r in sent.responses if r.disposition == "premise_challenged"
            )
            assert challenge_rid not in cand["content"].get("response_ids", [])

    exp = (
        await cl.c.get(f"/api/rooms/{rmid}/export", headers=cl.auth(room["instructor_token"]))
    ).json()
    rows = exp["rounds"][0]["responses"]
    assert {r["revised_disposition"] for r in rows} == {"undecided"}
    assert sorted(str(r["initial_disposition"]) for r in rows).count("pass") == 2


async def test_facilitator_answer_is_marked_and_kept_out_of_the_baseline(classroom: Classroom):
    """AT4-03: the facilitator can launch and answer; prepared exposure is distinguished."""
    cl = classroom
    room = await cl.create("robotics-feedback")
    rmid = room["room_id"]
    sts = [await cl.join(room["code"], f"P{i}") for i in range(3)]
    await cl.ok(room, "start")
    r = await cl.c.post(
        f"/api/rooms/{rmid}/facilitator/participant", headers=cl.auth(room["instructor_token"])
    )
    fac = r.json()
    await cl.ok(room, "launch")
    rid = (await cl.snap(rmid, room["instructor_token"]))["room"]["round_id"]
    await cl.act(rmid, fac["token"], "submit_initial", rid, STRONG)
    mine = (await cl.snap(rmid, fac["token"]))["round"]["initial"]
    assert mine["exposure"] == "facilitator_prepared"
    for st in sts:
        await cl.act(rmid, st["token"], "submit_initial", rid, MID)
    await cl.ok(room, "advance")
    await cl.engine.wait_idle()
    c = (await cl.snap(rmid, room["instructor_token"]))["knowledge"]["counts"]
    assert c["facilitator_excluded"] == 1 and c["submitted"] == 3


async def test_think_conceals_answers_from_every_other_view(classroom: Classroom):
    """AT4-04: during THINK no view (incl. the facilitator's) shows anyone else's answer."""
    cl = classroom
    room = await cl.create("robotics-feedback")
    rmid = room["room_id"]
    a = await cl.join(room["code"], "Alpha")
    b = await cl.join(room["code"], "Beta")
    await cl.ok(room, "start")
    fac = (
        await cl.c.post(
            f"/api/rooms/{rmid}/facilitator/participant",
            headers=cl.auth(room["instructor_token"]),
        )
    ).json()
    await cl.ok(room, "launch")
    rid = (await cl.snap(rmid, room["instructor_token"]))["room"]["round_id"]
    marker = "zebra-marker-7781 encoders compare"
    await cl.act(rmid, a["token"], "submit_initial", rid, marker)
    await cl.act(rmid, b["token"], "draft_initial", rid, "draft-marker-4410")
    # Reconnect = a fresh snapshot for every role; none may carry the others' text.
    views = {
        "presenter": await cl.snap(rmid, room["instructor_token"]),
        "projection": await cl.snap(rmid, room["projection_key"]),
        "peer": await cl.snap(rmid, b["token"]),
        "facilitator_participant": await cl.snap(rmid, fac["token"]),
    }
    for name, v in views.items():
        raw = json.dumps(v)
        assert "zebra-marker" not in raw, name
        if name != "peer":
            assert "draft-marker" not in raw, name
    assert views["presenter"]["room"]["phase"] == "THINK"
