"""Runtime configuration. Everything is read from EI_* environment variables (or .env)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EI_", env_file=".env", extra="ignore")

    database_url: str = f"sqlite:///{REPO_ROOT / 'data' / 'emergent.db'}"
    lessons_dir: Path = REPO_ROOT / "lessons"
    # Built frontend (frontend/dist). Served by the backend when present.
    static_dir: Path | None = REPO_ROOT / "frontend" / "dist"

    # If set, creating rooms and importing lessons requires this key.
    instructor_key: SecretStr | None = None
    # Extra browser origins allowed to open WebSockets (same-origin is always allowed).
    allowed_origins: list[str] = []

    # --- Inference (BYOK, server-side only) ---
    # fake: deterministic offline provider. openai: any OpenAI-compatible endpoint.
    # none: AI disabled; the room runs on deterministic fallbacks.
    provider: Literal["fake", "openai", "none"] = "fake"
    ai_base_url: str = "https://openrouter.ai/api/v1"
    ai_api_key: SecretStr | None = None
    tutor_model: str = ""
    curator_model: str = ""
    ai_timeout_seconds: float = 20.0
    ai_max_concurrency: int = 8
    ai_max_output_tokens: int = 700
    # Extra JSON merged into every chat request, for server-specific switches, e.g.
    # EI_AI_EXTRA_BODY='{"chat_template_kwargs": {"enable_thinking": false}}' for a
    # reasoning model on llama.cpp/vLLM. Cannot override model, messages or response_format.
    ai_extra_body: dict[str, Any] = {}
    # Development only: append every model request and RAW reply (incl. rejected ones) as
    # JSONL. Contains participant text and is NOT removed by room deletion or retention.
    ai_io_log: Path | None = None
    # CR-002 model pool: YAML file of providers and models (protected server config; keys
    # by env var NAME only). Unset = the single provider above, as a one-model pool.
    model_pool_file: Path | None = None
    room_token_budget: int = 250_000
    # Human-readable statement shown to students before they join.
    ai_data_notice: str = ""
    fake_latency_seconds: float = 0.6

    # --- Orchestration ---
    min_think_seconds: float = 30.0
    min_dialogue_seconds: float = 60.0
    tick_interval_seconds: float = 0.5  # 0 disables the background scheduler (tests)
    retention_days: int = 7
    run_migrations: bool = True

    # --- Abuse limits ---
    # Per client IP. Generous because a whole class may share one NAT'd library IP.
    join_rate_per_minute: int = 120
    create_rate_per_minute: int = 10
    max_answer_chars: int = 2000
    max_message_chars: int = 800
