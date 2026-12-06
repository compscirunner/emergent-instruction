"""Virtual participants and facilitator (CR-004 §8.1, §8.3).

They use only the public HTTP API with their own bearer tokens: the same commands, phase
guards and role-filtered snapshots as a browser. They never read the database and never see
the scenario's reference data. Every request and every snapshot they saw is logged so the
observer can check what was visible to whom.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from simulation.schema import ActorScript


@dataclass
class LogEntry:
    step: int
    actor: str
    phase: str
    action: str
    status: int
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class ActorLog:
    entries: list[LogEntry] = field(default_factory=list)
    # (actor, phase, raw snapshot JSON) for every snapshot read during THINK
    think_views: list[tuple[str, str]] = field(default_factory=list)
    # every text an actor typed, for persona fidelity checks
    said: list[tuple[str, str]] = field(default_factory=list)


class VirtualParticipant:
    def __init__(
        self,
        name: str,
        client: httpx.AsyncClient,
        room_id: str,
        token: str,
        script: ActorScript,
        log: ActorLog,
    ) -> None:
        self.name = name
        self.c = client
        self.room_id = room_id
        self.h = {"Authorization": f"Bearer {token}"}
        self.script = script
        self.log = log
        self.opened: set[str] = set()
        self.next_step: dict[str, int] = {}
        self.dialogue_requests = 0

    async def snapshot(self) -> dict[str, Any]:
        r = await self.c.get(f"/api/rooms/{self.room_id}/snapshot", headers=self.h)
        r.raise_for_status()
        return r.json()

    def _record(self, step: int, phase: str, action: str, r: httpx.Response, **detail) -> None:
        self.log.entries.append(LogEntry(step, self.name, phase, action, r.status_code, detail))

    async def _act(self, step: int, phase: str, action: str, rid: str, **body: Any) -> None:
        r = await self.c.post(
            f"/api/rooms/{self.room_id}/me/act/{action}",
            json={"round_id": rid, **body},
            headers=self.h,
        )
        if body.get("text"):
            self.log.said.append((self.name, body["text"]))
        self._record(step, phase, action, r, disposition=body.get("disposition"))

    async def _talk(self, step: int, phase: str, rid: str, text: str, move: str | None) -> None:
        self.dialogue_requests += 1
        req = f"{self.name}-{rid}-{self.dialogue_requests:03d}"
        body: dict[str, Any] = {"round_id": rid, "request_id": req, "message": text}
        if move:
            body["move"] = move
        r = await self.c.post(f"/api/rooms/{self.room_id}/me/dialogue", json=body, headers=self.h)
        if text:
            self.log.said.append((self.name, text))
        self._record(step, phase, "dialogue", r, move=move, opening=not text and not move)

    async def step(self, step: int) -> None:
        """One action per tick, like a person working at their own pace."""
        s = await self.snapshot()
        phase, rnd = s["room"]["phase"], s.get("round")
        if phase == "THINK":
            self.log.think_views.append((self.name, json.dumps(s)))
        if not rnd or not rnd["eligible"]:
            return
        rid = rnd["id"]
        sc = self.script
        if phase == "THINK" and rnd["initial"]["status"] == "draft":
            if sc.initial is None:
                return  # writes nothing; never submits
            body: dict[str, Any] = {"disposition": sc.initial.disposition}
            if sc.initial.text:
                body["text"] = sc.initial.text
            await self._act(step, phase, "submit_initial", rid, **body)
        elif phase == "DIALOGUE" and not rnd["dialogue_done"]:
            if not rnd["tutor_available"]:
                await self._act(step, phase, "done", rid)
            elif rid not in self.opened:
                self.opened.add(rid)
                await self._talk(step, phase, rid, "", None)
            elif self.next_step.get(rid, 0) < len(sc.dialogue) and rnd["tutor_turns_left"] > 0:
                d = sc.dialogue[self.next_step.get(rid, 0)]
                self.next_step[rid] = self.next_step.get(rid, 0) + 1
                await self._talk(step, phase, rid, d.text, d.move)
            else:
                await self._act(step, phase, "done", rid)
        elif phase == "REVISE" and rnd["revised"]["status"] == "draft":
            rv = sc.revised
            if rv is None:
                await self._act(step, phase, "abstain_revised", rid)
            elif rv.action == "unchanged_revised" and rnd["initial"]["status"] != "submitted":
                await self._act(step, phase, "abstain_revised", rid)  # nothing to keep
            else:
                await self._act(step, phase, rv.action, rid, text=rv.text)


class VirtualFacilitator:
    """Presenter client. Counts commands: required ones are the facilitator-attention metric."""

    def __init__(self, client: httpx.AsyncClient, room: dict[str, str], log: ActorLog) -> None:
        self.c = client
        self.room = room
        self.h = {"Authorization": f"Bearer {room['instructor_token']}"}
        self.log = log
        self.required: list[str] = []
        self.setup: list[str] = []
        self.n = 0

    async def snapshot(self) -> dict[str, Any]:
        r = await self.c.get(f"/api/rooms/{self.room['room_id']}/snapshot", headers=self.h)
        r.raise_for_status()
        return r.json()

    async def command(self, step: int, ctype: str, *, required: bool) -> int:
        self.n += 1
        r = await self.c.post(
            f"/api/rooms/{self.room['room_id']}/commands",
            json={"type": ctype, "idempotency_key": f"fac-{self.n:04d}"},
            headers=self.h,
        )
        (self.required if required else self.setup).append(ctype)
        phase = (await self.snapshot())["room"]["phase"]
        self.log.entries.append(LogEntry(step, "facilitator", phase, ctype, r.status_code))
        return r.status_code

    async def join_as_participant(self) -> dict[str, str]:
        r = await self.c.post(
            f"/api/rooms/{self.room['room_id']}/facilitator/participant", headers=self.h
        )
        r.raise_for_status()
        return r.json()
