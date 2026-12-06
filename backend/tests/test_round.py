"""End-to-end inquiry rounds through the HTTP API with the fake provider."""

from __future__ import annotations

import asyncio
import json

import pytest

from tests.conftest import Classroom

ANSWERS = [
    "Equal motor commands always make it go straight, so it can't know.",
    "Use wheel encoders to measure each wheel and compare to the target, then correct.",
    "A camera could watch a line on the floor. Would that work outdoors?",
]


async def setup_round(cl: Classroom, n: int = 3, **join_kw):
    room = await cl.create()
    students = [await cl.join(room["code"], f"S{i}", **join_kw) for i in range(n)]
    round_id = await cl.to_think(room)
    return room, students, round_id


async def test_full_round_student_answers_shape_discussion(classroom: Classroom):
    cl = classroom
    room, students, rid = await setup_round(cl)
    rmid = room["room_id"]

    # THINK: projection shows the phase prompt, not answers
    proj = await cl.snap(rmid, room["projection_key"])
    assert proj["room"]["phase"] == "THINK" and proj["slide"] is None

    for st, ans in zip(students, ANSWERS, strict=True):
        assert (await cl.act(rmid, st["token"], "submit_initial", rid, ans)).status_code == 204
    # all submitted but minimum think time not yet elapsed
    await cl.tick_after(5)
    assert await cl.phase(room) == "THINK"
    await cl.tick_after(30)
    assert await cl.phase(room) == "DIALOGUE"

    # DIALOGUE: private tutor turns
    r = await cl.talk(rmid, students[0]["token"], rid)  # opening question
    assert r.status_code == 200
    assert "always" in r.json()["text"]  # challenges the absolute claim
    r = await cl.talk(rmid, students[0]["token"], rid, "Maybe one wheel slips on the floor")
    assert r.status_code == 200 and r.json()["role"] == "tutor"
    for st in students:
        assert (await cl.act(rmid, st["token"], "done", rid)).status_code == 204
    await cl.tick_after(60)
    assert await cl.phase(room) == "REVISE"

    # REVISE: separate field; initial preserved
    await cl.act(
        rmid,
        students[0]["token"],
        "submit_revised",
        rid,
        "Equal commands are not enough because wheels slip; measure and correct.",
    )
    await cl.act(rmid, students[1]["token"], "unchanged_revised", rid)
    await cl.act(rmid, students[2]["token"], "abstain_revised", rid)
    await cl.engine.wait_idle()
    me = await cl.snap(rmid, students[0]["token"])
    assert me["round"]["initial"]["text"] == ANSWERS[0]
    assert me["round"]["revised"]["text"].startswith("Equal commands are not")

    # CURATE -> DISCUSSION_READY via the fake curator
    assert await cl.phase(room) == "DISCUSSION_READY"
    inst = await cl.snap(rmid, room["instructor_token"])
    cands = inst["candidates"]
    assert 1 <= len(cands) <= 3
    assert all(c["provenance"] == "curator:fake" for c in cands)
    contrast = next(c for c in cands if c["content"]["type"] == "contrast")
    quoted = {e["text"] for e in contrast["content"]["excerpts"]}
    finals = {
        ANSWERS[1],
        ANSWERS[2],
        "Equal commands are not enough because wheels slip; measure and correct.",
    }
    assert quoted <= finals  # excerpts are real student text, resolved server-side
    assert all(e["label"].startswith("Response ") for e in contrast["content"]["excerpts"])
    assert inst["next_nodes"] and any(n["recommended"] for n in inst["next_nodes"])
    assert "Would that work outdoors?" in inst["open_questions"][0]

    # projection has NOT changed: no automatic slide replacement; it shows the question
    proj = await cl.snap(rmid, room["projection_key"])
    assert proj["slide"]["content"]["type"] == "question"
    # the presenter previews exactly what "Start discussion" will show
    assert inst["next_slide"]["content"] == cands[0]["content"]

    await cl.ok(room, "advance")
    proj = await cl.snap(rmid, room["projection_key"])
    assert proj["room"]["phase"] == "DISCUSSION"
    assert proj["slide"]["content"] == cands[0]["content"]

    # private notes never reach the projection or students
    for token in (room["projection_key"], students[0]["token"]):
        raw = json.dumps(await cl.snap(rmid, token))
        for c in cands:
            if c["presenter_notes"]:
                assert c["presenter_notes"] not in raw
        assert "presenter_notes" not in raw and "provenance" not in raw

    # move on to the recommended node; objective coverage tracked
    rec = next(n for n in inst["next_nodes"] if n["recommended"])
    await cl.ok(room, "goto_node", args={"node_id": rec["id"]})
    inst = await cl.snap(rmid, room["instructor_token"])
    assert inst["room"]["phase"] == "PRESENTING" and inst["room"]["node"]["id"] == rec["id"]
    assert inst["objectives"][0]["covered"] == (rec["id"] == "feedback")


