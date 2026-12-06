"""In-process app under test, virtual clock and a recording provider (CR-004 §8.1).

The production app is built exactly as it is served; only the clock, the database location
and the AI adapter are injected. The recording wrapper keeps every model input so the
observer can prove hidden simulation state never reached production (AT4-18).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import Settings
from app.main import create_app, load_lessons_dir
from app.providers.base import (
    AssessInput,
    AssessOutput,
    CuratorInput,
    CuratorOutput,
    Provider,
    TutorContext,
    TutorOutput,
    Usage,
)
from app.services.engine import Engine

REPO = Path(__file__).resolve().parents[2]


class VirtualClock:
    def __init__(self, start: float = 1_800_000_000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class RecordingProvider:
    """Delegates to the provider under test and keeps a copy of every input it was given."""

    def __init__(self, inner: Provider) -> None:
        self.inner = inner
        self.name = inner.name
        self.inputs: list[tuple[str, str]] = []  # (role, serialized input)
        # Every call: input, validated output or error. Every raw attempt (real models
        # only): exact messages sent and the raw reply, including rejected replies.
        self.calls: list[dict[str, Any]] = []
        self.attempts: list[dict[str, Any]] = []
        if hasattr(inner, "io_log"):
            inner.io_log = self.attempts.append

    async def _call(self, role: str, inp: BaseModel, fn: Callable[[], Awaitable[Any]]) -> Any:
        raw_in = inp.model_dump_json()
        self.inputs.append((role, raw_in))
        entry: dict[str, Any] = {"seq": len(self.calls) + 1, "role": role, "input": raw_in}
        self.calls.append(entry)
        try:
            out, usage = await fn()
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
            raise
        entry["output"] = out.model_dump()
        entry["usage"] = usage.model_dump()
        return out, usage

    async def tutor(self, ctx: TutorContext, timeout: float) -> tuple[TutorOutput, Usage]:
        return await self._call("tutor", ctx, lambda: self.inner.tutor(ctx, timeout))

    async def curate(self, inp: CuratorInput, timeout: float) -> tuple[CuratorOutput, Usage]:
        return await self._call("curator", inp, lambda: self.inner.curate(inp, timeout))

    async def assess(self, inp: AssessInput, timeout: float) -> tuple[AssessOutput, Usage]:
        return await self._call("assessor", inp, lambda: self.inner.assess(inp, timeout))

    async def aclose(self) -> None:
        await self.inner.aclose()


class AppUnderTest:
    def __init__(self, db_path: Path, provider: Provider) -> None:
        settings = Settings(  # type: ignore[call-arg]
            _env_file=None,
            database_url=f"sqlite:///{db_path}",
            lessons_dir=REPO / "lessons",
            static_dir=None,
            tick_interval_seconds=0,  # the controller ticks the virtual clock itself
            run_migrations=False,
            fake_latency_seconds=0,
            join_rate_per_minute=10_000,
            create_rate_per_minute=10_000,
        )
        self.recorder = RecordingProvider(provider)
        self.app = create_app(settings, provider=self.recorder)
        self.engine: Engine = self.app.state.engine
        self.clock = VirtualClock()
        self.engine.clock = self.clock
        self.engine.db.create_all()
        load_lessons_dir(self.engine, settings.lessons_dir)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://sim.test"
        )

    async def tick(self, seconds: float) -> None:
        self.clock.advance(seconds)
        await self.engine.tick()
        await self.engine.wait_idle()

    async def aclose(self) -> None:
        await self.engine.wait_idle()
        await self.client.aclose()
        await self.recorder.aclose()
        self.engine.db.engine.dispose()

    @staticmethod
    def auth(token: str) -> dict[str, Any]:
        return {"Authorization": f"Bearer {token}"}
