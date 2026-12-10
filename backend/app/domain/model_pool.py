"""Model pool configuration and balanced assignment (CR-002 §5, CR2-05/06/07).

The pool is protected server configuration, never lesson content. It names providers
(endpoint + where the data goes) and model entries (which model, weight, limits). Secrets are
referenced by environment-variable NAME only; nothing here is ever sent to a browser except
the providers' plain-language disclosures.

Assignment is pure and deterministic from a seed: shuffle, then fill each model up to a
target count derived from its weight (largest remainder), respecting each participant's
permitted destinations, per-model participant caps and, when rotating, preferring a model
they did not have last round. Equal weights and no constraints give counts that differ by at
most one (AC2-06).
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections.abc import Iterable
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, model_validator

Destination = Literal["local", "cloud"]
Identity = Literal["blind", "pseudonym", "transparent"]
AiScope = Literal["any", "local"]

_ID = r"^[a-z][a-z0-9_-]{0,39}$"
_ENV = re.compile(r"^[A-Z_][A-Z0-9_]{0,63}$")
NEUTRAL_NAME = "Classroom AI"
PSEUDONYMS = ("Kestrel", "Heron", "Otter", "Lynx", "Wren", "Marten", "Plover", "Ibex")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProviderConfig(_Strict):
    id: str = Field(pattern=_ID)
    kind: Literal["openai", "fake"]
    base_url: str | None = None
    api_key_env: str | None = None  # NAME of the env var holding the key, never the key
    destination: Destination
    # Shown to participants before they join: who processes their text, and where.
    disclosure: str = Field(min_length=3, max_length=200)
    extra_body: dict = Field(default_factory=dict)


class ModelEntry(_Strict):
    id: str = Field(pattern=_ID)  # admin-chosen label; the presenter sees this, not `model`
    provider: str
    model: str = Field(default="", max_length=200)
    weight: float = Field(default=1.0, gt=0, le=100)
    max_concurrency: int = Field(default=4, ge=1, le=64)
    max_participants: int | None = Field(default=None, ge=1)
    max_tokens_per_room: int | None = Field(default=None, ge=1000)


class AssignmentPolicy(_Strict):
    rotate_between_rounds: bool = True
    identity: Identity = "blind"
    # pool: on a failed or exhausted model, move the learner to another permitted model
    # (once per round, recorded). manual: no switch; the learner continues without AI.
    failover: Literal["pool", "manual"] = "pool"


class Roles(_Strict):
    curator: str | None = None  # slide preparation (the synthesis role); default: first model
    assessor: str | None = None  # knowledge scan; default: the curator model


class PoolBudget(_Strict):
    # Tokens per room that tutoring may never consume, kept for slide preparation.
    synthesis_reserve_tokens: int = Field(default=0, ge=0)


class PoolConfig(_Strict):
    version: Literal[1] = 1
    providers: list[ProviderConfig] = Field(min_length=1)
    models: list[ModelEntry] = Field(min_length=1)
    roles: Roles = Field(default_factory=Roles)
    assignment: AssignmentPolicy = Field(default_factory=AssignmentPolicy)
    budget: PoolBudget = Field(default_factory=PoolBudget)
    # If set, every openai provider's host must be listed (no arbitrary endpoints).
    allowed_hosts: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> PoolConfig:
        pids = [p.id for p in self.providers]
        mids = [m.id for m in self.models]
        for kind, ids in (("provider", pids), ("model", mids)):
            dup = {i for i in ids if ids.count(i) > 1}
            if dup:
                raise ValueError(f"duplicate {kind} id(s): {sorted(dup)}")
        for p in self.providers:
            if p.kind == "openai":
                url = urlparse(p.base_url or "")
                if url.scheme not in ("http", "https") or not url.hostname:
                    raise ValueError(f"provider '{p.id}': base_url must be an http(s) URL")
                if self.allowed_hosts and url.hostname not in self.allowed_hosts:
                    raise ValueError(f"provider '{p.id}': host '{url.hostname}' not allowed")
            elif p.base_url or p.api_key_env:
                raise ValueError(f"provider '{p.id}': fake providers take no endpoint or key")
            if p.api_key_env is not None and not _ENV.match(p.api_key_env):
                raise ValueError(f"provider '{p.id}': api_key_env must be an env var NAME")
            for k in ("model", "messages", "response_format"):
                if k in p.extra_body:
                    raise ValueError(f"provider '{p.id}': extra_body may not set '{k}'")
        known = set(pids)
        for m in self.models:
            if m.provider not in known:
                raise ValueError(f"model '{m.id}': unknown provider '{m.provider}'")
            if self.provider(m.provider).kind == "openai" and not m.model:
                raise ValueError(f"model '{m.id}': 'model' is required for openai providers")
        for role in ("curator", "assessor"):
            ref = getattr(self.roles, role)
            if ref is not None and ref not in mids:
                raise ValueError(f"roles.{role}: unknown model '{ref}'")
        return self

    def provider(self, pid: str) -> ProviderConfig:
        return next(p for p in self.providers if p.id == pid)

    def destination(self, mid: str) -> Destination:
        return self.provider(next(m for m in self.models if m.id == mid).provider).destination

    def version_hash(self) -> str:
        """Stable id for the exact configuration a round was assigned under (no secrets)."""
        raw = json.dumps(self.model_dump(mode="json"), sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()[:12]


def permitted_models(cfg: PoolConfig, scope: str) -> list[str]:
    """Model ids a participant with this AI scope may be routed to."""
    if scope == "local":
        return [m.id for m in cfg.models if cfg.destination(m.id) == "local"]
    return [m.id for m in cfg.models]


def _apportion(models: list[ModelEntry], n: int) -> dict[str, int]:
    """Largest-remainder apportionment of n participants by weight."""
    total = sum(m.weight for m in models)
    raw = {m.id: n * m.weight / total for m in models}
    out = {k: int(v) for k, v in raw.items()}
    left = n - sum(out.values())
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[:left]:
        out[k] += 1
    return out


def _targets(models: list[ModelEntry], n: int) -> dict[str, int]:
    """Apportion by weight; a capped model's overflow is re-apportioned among the rest."""
    fixed: dict[str, int] = {}
    free = list(models)
    while free:
        share = _apportion(free, n - sum(fixed.values()))
        over = [
            m for m in free if m.max_participants is not None and share[m.id] > m.max_participants
        ]
        if not over:
            return {**fixed, **share}
        for m in over:
            fixed[m.id] = m.max_participants  # type: ignore[assignment]
        free = [m for m in free if m.id not in fixed]
    return fixed


