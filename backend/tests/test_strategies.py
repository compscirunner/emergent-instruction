"""CR-002 slice 1: strategy registry, scaffold ladder, Show Call, quiet mode, retrieval."""

from __future__ import annotations

import json
import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.db.models import DialogueTurn, Event, OpenQuestion, Round
from app.domain.lesson import Policy, load_lesson_yaml
from app.domain.strategies import REGISTRY, StrategySettings, next_scaffold
from app.providers.fake import FakeProvider
from tests.conftest import REPO, Classroom

ANSWERS = [
    "Wheel encoders measure each wheel, compare with the target and adjust because they differ.",
    "Equal motor commands always produce straight travel.",
    "A gyroscope could observe the heading; if it changes, steer back.",
    "Maybe watch a line on the floor with a camera.",
    "Test it: drive straight and measure how far it drifts, then compare runs.",
]


class SpyProvider(FakeProvider):
    def __init__(self) -> None:
        super().__init__(latency=0)
        self.contexts = []
        self.curator_inputs = []

    async def tutor(self, ctx, timeout):
        self.contexts.append(ctx)
        return await super().tutor(ctx, timeout)

    async def curate(self, inp, timeout):
        self.curator_inputs.append(inp)
        return await super().curate(inp, timeout)


@pytest.fixture
def provider():
    return SpyProvider()


async def move(cl: Classroom, room_id, token, rid, mv=None, message=""):
    body = {"round_id": rid, "request_id": uuid.uuid4().hex, "message": message}
    if mv is not None:
        body["move"] = mv
    return await cl.c.post(f"/api/rooms/{room_id}/me/dialogue", json=body, headers=cl.auth(token))


async def round_with(cl: Classroom, lesson: str, answers: list[str], **join_kw):
    room = await cl.create(lesson)
    sts = [await cl.join(room["code"], f"S{i}", **join_kw) for i in range(len(answers))]
    rid = await cl.to_think(room)
    for st, a in zip(sts, answers, strict=True):
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, a)
    return room, sts, rid


def phases(cl: Classroom, room) -> list[str]:
    with cl.engine.db.session() as s:
        rows = s.scalars(
            select(Event.data_json)
            .where(Event.room_id == room["room_id"], Event.type == "phase_changed")
            .order_by(Event.id)
        )
        return [json.loads(r)["phase"] for r in rows]


async def to_ready(cl: Classroom, room) -> dict:
    for _ in range(6):
        await cl.engine.wait_idle()
        if await cl.phase(room) == "DISCUSSION_READY":
            break
        await cl.ok(room, "advance")
    await cl.engine.wait_idle()
    return await cl.snap(room["room_id"], room["instructor_token"])


# ---------------- registry (AC2-02) ----------------


def test_registry_rejects_unknown_and_required_overrides():
    with pytest.raises(ValidationError):
        Policy(strategies={"overrides": {"mind_control": {"enabled": True}}})
    with pytest.raises(ValidationError):
        Policy(strategies={"overrides": {"independent_draft": {"enabled": False}}})
    with pytest.raises(ValidationError):  # no prompts or code can ride along
        Policy(strategies={"overrides": {"minimal_scaffold": {"enabled": True, "prompt": "x"}}})
    assert all(d.id == k for k, d in REGISTRY.items())


def test_retrieval_node_requires_its_strategy():
    text = (REPO / "backend/tests/fixtures/strategy-lesson.yaml").read_text()
    load_lesson_yaml(text)
    bad = text.replace(
        "    overrides:\n", "    overrides:\n      independent_retrieval: {enabled: false}\n"
    )
    with pytest.raises(Exception, match="independent_retrieval"):
        load_lesson_yaml(bad)


def test_ladder_is_responsive_not_mechanical():
    st = StrategySettings()

    def step(**kw):
        base = dict(
            previous_level=1,
            previous_strategy=None,
            message="",
            move=None,
            readiness=None,
            all_demonstrated=False,
            settings=st,
        )
        base.update(kw)
        return next_scaffold(**base)

    assert step(message="I think the wheels slip on the carpet").level == 1  # no auto-climb
    assert step(message="no idea").level == 2
    assert step(move="explain_basics").level == 4
    assert (
        step(
            previous_level=4,
            message="ok so it measures the wheel turns and compares "
            "them with the target speed then adjusts",
        ).level
        == 3
    )  # retreat
    assert step(move="harder").strategy == "extension_question"
    assert (
        step(previous_level=3, move="hint", settings=StrategySettings(max_scaffold_level=3)).level
        == 3
    )  # capped
    no_scaffold = StrategySettings(overrides={"minimal_scaffold": {"enabled": False}})
    assert step(move="explain_basics", settings=no_scaffold).level == 1


