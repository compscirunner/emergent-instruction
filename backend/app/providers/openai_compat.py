"""OpenAI-compatible chat-completions adapter (OpenRouter, vLLM, llama.cpp, LiteLLM, ...).

The API key never leaves the server. Retries are bounded and deadline-aware; note that
the upstream provider may still bill for retried requests.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from collections.abc import Callable
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.providers.base import (
    AssessInput,
    AssessOutput,
    CuratorInput,
    CuratorOutput,
    ProviderError,
    TutorContext,
    TutorOutput,
    Usage,
)
from app.providers.prompts import ASSESSOR_SYSTEM, CURATOR_SYSTEM, TUTOR_SYSTEM

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class OpenAICompatProvider:
    name = "openai"

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        tutor_model: str,
        curator_model: str,
        max_output_tokens: int = 700,
        assessor_model: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        extra_body: dict[str, Any] | None = None,
        io_log: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if not tutor_model or not curator_model:
            raise ValueError("EI_TUTOR_MODEL and EI_CURATOR_MODEL must be set for provider=openai")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), headers=headers, transport=transport
        )
        self.tutor_model = tutor_model
        self.curator_model = curator_model
        self.assessor_model = assessor_model or curator_model
        self.max_output_tokens = max_output_tokens
        # Optional per-attempt record of request and RAW reply, including rejected ones.
        # Off in production unless configured: it contains participant text.
        self.io_log = io_log
        self.extra_body = {
            k: v
            for k, v in (extra_body or {}).items()
            if k not in ("model", "messages", "response_format")
        }

    async def aclose(self) -> None:
        await self.client.aclose()

    async def tutor(self, ctx: TutorContext, timeout: float) -> tuple[TutorOutput, Usage]:
        data = ctx.model_dump(exclude={"dialogue"})
        messages: list[dict[str, str]] = [
            {"role": "system", "content": TUTOR_SYSTEM},
            {
                "role": "user",
                "content": "<student_data>\n" + json.dumps(data) + "\n</student_data>\n"
                "Ask your next question.",
            },
        ]
        for t in ctx.dialogue:
            if t.role == "tutor":
                # Replay the whole object: a bare {"message": ...} history teaches the model
                # to drop the required fields on later turns (seen with Qwen, CR-004 testing).
                reply = {
                    "message": t.text,
                    "mode": t.mode or "clarify",
                    "readiness": t.readiness or "unknown",
                    "suggested_done": False,
                }
                messages.append({"role": "assistant", "content": json.dumps(reply)})
            else:
                messages.append(
                    {"role": "user", "content": f"<student_data>{t.text}</student_data>"}
                )
        return await self._structured(self.tutor_model, messages, TutorOutput, timeout)

    async def curate(self, inp: CuratorInput, timeout: float) -> tuple[CuratorOutput, Usage]:
        messages = [
            {"role": "system", "content": CURATOR_SYSTEM},
            {
                "role": "user",
                "content": "<class_data>\n" + inp.model_dump_json() + "\n</class_data>",
            },
        ]
        return await self._structured(self.curator_model, messages, CuratorOutput, timeout)

    async def assess(self, inp: AssessInput, timeout: float) -> tuple[AssessOutput, Usage]:
        payload = inp.model_dump(exclude={"answers"})
        answers = [a.model_dump() for a in inp.answers]
        messages = [
            {"role": "system", "content": ASSESSOR_SYSTEM},
            {
                "role": "user",
                "content": "Rubric and question:\n"
                + json.dumps(payload)
                + "\n<answers>\n"
                + json.dumps(answers)
                + "\n</answers>",
            },
        ]
        # Per-answer JSON for a whole batch is much larger than a tutor turn.
        return await self._structured(
            self.assessor_model,
            messages,
            AssessOutput,
            timeout,
            max_tokens=max(self.max_output_tokens, 250 * len(inp.answers) + 200),
        )

    async def _structured(
        self,
        model: str,
        messages: list[dict[str, str]],
        schema: type[T],
        timeout: float,
        max_tokens: int | None = None,
    ) -> tuple[T, Usage]:
        deadline = time.monotonic() + timeout
        usage = Usage(provider=self.name, model=model)
        malformed_retry_used = False
        attempt = 0
        while True:
            attempt += 1
            remaining = deadline - time.monotonic()
            if remaining <= 0.5:
                raise ProviderError("deadline exceeded", status="timeout")
            sent = time.monotonic()
            try:
                resp = await self.client.post(
                    "/chat/completions",
                    json={
                        "max_tokens": max_tokens or self.max_output_tokens,
                        "temperature": 0.4,
                        **self.extra_body,
                        "model": model,
                        "messages": messages,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=remaining,
                )
            except httpx.TimeoutException as exc:
                raise ProviderError("provider timeout", status="timeout") from exc
            except httpx.HTTPError as exc:
                if attempt < 3 and await self._backoff(attempt, deadline):
                    continue
                raise ProviderError(f"transport error: {type(exc).__name__}") from exc

            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < 3 and await self._backoff(attempt, deadline):
                    continue
                raise ProviderError(f"provider HTTP {resp.status_code}")
            if resp.status_code >= 400:
                raise ProviderError(f"provider HTTP {resp.status_code}")

            try:
                body = resp.json()
                u = body.get("usage") or {}
                usage.prompt_tokens += int(u.get("prompt_tokens") or 0)
                usage.completion_tokens += int(u.get("completion_tokens") or 0)
                content = body["choices"][0]["message"]["content"] or ""
                parsed = json.loads(_FENCE.sub("", content.strip()))
                result = schema.model_validate(parsed)
                self._log_io(schema, model, attempt, messages, content, "ok", None, sent)
                return result, usage
            except (ValueError, KeyError, IndexError, TypeError, ValidationError) as exc:
                raw = locals().get("content", resp.text[:4000])
                self._log_io(schema, model, attempt, messages, raw, "invalid", exc, sent)
                log.warning("malformed %s output from model=%s", schema.__name__, model)
                if not malformed_retry_used:
                    malformed_retry_used = True
                    continue
                raise ProviderError("malformed model output", status="invalid") from exc

    def _log_io(
        self,
        schema: type[BaseModel],
        model: str,
        attempt: int,
        messages: list[dict[str, str]],
        raw: str,
        status: str,
        exc: Exception | None,
        sent: float,
    ) -> None:
        if self.io_log is None:
            return
        err: Any = None
        if isinstance(exc, ValidationError):
            err = [{"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()][:5]
        elif exc is not None:
            err = f"{type(exc).__name__}: {exc}"[:300]
        try:
            self.io_log(
                {
                    "output_schema": schema.__name__,
                    "model": model,
                    "attempt": attempt,
                    "status": status,
                    "latency_ms": int((time.monotonic() - sent) * 1000),
                    "messages": messages,
                    "raw_output": raw,
                    "error": err,
                }
            )
        except Exception:  # logging must never break a lesson
            log.exception("model I/O log failed")

    @staticmethod
    async def _backoff(attempt: int, deadline: float) -> bool:
        delay = min(4.0, 0.5 * 2**attempt) * (0.5 + random.random())  # noqa: S311
        if time.monotonic() + delay + 1.0 > deadline:
            return False
        await asyncio.sleep(delay)
        return True