async def test_no_tutor_access_before_independent_answer(classroom: Classroom):
    cl = classroom
    room, students, rid = await setup_round(cl, n=1)
    r = await cl.talk(room["room_id"], students[0]["token"], rid, "just tell me the answer")
    assert r.status_code == 409 and r.json()["error"]["code"] == "wrong_phase"
    await cl.act(room["room_id"], students[0]["token"], "submit_initial", rid, "My guess")
    r = await cl.talk(room["room_id"], students[0]["token"], rid, "now?")
    assert r.status_code == 409  # still THINK until the phase ends


async def test_initial_answer_is_immutable_and_drafts_survive_timeout(classroom: Classroom):
    cl = classroom
    room, (a, b), rid = await setup_round(cl, n=2)
    rmid = room["room_id"]
    assert (await cl.act(rmid, a["token"], "submit_initial", rid, "first")).status_code == 204
    r = await cl.act(rmid, a["token"], "submit_initial", rid, "second")
    assert r.status_code == 409
    assert (await cl.act(rmid, a["token"], "draft_initial", rid, "sneaky")).status_code == 204
    await cl.act(rmid, b["token"], "draft_initial", rid, "half a thought")
    await cl.tick_after(121)
    assert await cl.phase(room) == "DIALOGUE"
    sa, sb = await cl.snap(rmid, a["token"]), await cl.snap(rmid, b["token"])
    assert sa["round"]["initial"] == {
        "text": "first",
        "status": "submitted",
        "disposition": "answered",
        "exposure": None,
    }
    # CR-004: an unsubmitted draft is recorded as not_submitted, never as an answer.
    assert sb["round"]["initial"] == {
        "text": "half a thought",
        "status": "draft",
        "disposition": "not_submitted",
        "exposure": None,
    }


async def test_pause_freezes_deadline_and_extend(classroom: Classroom):
    cl = classroom
    room, _, _ = await setup_round(cl, n=1)
    await cl.tick_after(100)
    await cl.ok(room, "pause")
    s = await cl.snap(room["room_id"], room["instructor_token"])
    assert s["room"]["paused"] and s["room"]["remaining_seconds"] == pytest.approx(20)
    await cl.tick_after(1000)
    assert await cl.phase(room) == "THINK"
    await cl.ok(room, "extend", args={"seconds": 60})
    await cl.ok(room, "resume")
    s = await cl.snap(room["room_id"], room["instructor_token"])
    assert s["room"]["remaining_seconds"] == pytest.approx(80)
    await cl.tick_after(79)
    assert await cl.phase(room) == "THINK"
    await cl.tick_after(2)
    assert await cl.phase(room) == "DIALOGUE"


async def test_commands_are_idempotent_and_revision_fenced(classroom: Classroom):
    cl = classroom
    room = await cl.create()
    s = await cl.snap(room["room_id"], room["instructor_token"])
    rev = s["room"]["revision"]
    r1 = await cl.cmd(room, "start", expected_revision=rev, idempotency_key="k-start-1")
    r2 = await cl.cmd(room, "start", expected_revision=rev, idempotency_key="k-start-1")
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()
    r3 = await cl.cmd(room, "launch", expected_revision=rev)
    assert r3.status_code == 409 and r3.json()["error"]["code"] == "stale_revision"
    r4 = await cl.cmd(room, "advance")
    assert r4.status_code == 409 and r4.json()["error"]["code"] == "wrong_phase"


async def test_no_cross_room_access(classroom: Classroom):
    cl = classroom
    a, b = await cl.create(), await cl.create()
    sa = await cl.join(a["code"], "Ann")
    for token in (sa["token"], a["instructor_token"], a["projection_key"]):
        r = await cl.c.get(f"/api/rooms/{b['room_id']}/snapshot", headers=cl.auth(token))
        assert r.status_code == 401
    r = await cl.c.post(
        f"/api/rooms/{b['room_id']}/commands",
        json={"type": "start"},
        headers=cl.auth(a["instructor_token"]),
    )
    assert r.status_code == 401
    # students and projection cannot issue instructor commands
    for token in (sa["token"], a["projection_key"]):
        r = await cl.c.post(
            f"/api/rooms/{a['room_id']}/commands", json={"type": "start"}, headers=cl.auth(token)
        )
        assert r.status_code == 403
    assert (await cl.c.get(f"/api/rooms/{a['room_id']}/snapshot")).status_code == 401


async def test_late_joiner_observes_until_next_round(classroom: Classroom):
    cl = classroom
    room, _, rid = await setup_round(cl, n=1)
    late = await cl.join(room["code"], "Late")
    r = await cl.act(room["room_id"], late["token"], "submit_initial", rid, "hi")
    assert r.status_code == 403
    s = await cl.snap(room["room_id"], late["token"])
    assert s["round"]["eligible"] is False