# ---------------- scaffold ladder through the API (AC2-03) ----------------


async def test_learner_moves_drive_the_ladder_and_are_recorded(classroom: Classroom, provider):
    cl = classroom
    room, sts, rid = await round_with(cl, "robotics-baseline", ANSWERS)
    await cl.ok(room, "advance")  # THINK -> DIALOGUE
    rm, tok = room["room_id"], sts[3]["token"]
    r = await move(cl, rm, tok, rid, message="I'm not sure")
    assert r.status_code == 200
    r = await move(cl, rm, tok, rid, "explain_basics")  # button, no text
    assert r.status_code == 200 and "feedback loop" in r.json()["text"]
    r = await move(cl, rm, tok, rid, "harder")
    assert r.status_code == 200
    assert [c.scaffold_level for c in provider.contexts] == [2, 4, 1]
    assert provider.contexts[-1].strategy == "extension_question"
    assert provider.contexts[1].learner_move == "explain_basics"
    bad = await move(cl, rm, tok, rid, "give_me_the_answer")
    assert bad.status_code == 422
    with cl.engine.db.session() as s:
        turns = list(
            s.scalars(
                select(DialogueTurn).where(
                    DialogueTurn.round_id == rid, DialogueTurn.role == "tutor"
                )
            )
        )
    assert [t.strategy_id for t in turns] == [
        "minimal_scaffold",
        "minimal_scaffold",
        "extension_question",
    ]
    # learners never see their ladder level or strategy (no permanent labels)
    raw = str(await cl.snap(rm, tok))
    assert "scaffold_level" not in raw and "minimal_scaffold" not in raw


async def test_lesson_cap_limits_the_ladder(classroom: Classroom, provider):
    cl = classroom
    room, sts, rid = await round_with(cl, "strategy-fixture", ANSWERS[:2])
    await cl.ok(room, "advance")
    await move(cl, room["room_id"], sts[0]["token"], rid, "explain_basics")
    assert provider.contexts[-1].scaffold_level == 3  # lesson max_scaffold_level: 3


# ---------------- Show Call and move tags (CR2-03) ----------------


async def test_show_call_uses_a_real_consented_answer_and_tags_moves(
    classroom: Classroom, provider
):
    cl = classroom
    room = await cl.create("robotics-baseline")
    sts = [await cl.join(room["code"], f"S{i}") for i in range(4)]
    private = await cl.join(room["code"], "Private", share=False)
    rid = await cl.to_think(room)
    for st, a in zip(sts, ANSWERS[:4], strict=True):
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, a)
    await cl.act(
        room["room_id"],
        private["token"],
        "submit_initial",
        rid,
        "Secret: measure because test evidence data observe if",
    )
    inst = await to_ready(cl, room)
    show = [c for c in inst["candidates"] if c["content"]["type"] == "show_call"]
    assert len(show) == 1
    assert show[0]["content"]["excerpt"]["text"] in ANSWERS
    assert "Secret" not in str(inst["candidates"])
    assert show[0]["move"] == "build_on"
    assert {c["move"] for c in inst["candidates"]} <= {
        "build_on",
        "challenge_assumption",
        "propose_experiment",
        "connect_concepts",
        None,
    }
    assert "show_call" in provider.curator_inputs[0].allowed_slide_types
    await cl.ok(room, "advance")
    proj = await cl.snap(room["room_id"], room["projection_key"])
    assert "move" not in str(proj["slide"])  # tags are presenter-only metadata


async def test_disabled_strategies_drop_generated_slides(classroom: Classroom, provider):
    cl = classroom
    room, _, _ = await round_with(cl, "strategy-fixture", ANSWERS)
    inst = await to_ready(cl, room)
    types = [c["content"]["type"] for c in inst["candidates"]]
    assert "show_call" not in types and "misconception" not in types
    assert "show_call" not in provider.curator_inputs[0].allowed_slide_types
    assert "counterexample" not in provider.curator_inputs[0].allowed_moves


# ---------------- quiet mode (AC2-04) ----------------


