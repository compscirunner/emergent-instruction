"""OpenAI-compatible adapter: history replay, extra body, raw I/O logging."""

from __future__ import annotations

import json

import httpx

from app.providers.base import TutorContext, TutorTurn
from app.providers.openai_compat import OpenAICompatProvider

GOOD = {"message": "What would you measure?", "mode": "clarify", "readiness": "unknown"}


def _ctx() -> TutorContext:
    return TutorContext(
        question="How could a robot know it made a mistake?",
        original_answer="Equal commands go straight.",
        answer_status="submitted",
        dialogue=[
            TutorTurn(role="tutor", text="Why?", mode="challenge", readiness="developing"),
            TutorTurn(role="student", text="Because the motors match."),
        ],
        tutor_turns_used=1,
        max_turns=5,
        remaining_seconds=200,
    )


async def test_history_replays_full_reply_and_rejected_output_is_logged():
    replies = [{"message": "no mode here"}, GOOD]  # first reply is missing 'mode'
    requests: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests.append(json.loads(req.content))
        body = replies[len(requests) - 1]
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(body)}}]})

    log: list[dict] = []
    p = OpenAICompatProvider(
        "http://model.test/v1",
        None,
        "m",
        "m",
        transport=httpx.MockTransport(handler),
        extra_body={"chat_template_kwargs": {"enable_thinking": False}, "model": "evil"},
        io_log=log.append,
    )
    out, _ = await p.tutor(_ctx(), timeout=10)
    assert out.mode == "clarify"

    sent = requests[0]
    assert sent["model"] == "m"  # extra_body cannot override the model
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}
    prior = next(m for m in sent["messages"] if m["role"] == "assistant")
    assert json.loads(prior["content"]) == {
        "message": "Why?",
        "mode": "challenge",
        "readiness": "developing",
        "suggested_done": False,
    }

    assert [e["status"] for e in log] == ["invalid", "ok"]
    assert json.loads(log[0]["raw_output"]) == {"message": "no mode here"}
    assert log[0]["error"][0]["loc"] == ["mode"]
    assert log[0]["messages"] == sent["messages"]
    await p.aclose()
