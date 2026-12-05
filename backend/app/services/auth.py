"""Opaque bearer tokens. Only SHA-256 hashes are stored. Join codes are discovery only."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Participant, Room

Role = Literal["instructor", "participant", "projection"]
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_id() -> str:
    return secrets.token_hex(12)


def new_code(length: int = 6) -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Principal:
    role: Role
    room_id: str
    participant_id: str | None = None


def resolve(s: Session, room_id: str, token: str | None) -> Principal | None:
    if not token:
        return None
    h = hash_token(token)
    room = s.get(Room, room_id)
    if room is None:
        return None
    if hmac.compare_digest(room.instructor_token_hash, h):
        return Principal("instructor", room_id)
    if hmac.compare_digest(room.projection_token_hash, h):
        return Principal("projection", room_id)
    p = s.scalar(
        select(Participant).where(Participant.room_id == room_id, Participant.token_hash == h)
    )
    if p is not None and not p.withdrawn:
        return Principal("participant", room_id, p.id)
    return None


class RateLimiter:
    """In-memory sliding-window limiter (single worker MVP)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True
