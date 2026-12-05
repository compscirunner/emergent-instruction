from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.main import create_app, load_lessons_dir
from app.providers.base import Provider
from app.providers.fake import FakeProvider
from app.services.engine import Engine

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


class FakeClock:
    def __init__(self) -> None:
        self.t = 1_800_000_000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def make_settings(tmp_path: Path, **kw: Any) -> Settings:
    base: dict[str, Any] = {
        "database_url": f"sqlite:///{tmp_path / 'test.db'}",
        "lessons_dir": REPO / "lessons",
        "static_dir": None,
        "tick_interval_seconds": 0,
        "run_migrations": False,
        "fake_latency_seconds": 0,
        "join_rate_per_minute": 1000,
        "create_rate_per_minute": 1000,
    }
    base.update(kw)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


class Classroom:
    """Drives the HTTP API like the three browser views would."""

    def __init__(self, client: httpx.AsyncClient, engine: Engine, clock: FakeClock) -> None:
        self.c = client
        self.engine = engine
        self.clock = clock

    async def create(self, lesson_id: str = "robotics-baseline") -> dict[str, str]:
        """Baseline tests use the rubric-free fixture: CR-001 AC-13 (original phase graph)."""
        lessons = (await self.c.get("/api/lessons")).json()
        key = next(lesson["key"] for lesson in lessons if lesson["id"] == lesson_id)
        r = await self.c.post("/api/rooms", json={"lesson_key": key})
        assert r.status_code == 201, r.text
        return r.json()

    async def join(
        self, code: str, alias: str, ai: bool = True, share: bool = True
    ) -> dict[str, str]:
        r = await self.c.post(
            "/api/join",
            json={"code": code, "alias": alias, "ai_consent": ai, "share_consent": share},
        )
        assert r.status_code == 201, r.text
        return r.json()

    @staticmethod
    def auth(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    async def snap(self, room_id: str, token: str) -> dict[str, Any]:
        r = await self.c.get(f"/api/rooms/{room_id}/snapshot", headers=self.auth(token))
        assert r.status_code == 200, r.text
        return r.json()

    async def cmd(self, room: dict[str, str], ctype: str, **kw: Any) -> httpx.Response:
        body: dict[str, Any] = {"type": ctype, "idempotency_key": uuid.uuid4().hex}
        body.update(kw)
        return await self.c.post(
            f"/api/rooms/{room['room_id']}/commands",
            json=body,
            headers=self.auth(room["instructor_token"]),
        )

    async def ok(self, room: dict[str, str], ctype: str, **kw: Any) -> None:
        r = await self.cmd(room, ctype, **kw)
        assert r.status_code == 200, r.text

    async def act(
        self, room_id: str, token: str, action: str, round_id: str, text: str = ""
    ) -> httpx.Response:
        return await self.c.post(
            f"/api/rooms/{room_id}/me/act/{action}",
            json={"round_id": round_id, "text": text},
            headers=self.auth(token),
        )

    async def talk(
        self, room_id: str, token: str, round_id: str, message: str = "", rid: str | None = None
    ) -> httpx.Response:
        return await self.c.post(
            f"/api/rooms/{room_id}/me/dialogue",
            json={"round_id": round_id, "request_id": rid or uuid.uuid4().hex, "message": message},
            headers=self.auth(token),
        )

    async def phase(self, room: dict[str, str]) -> str:
        return (await self.snap(room["room_id"], room["instructor_token"]))["room"]["phase"]

    async def to_think(self, room: dict[str, str]) -> str:
        await self.ok(room, "start")
        await self.ok(room, "launch")
        s = await self.snap(room["room_id"], room["instructor_token"])
        assert s["room"]["phase"] == "THINK"
        return s["room"]["round_id"]

    async def tick_after(self, seconds: float) -> None:
        self.clock.advance(seconds)
        await self.engine.tick()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def provider() -> Provider | None:
    return FakeProvider(latency=0)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
async def classroom(
    settings: Settings, provider: Provider | None, clock: FakeClock
) -> AsyncIterator[Classroom]:
    app = create_app(settings, provider=provider)
    engine: Engine = app.state.engine
    engine.clock = clock
    engine.db.create_all()
    load_lessons_dir(engine, settings.lessons_dir)
    load_lessons_dir(engine, FIXTURES)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield Classroom(client, engine, clock)
    await engine.wait_idle()
