"""In-process WebSocket fan-out. Events are notifications only; clients fetch
role-filtered snapshots over REST. Horizontal scaling would need a shared bus."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from starlette.websockets import WebSocket

log = logging.getLogger(__name__)


@dataclass(eq=False)
class Conn:
    ws: WebSocket
    role: str
    participant_id: str | None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class Hub:
    def __init__(self) -> None:
        self.rooms: dict[str, set[Conn]] = defaultdict(set)

    def add(self, room_id: str, conn: Conn) -> None:
        self.rooms[room_id].add(conn)

    def remove(self, room_id: str, conn: Conn) -> None:
        self.rooms[room_id].discard(conn)
        if not self.rooms[room_id]:
            self.rooms.pop(room_id, None)

    def count(self, room_id: str, role: str | None = None) -> int:
        return sum(1 for c in self.rooms.get(room_id, ()) if role is None or c.role == role)

    async def publish(
        self,
        room_id: str,
        event: dict[str, Any],
        roles: set[str] | None = None,
        participant_id: str | None = None,
    ) -> None:
        targets = [
            c
            for c in list(self.rooms.get(room_id, ()))
            if (roles is None or c.role in roles)
            and (participant_id is None or c.participant_id == participant_id)
        ]
        await asyncio.gather(*(self._send(room_id, c, event) for c in targets))

    async def _send(self, room_id: str, conn: Conn, event: dict[str, Any]) -> None:
        try:
            async with conn.lock:
                await asyncio.wait_for(conn.ws.send_json(event), timeout=5)
        except Exception:  # noqa: BLE001 - a dead socket must never break a broadcast
            log.debug("dropping websocket in room %s", room_id)
            self.remove(room_id, conn)

    async def close_room(self, room_id: str) -> None:
        for c in list(self.rooms.get(room_id, ())):
            with contextlib.suppress(Exception):
                await c.ws.close(code=4000)
        self.rooms.pop(room_id, None)
