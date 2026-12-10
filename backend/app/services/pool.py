"""Runtime model pool: one provider instance and concurrency limit per configured model.

Built from EI_MODEL_POOL_FILE (protected server config). Without one, the legacy single
provider settings become a one-entry pool, so every existing setup keeps working and is
honestly reported as single-model (no cross-model comparison is implied).
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from app.config import Settings
from app.domain.model_pool import (
    NEUTRAL_NAME,
    ModelEntry,
    PoolConfig,
    ProviderConfig,
    pseudonyms,
)
from app.providers.base import Provider
from app.providers.fake import FakeProvider
from app.providers.openai_compat import OpenAICompatProvider

log = logging.getLogger("emergent")


class PoolError(Exception):
    pass


def _is_local(url: str) -> bool:
    host = urlparse(url).hostname or ""
    if host in ("localhost",) or host.endswith((".local", ".localhost", ".lan")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


class ModelPool:
    def __init__(
        self, cfg: PoolConfig, providers: dict[str, Provider], legacy: bool = False
    ) -> None:
        self.cfg = cfg
        self.providers = providers
        self.legacy = legacy  # built from single-provider settings, not a pool file
        self.version = cfg.version_hash()
        self._sems: dict[str, asyncio.Semaphore] = {}

    # ---------------- construction ----------------
    @classmethod
    def load(
        cls,
        settings: Settings,
        io_log: Callable[[dict[str, Any]], None] | None = None,
        env: dict[str, str] | None = None,
    ) -> ModelPool | None:
        if settings.model_pool_file is not None:
            return cls.from_file(settings.model_pool_file, settings, io_log, env)
        if settings.provider == "none":
            return None
        if settings.provider == "fake":
            prov: Provider = FakeProvider(latency=settings.fake_latency_seconds)
            return cls.wrap(prov, settings, destination="local")
        key = settings.ai_api_key.get_secret_value() if settings.ai_api_key else None
        prov = OpenAICompatProvider(
            base_url=settings.ai_base_url,
            api_key=key,
            tutor_model=settings.tutor_model,
            curator_model=settings.curator_model,
            max_output_tokens=settings.ai_max_output_tokens,
            extra_body=settings.ai_extra_body,
            io_log=io_log,
        )
        return cls.wrap(prov, settings, "local" if _is_local(settings.ai_base_url) else "cloud")

    @classmethod
    def wrap(cls, provider: Provider, settings: Settings, destination: str = "local") -> ModelPool:
        """A one-entry pool around an existing provider (legacy config, tests, simulation)."""
        notice = settings.ai_data_notice or (
            "A built-in offline helper; nothing is sent to an AI company."
            if provider.name == "fake"
            else "An AI model chosen by your facilitator."
        )
        cfg = PoolConfig(
            providers=[
                ProviderConfig(
                    id="default", kind="fake", destination=destination, disclosure=notice[:200]
                )
            ],
            models=[
                ModelEntry(
                    id="default", provider="default", max_concurrency=settings.ai_max_concurrency
                )
            ],
        )
        return cls(cfg, {"default": provider}, legacy=True)

    @classmethod
    def from_file(
        cls,
        path: Path,
        settings: Settings,
        io_log: Callable[[dict[str, Any]], None] | None = None,
        env: dict[str, str] | None = None,
    ) -> ModelPool:
        try:
            raw = yaml.safe_load(path.read_text())
        except (OSError, yaml.YAMLError) as exc:
            raise PoolError(f"model pool file {path}: {exc}") from exc
        cfg = PoolConfig.model_validate((raw or {}).get("model_pool", raw))
        return cls.build(cfg, settings, io_log, env)

    @classmethod
    def build(
        cls,
        cfg: PoolConfig,
        settings: Settings,
        io_log: Callable[[dict[str, Any]], None] | None = None,
        env: dict[str, str] | None = None,
    ) -> ModelPool:
        env = dict(os.environ) if env is None else env
        providers: dict[str, Provider] = {}
        for m in cfg.models:
            pc = cfg.provider(m.provider)
            if pc.kind == "fake":
                providers[m.id] = FakeProvider(latency=settings.fake_latency_seconds, label=m.id)
                continue
            key = None
            if pc.api_key_env:
                key = env.get(pc.api_key_env)
                if not key:
                    raise PoolError(f"provider '{pc.id}': env var {pc.api_key_env} is not set")
            providers[m.id] = OpenAICompatProvider(
                base_url=pc.base_url or "",
                api_key=key,
                tutor_model=m.model,
                curator_model=m.model,
                max_output_tokens=settings.ai_max_output_tokens,
                extra_body=pc.extra_body,
                io_log=io_log,
            )
        return cls(cfg, providers)

    # ---------------- runtime ----------------
    @property
    def model_ids(self) -> list[str]:
        return [m.id for m in self.cfg.models]

    @property
    def single_model(self) -> bool:
        return len(self.cfg.models) == 1

    def entry(self, mid: str) -> ModelEntry:
        return next(m for m in self.cfg.models if m.id == mid)

    def get(self, mid: str) -> Provider:
        return self.providers[mid]

    def sem(self, mid: str) -> asyncio.Semaphore:
        if mid not in self._sems:
            self._sems[mid] = asyncio.Semaphore(self.entry(mid).max_concurrency)
        return self._sems[mid]

    def role(self, role: str) -> str:
        """Model id for the curator (slide preparation) or assessor (knowledge scan)."""
        curator = self.cfg.roles.curator or self.cfg.models[0].id
        if role == "assessor":
            return self.cfg.roles.assessor or curator
        return curator

    def destinations(self) -> list[dict[str, str]]:
        seen: dict[str, dict[str, str]] = {}
        for m in self.cfg.models:
            p = self.cfg.provider(m.provider)
            seen.setdefault(p.id, {"destination": p.destination, "disclosure": p.disclosure})
        return list(seen.values())

    def has_local(self) -> bool:
        return any(self.cfg.destination(m) == "local" for m in self.model_ids)

    def has_cloud(self) -> bool:
        return any(self.cfg.destination(m) == "cloud" for m in self.model_ids)

    def public_name(self, mid: str | None, round_id: str) -> str:
        """What a participant sees. Blind mode never reveals which model it is."""
        mode = self.cfg.assignment.identity
        if mid is None or mode == "blind" or self.single_model:
            return NEUTRAL_NAME
        if mode == "pseudonym":
            return pseudonyms(self.model_ids, round_id).get(mid, NEUTRAL_NAME)
        return mid

    def redacted(self) -> dict[str, Any]:
        """Admin view: configuration without keys or env values."""
        return {
            "version": self.version,
            "legacy_single_provider": self.legacy,
            "providers": [
                {
                    "id": p.id,
                    "kind": p.kind,
                    "host": urlparse(p.base_url).hostname if p.base_url else None,
                    "destination": p.destination,
                    "disclosure": p.disclosure,
                    "key_configured": bool(p.api_key_env),
                }
                for p in self.cfg.providers
            ],
            "models": [m.model_dump() for m in self.cfg.models],
            "roles": {"curator": self.role("curator"), "assessor": self.role("assessor")},
            "assignment": self.cfg.assignment.model_dump(),
            "budget": self.cfg.budget.model_dump(),
        }

    async def aclose(self) -> None:
        for p in self.providers.values():
            await p.aclose()
