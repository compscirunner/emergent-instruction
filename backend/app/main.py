from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import import_lesson_text, router, ws_router
from app.config import Settings
from app.db.session import Database
from app.providers.base import Provider
from app.providers.fake import FakeProvider
from app.providers.openai_compat import OpenAICompatProvider
from app.services.auth import RateLimiter
from app.services.engine import ApiError, Engine
from app.services.hub import Hub

log = logging.getLogger("emergent")


def make_provider(settings: Settings) -> Provider | None:
    if settings.provider == "none":
        return None
    if settings.provider == "fake":
        return FakeProvider(latency=settings.fake_latency_seconds)
    key = settings.ai_api_key.get_secret_value() if settings.ai_api_key else None
    return OpenAICompatProvider(
        base_url=settings.ai_base_url,
        api_key=key,
        tutor_model=settings.tutor_model,
        curator_model=settings.curator_model,
        max_output_tokens=settings.ai_max_output_tokens,
        extra_body=settings.ai_extra_body,
        io_log=_jsonl_writer(settings.ai_io_log) if settings.ai_io_log else None,
    )


def _jsonl_writer(path: Path) -> Callable[[dict[str, Any]], None]:
    log.warning("EI_AI_IO_LOG is set: model inputs/outputs (participant text) go to %s", path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def write(entry: dict[str, Any]) -> None:
        with path.open("a") as f:
            f.write(json.dumps({"at": time.time(), **entry}) + "\n")

    return write


def load_lessons_dir(engine: Engine, directory: Path) -> None:
    if not directory.is_dir():
        return
    for path in sorted(directory.glob("*.y*ml")):
        try:
            info = import_lesson_text(engine, path.read_text())
            log.info("lesson loaded: %s", info["key"])
        except ApiError as exc:
            log.error("lesson %s rejected: %s", path.name, exc.message)


async def _scheduler(engine: Engine) -> None:
    interval = engine.settings.tick_interval_seconds
    last_purge = 0.0
    while True:
        await engine.tick()
        if engine.clock() - last_purge > 3600:
            last_purge = engine.clock()
            n = await asyncio.to_thread(engine.purge_expired)
            if n:
                log.info("retention: deleted %d expired rooms", n)
        await asyncio.sleep(interval)


def create_app(
    settings: Settings | None = None, provider: Provider | None | str = "default"
) -> FastAPI:
    settings = settings or Settings()
    db = Database(settings.database_url)
    hub = Hub()
    prov = make_provider(settings) if provider == "default" else provider
    engine = Engine(settings, db, hub, prov)  # type: ignore[arg-type]

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.run_migrations:
            await asyncio.to_thread(db.migrate)
        load_lessons_dir(engine, settings.lessons_dir)
        engine.load_active()
        task = None
        if settings.tick_interval_seconds > 0:
            task = asyncio.create_task(_scheduler(engine))
        log.info("ready: provider=%s rooms=%d", settings.provider, len(engine.active))
        try:
            yield
        finally:
            if task:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            await engine.wait_idle()
            if engine.provider:
                await engine.provider.aclose()

    app = FastAPI(title="Emergent Instruction", version="0.1.0", lifespan=lifespan)
    app.state.engine = engine
    app.state.limiter = RateLimiter()

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status
        )

    app.include_router(router)
    app.include_router(ws_router)

    static = settings.static_dir
    if static and (static / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str) -> FileResponse:
            if path.startswith(("api/", "ws/")):
                raise ApiError(404, "not_found")
            candidate = (static / path).resolve()
            if path and candidate.is_file() and candidate.is_relative_to(static.resolve()):
                return FileResponse(candidate)
            return FileResponse(static / "index.html")

    return app


def factory() -> FastAPI:
    """Entry point: `uvicorn app.main:factory --factory`."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    return create_app()