def _has_room(m: ModelEntry, assigned: int) -> bool:
    return m.max_participants is None or assigned < m.max_participants


def balanced_assign(
    models: list[ModelEntry],
    participants: Iterable[str],
    permitted: dict[str, list[str]],
    seed: str,
    previous: dict[str, str] | None = None,
    rotate: bool = True,
) -> dict[str, str]:
    """Return participant -> model id. Participants with no permitted model are omitted."""
    rng = random.Random(seed)  # noqa: S311 - reproducible allocation, not crypto
    people = sorted(participants)
    rng.shuffle(people)
    previous = previous or {}
    by_id = {m.id: m for m in models}
    assignable = [p for p in people if permitted.get(p)]
    target = _targets(models, len(assignable))
    count = {m.id: 0 for m in models}
    tiebreak = {m.id: rng.random() for m in models}
    # Most constrained first, so local-only participants get the local seats they need.
    order = sorted(assignable, key=lambda p: len(permitted[p]))
    result: dict[str, str] = {}
    for p in order:
        options = [m for m in permitted[p] if m in by_id and _has_room(by_id[m], count[m])]
        if not options:
            continue

        def score(m: str, p: str = p) -> tuple[int, int, float, float]:
            deficit = target[m] - count[m]
            repeat = int(rotate and previous.get(p) == m)
            # under target first; then avoid repeats; then the emptiest relative to weight
            return (int(deficit > 0), -repeat, -count[m] / by_id[m].weight, tiebreak[m])

        pick = max(options, key=score)
        result[p] = pick
        count[pick] += 1
    if rotate and previous:
        _repair_repeats(result, permitted, previous)
    return result


def _repair_repeats(
    result: dict[str, str], permitted: dict[str, list[str]], previous: dict[str, str]
) -> None:
    """Swap pairs to remove repeats the greedy fill left behind. A swap keeps every model's
    count and both people's permissions, and never creates a repeat for either person."""
    people = list(result)
    changed = True
    while changed:
        changed = False
        for p in people:
            if previous.get(p) != result[p]:
                continue
            for q in people:
                mp, mq = result[p], result[q]
                if (
                    mq != mp
                    and mq in permitted[p]
                    and mp in permitted[q]
                    and previous.get(p) != mq
                    and previous.get(q) != mp
                ):
                    result[p], result[q] = mq, mp
                    changed = True
                    break


def pseudonyms(model_ids: list[str], seed: str) -> dict[str, str]:
    """Per-round neutral names, so a later reveal can say "Kestrel was model X"."""
    names = list(PSEUDONYMS)
    random.Random(seed).shuffle(names)  # noqa: S311
    return {m: f"AI {names[i % len(names)]}" for i, m in enumerate(sorted(model_ids))}