async def test_quiet_mode_blocks_tutoring_until_resumed(classroom: Classroom, provider):
    cl = classroom
    room, sts, rid = await round_with(cl, "robotics-baseline", ANSWERS)
    rm, tok = room["room_id"], sts[0]["token"]
    await cl.ok(room, "advance")  # DIALOGUE
    await cl.ok(room, "quiet_on", args={})
    r = await cl.talk(rm, tok, rid, "hello")
    assert r.status_code == 409 and r.json()["error"]["code"] == "quiet_mode"
    assert (await cl.snap(rm, tok))["room"]["quiet"] is True
    help_r = await cl.c.post(f"/api/rooms/{rm}/me/help", json={"on": True}, headers=cl.auth(tok))
    assert help_r.status_code == 204  # help is never silenced
    assert (await cl.cmd(room, "quiet_on")).status_code == 409
    await cl.ok(room, "quiet_off")
    assert (await cl.talk(rm, tok, rid, "hello")).status_code == 200
    calls = len(provider.contexts)
    await to_ready(cl, room)
    await cl.ok(room, "advance")  # DISCUSSION: screens down automatically
    s = await cl.snap(rm, tok)
    assert s["room"]["phase"] == "DISCUSSION" and s["room"]["quiet"] is True
    r = await cl.talk(rm, tok, rid, "still there?")
    assert r.status_code == 409 and r.json()["error"]["code"] == "quiet_mode"
    assert len(provider.contexts) == calls  # no model call was made
    proj = await cl.snap(rm, room["projection_key"])
    assert proj["slide"] is not None  # projection is not interrupted


async def test_facilitator_note_lands_in_open_questions(classroom: Classroom, provider):
    cl = classroom
    room = await cl.create()
    await cl.ok(room, "start")
    await cl.ok(room, "note", args={"text": "Does carpet change the drift?"})
    assert (await cl.cmd(room, "note", args={"text": "  "})).status_code == 400
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert "Does carpet change the drift?" in inst["open_questions"]
    with cl.engine.db.session() as s:
        assert s.scalar(select(OpenQuestion.source)) == "facilitator"
    s_ = await cl.snap(room["room_id"], room["projection_key"])
    assert "carpet" not in str(s_)


# ---------------- retrieval (AC2-05) ----------------


async def test_retrieval_round_is_unassisted_and_closes_itself(classroom: Classroom, provider):
    cl = classroom
    room = await cl.create("strategy-fixture")
    sts = [await cl.join(room["code"], f"S{i}") for i in range(3)]
    await cl.ok(room, "start")
    await cl.ok(room, "goto_node", args={"node_id": "r1"})
    await cl.ok(room, "launch")
    snap = await cl.snap(room["room_id"], sts[0]["token"])
    rid = snap["round"]["id"]
    assert snap["round"]["kind"] == "retrieval" and snap["round"]["tutor_available"] is False
    for st in sts:
        await cl.act(
            room["room_id"], st["token"], "submit_initial", rid, "measure, compare, adjust"
        )
    # tutor is unreachable at any point of the round
    assert (await cl.talk(room["room_id"], sts[0]["token"], rid, "help?")).status_code == 409
    await cl.tick_after(31)  # all answered + min think: no instructor action needed
    await cl.engine.wait_idle()
    assert await cl.phase(room) == "DISCUSSION_READY"
    assert provider.contexts == []
    assert provider.curator_inputs[-1].round_kind == "retrieval"
    with cl.engine.db.session() as s:
        assert s.get(Round, rid).kind == "retrieval"
    export = (
        await cl.c.get(
            f"/api/rooms/{room['room_id']}/export", headers=cl.auth(room["instructor_token"])
        )
    ).json()
    assert [r["kind"] for r in export["rounds"]] == ["retrieval"]


async def test_retrieval_with_rubric_scans_then_skips_dialogue(classroom: Classroom, provider):
    cl = classroom
    room = await cl.create("robotics-feedback")
    sts = [await cl.join(room["code"], f"S{i}") for i in range(5)]
    await cl.ok(room, "start")
    await cl.ok(room, "goto_node", args={"node_id": "recall"})
    await cl.ok(room, "launch")
    rid = (await cl.snap(room["room_id"], room["instructor_token"]))["room"]["round_id"]
    for st, a in zip(sts, ANSWERS, strict=True):
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, a)
    await cl.ok(room, "advance")  # THINK -> SCAN
    inst = await to_ready(cl, room)
    assert phases(cl, room) == [
        "PRESENTING",
        "PRESENTING",
        "THINK",
        "SCAN",
        "CURATE",
        "DISCUSSION_READY",
    ]
    assert inst["knowledge"]["status"] == "complete"
    assert inst["candidates"][0]["content"]["type"] == "knowledge_reveal"


async def test_skip_ai_in_retrieval_think_goes_to_curate(classroom: Classroom, provider):
    cl = classroom
    room = await cl.create("strategy-fixture")
    st = await cl.join(room["code"], "S0")
    await cl.ok(room, "start")
    await cl.ok(room, "goto_node", args={"node_id": "r1"})
    await cl.ok(room, "launch")
    rid = (await cl.snap(room["room_id"], room["instructor_token"]))["room"]["round_id"]
    await cl.act(room["room_id"], st["token"], "submit_initial", rid, "measure it")
    await cl.ok(room, "skip_ai")
    await cl.engine.wait_idle()
    assert await cl.phase(room) == "DISCUSSION_READY"