async def test_opt_outs(classroom: Classroom):
    cl = classroom
    room = await cl.create()
    shy = await cl.join(room["code"], "Shy", ai=True, share=False)
    noai = await cl.join(room["code"], "NoAI", ai=False, share=True)
    rid = await cl.to_think(room)
    rmid = room["room_id"]
    secret = "PRIVATE-ANSWER-do-not-project"
    await cl.act(rmid, shy["token"], "submit_initial", rid, secret)
    await cl.act(rmid, noai["token"], "submit_initial", rid, "encoders measure drift")
    await cl.tick_after(31)
    assert await cl.phase(room) == "DIALOGUE"
    r = await cl.talk(rmid, noai["token"], rid, "hello")
    assert r.status_code == 403 and r.json()["error"]["code"] == "ai_opt_out"
    s = await cl.snap(rmid, noai["token"])
    assert s["round"]["tutor_available"] is False and s["round"]["reflection_prompts"]
    await cl.ok(room, "advance")
    await cl.ok(room, "advance")  # REVISE -> CURATE
    await cl.engine.wait_idle()
    inst = await cl.snap(rmid, room["instructor_token"])
    assert inst["room"]["phase"] == "DISCUSSION_READY"
    # only NoAI shares, but NoAI declined AI processing: deterministic fallback quotes it
    raw = json.dumps(inst)
    assert secret not in raw
    assert all(c["provenance"] == "fallback" for c in inst["candidates"])
    assert "encoders measure drift" in raw


async def test_thirty_concurrent_students_complete_a_round(classroom: Classroom):
    cl = classroom
    room = await cl.create()
    students = await asyncio.gather(*(cl.join(room["code"], f"S{i}") for i in range(30)))
    rid = await cl.to_think(room)
    rmid = room["room_id"]

    async def student(i: int, st: dict) -> None:
        await cl.act(rmid, st["token"], "draft_initial", rid, "thinking")
        r = await cl.act(rmid, st["token"], "submit_initial", rid, f"Answer {i}: measure wheel {i}")
        assert r.status_code == 204

    await asyncio.gather(*(student(i, s) for i, s in enumerate(students)))
    await cl.tick_after(31)
    assert await cl.phase(room) == "DIALOGUE"
    results = await asyncio.gather(*(cl.talk(rmid, s["token"], rid) for s in students))
    assert all(r.status_code == 200 for r in results)
    await asyncio.gather(*(cl.act(rmid, s["token"], "done", rid) for s in students))
    await cl.tick_after(61)
    await asyncio.gather(*(cl.act(rmid, s["token"], "unchanged_revised", rid) for s in students))
    await cl.engine.wait_idle()
    inst = await cl.snap(rmid, room["instructor_token"])
    assert inst["room"]["phase"] == "DISCUSSION_READY"
    assert inst["progress"]["revised"] == 30 and inst["progress"]["submitted"] == 30


async def test_end_cancels_and_blocks(classroom: Classroom):
    cl = classroom
    room, (st,), rid = await setup_round(cl, n=1)
    await cl.ok(room, "end")
    assert await cl.phase(room) == "ENDED"
    assert (await cl.cmd(room, "start")).status_code == 409
    r = await cl.act(room["room_id"], st["token"], "submit_initial", rid, "late")
    assert r.status_code == 409
    r = await cl.c.post("/api/join", json={"code": room["code"], "alias": "x"})
    assert r.status_code == 404


async def test_export_and_delete(classroom: Classroom):
    cl = classroom
    room, (st,), rid = await setup_round(cl, n=1)
    await cl.act(room["room_id"], st["token"], "submit_initial", rid, "exported answer")
    r = await cl.c.get(f"/api/rooms/{room['room_id']}/export", headers=cl.auth(st["token"]))
    assert r.status_code == 403
    r = await cl.c.get(
        f"/api/rooms/{room['room_id']}/export", headers=cl.auth(room["instructor_token"])
    )
    assert r.json()["rounds"][0]["responses"][0]["initial"] == "exported answer"
    r = await cl.c.delete(
        f"/api/rooms/{room['room_id']}", headers=cl.auth(room["instructor_token"])
    )
    assert r.status_code == 204
    r = await cl.c.get(
        f"/api/rooms/{room['room_id']}/snapshot", headers=cl.auth(room["instructor_token"])
    )
    assert r.status_code == 401


async def test_large_room_where_many_share_a_misconception(classroom: Classroom):
    """Regression: the fake curator once exceeded its own id limit with 30 matching answers."""
    cl = classroom
    room = await cl.create()
    sts = await asyncio.gather(*(cl.join(room["code"], f"S{i}") for i in range(30)))
    rid = await cl.to_think(room)
    for i, st in enumerate(sts):
        text = (
            "Equal motor commands always produce straight travel."
            if i % 3
            else f"Measure wheel {i} with an encoder and correct."
        )
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, text)
    for _ in range(3):
        await cl.ok(room, "advance")
    await cl.engine.wait_idle()
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert {c["provenance"] for c in inst["candidates"]} == {"curator:fake"}
    assert any(c["content"]["type"] == "misconception" for c in inst["candidates"])
