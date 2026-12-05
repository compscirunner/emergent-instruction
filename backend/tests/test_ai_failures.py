"""Provider failure paths, validation of curator output, and stale-result fencing."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.providers.base import (
    CuratorInput,
    CuratorOutput,
    ProviderError,
    TutorContext,
    TutorOutput,
    Usage,
)
from app.providers.fake import FakeProvider
from app.providers.openai_compat import OpenAICompatProvider
from tests.conftest import Classroom


class ScriptedProvider(FakeProvider):
    """Fake provider with injectable curator/tutor behaviour."""

    def __init__(self) -> None:
        super().__init__(latency=0)
        self.curate_impl = None
        self.tutor_fail = False
        self.curator_inputs: list[CuratorInput] = []
        self.tutor_calls = 0

    async def tutor(self, ctx: TutorContext, timeout: float):
        self.tutor_calls += 1
        if self.tutor_fail:
            raise ProviderError("boom")
        return await super().tutor(ctx, timeout)

    async def curate(self, inp: CuratorInput, timeout: float):
        self.curator_inputs.append(inp)
        if self.curate_impl:
            return await self.curate_impl(inp)
        return await super().curate(inp, timeout)


@pytest.fixture
def provider():
    return ScriptedProvider()


async def to_revise_done(cl: Classroom, answers: list[str], **join_kw):
    room = await cl.create()
    sts = [await cl.join(room["code"], f"S{i}", **join_kw) for i in range(len(answers))]
    rid = await cl.to_think(room)
    for st, a in zip(sts, answers, strict=True):
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, a)
    await cl.ok(room, "advance")  # -> DIALOGUE
    await cl.ok(room, "advance")  # -> REVISE
    return room, sts, rid


async def test_unknown_response_ids_rejected_and_fallback_used(classroom: Classroom, provider):
    async def bad(inp: CuratorInput):
        return CuratorOutput.model_validate(
            {
                "snapshot_id": inp.snapshot_id,
                "slides": [
                    {"type": "quote", "title": "Invented", "response_ids": ["r999"], "prompt": "?"}
                ],
            }
        ), Usage(provider="fake", model="x")

    provider.curate_impl = bad
    cl = classroom
    room, _, _ = await to_revise_done(cl, ["alpha beta gamma", "delta epsilon zeta"])
    await cl.ok(room, "advance")  # -> CURATE
    await cl.engine.wait_idle()
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["room"]["phase"] == "DISCUSSION_READY"
    assert inst["degraded"] and "Curator" in inst["degraded"]
    assert all(c["provenance"] == "fallback" for c in inst["candidates"])
    texts = {e["text"] for c in inst["candidates"] for e in c["content"].get("excerpts", [])}
    assert texts == {"alpha beta gamma", "delta epsilon zeta"}


async def test_stale_curation_result_is_fenced(classroom: Classroom, provider):
    gate = asyncio.Event()

    async def slow(inp: CuratorInput):
        await gate.wait()
        return await FakeProvider().curate(inp, 5)

    provider.curate_impl = slow
    cl = classroom
    room, _, _ = await to_revise_done(cl, ["one two three", "four five six"])
    await cl.ok(room, "advance")  # -> CURATE, curator blocked
    await asyncio.sleep(0)
    await cl.ok(room, "skip_ai")  # instructor takes the fallback
    gate.set()
    await cl.engine.wait_idle()
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["room"]["phase"] == "DISCUSSION_READY"
    assert all(c["provenance"] == "fallback" for c in inst["candidates"])


async def test_curator_timeout_falls_back(classroom: Classroom, provider):
    async def never(inp: CuratorInput):
        await asyncio.sleep(3600)

    provider.curate_impl = never
    cl = classroom
    room, _, _ = await to_revise_done(cl, ["one two three", "four five six"])
    await cl.ok(room, "advance")
    await asyncio.sleep(0)
    await cl.tick_after(31)
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["room"]["phase"] == "DISCUSSION_READY"
    assert "too long" in inst["degraded"]


async def test_tutor_failure_degrades_without_stalling(classroom: Classroom, provider):
    provider.tutor_fail = True
    cl = classroom
    room = await cl.create()
    st = await cl.join(room["code"], "A")
    rid = await cl.to_think(room)
    await cl.act(room["room_id"], st["token"], "submit_initial", rid, "guess")
    await cl.ok(room, "advance")
    r = await cl.talk(room["room_id"], st["token"], rid, "hello?")
    assert r.status_code == 200 and r.json()["role"] == "system"
    inst = await cl.snap(room["room_id"], room["instructor_token"])
    assert inst["degraded"]
    await cl.tick_after(301)
    assert await cl.phase(room) == "REVISE"


async def test_duplicate_dialogue_request_is_not_billed_twice(classroom: Classroom, provider):
    cl = classroom
    room = await cl.create()
    st = await cl.join(room["code"], "A")
    rid = await cl.to_think(room)
    await cl.act(room["room_id"], st["token"], "submit_initial", rid, "guess")
    await cl.ok(room, "advance")
    r1 = await cl.talk(room["room_id"], st["token"], rid, "why?", rid="req-duplicate-1")
    r2 = await cl.talk(room["room_id"], st["token"], rid, "why?", rid="req-duplicate-1")
    assert r1.json() == r2.json() and provider.tutor_calls == 1
    s = await cl.snap(room["room_id"], st["token"])
    assert [t["role"] for t in s["round"]["dialogue"]] == ["student", "tutor"]


async def test_tutor_turn_limit(classroom: Classroom, provider):
    cl = classroom
    room = await cl.create()
    st = await cl.join(room["code"], "A")
    rid = await cl.to_think(room)
    await cl.act(room["room_id"], st["token"], "submit_initial", rid, "guess")
    await cl.ok(room, "advance")
    for i in range(5):
        assert (await cl.talk(room["room_id"], st["token"], rid, f"msg {i}")).status_code == 200
    r = await cl.talk(room["room_id"], st["token"], rid, "one more")
    assert r.json()["error"]["code"] == "turn_limit"


async def test_curator_only_receives_consented_text(classroom: Classroom, provider):
    cl = classroom
    room = await cl.create()
    a = await cl.join(room["code"], "A", ai=True, share=True)
    b = await cl.join(room["code"], "B", ai=False, share=True)
    c = await cl.join(room["code"], "C", ai=True, share=False)
    rid = await cl.to_think(room)
    for st, text in ((a, "shared and ai ok"), (b, "no ai please"), (c, "keep private")):
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, text)
    for _ in range(3):
        await cl.ok(room, "advance")
    await cl.engine.wait_idle()
    sent = json.dumps([i.model_dump() for i in provider.curator_inputs])
    assert "shared and ai ok" in sent
    assert "no ai please" not in sent and "keep private" not in sent
    assert "B" not in [r.id for i in provider.curator_inputs for r in i.responses]


# ---------------- OpenAI-compatible adapter ----------------


def _completion(content: str) -> dict:
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def _ctx() -> TutorContext:
    return TutorContext(
        question="q",
        original_answer="a",
        answer_status="submitted",
        dialogue=[],
        tutor_turns_used=0,
        max_turns=5,
        remaining_seconds=60,
    )


async def test_openai_adapter_retries_malformed_then_succeeds():
    calls: list[httpx.Request] = []
    replies = [
        httpx.Response(429),
        httpx.Response(200, json=_completion("not json")),
        httpx.Response(
            200,
            json=_completion(
                '```json\n{"message":"What would you measure?","mode":"challenge"}\n```'
            ),
        ),
    ]

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return replies.pop(0)

    p = OpenAICompatProvider(
        "http://llm.local/v1",
        "sk-SECRET",
        "tutor-m",
        "cur-m",
        transport=httpx.MockTransport(handler),
    )
    p._backoff = staticmethod(lambda attempt, deadline: _true())  # type: ignore[method-assign]
    out, usage = await p.tutor(_ctx(), timeout=10)
    assert isinstance(out, TutorOutput) and out.mode == "challenge"
    assert usage.prompt_tokens == 20
    assert calls[0].headers["authorization"] == "Bearer sk-SECRET"
    body = json.loads(calls[0].content)
    assert body["model"] == "tutor-m" and "<student_data>" in body["messages"][1]["content"]
    await p.aclose()


async def _true() -> bool:
    return True


async def test_openai_adapter_gives_up_on_repeated_garbage():
    p = OpenAICompatProvider(
        "http://llm.local/v1",
        None,
        "t",
        "c",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=_completion("{}"))),
    )
    with pytest.raises(ProviderError) as exc:
        await p.tutor(_ctx(), timeout=10)
    assert exc.value.status == "invalid"
    await p.aclose()


async def test_api_key_never_exposed(tmp_path):
    from app.main import create_app
    from tests.conftest import make_settings

    app = create_app(
        make_settings(
            tmp_path,
            provider="openai",
            ai_api_key="sk-TOPSECRET",
            tutor_model="m",
            curator_model="m",
        )
    )
    app.state.engine.db.create_all()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        for path in ("/api/info", "/api/health", "/api/lessons", "/openapi.json"):
            assert "TOPSECRET" not in (await c.get(path)).text
    await app.state.engine.provider.aclose()
