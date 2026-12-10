#!/usr/bin/env python3
"""Simulated classroom: N students (and optionally an instructor) against a running server.

Join an existing room (you drive the presenter view in a browser):
    uv run --project backend python scripts/simulate.py --code ABC234 --students 12

Fully headless round with an automated instructor (load / smoke test):
    uv run --project backend python scripts/simulate.py --drive --students 50

Students poll their own snapshot, answer during THINK, talk to the tutor during
DIALOGUE, revise, and then wait. Uses only the public HTTP API.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import random
import statistics
import time
import uuid

import httpx

ANSWERS = [
    "Equal motor commands should always make it drive straight.",
    "Wheel encoders could measure how far each wheel turned and compare them.",
    "It can't know unless it has a sensor. Maybe a camera watching a line?",
    "Use a gyroscope to measure rotation and correct the heading.",
    "If one wheel slips the robot drifts, so it needs feedback from the ground.",
    "Measure the actual position, compare to the target, adjust the motors.",
    "Count wheel rotations. But what if the wheel spins in place?",
    "I think it just goes straight if the motors are identical.",
]
REPLIES = [
    "Because the motors are never exactly identical.",
    "I would measure the distance each wheel travels and compare.",
    "If the floor is slippery the encoders would lie, so maybe a camera?",
    "I'm not sure, maybe test it on carpet versus tile.",
]


class Student:
    def __init__(self, c: httpx.AsyncClient, code: str, n: int, rng: random.Random) -> None:
        self.c, self.code, self.n, self.rng = c, code, n, rng
        self.latencies: list[float] = []
        self.done_rounds: set[str] = set()

    async def run(self, stop: asyncio.Event) -> None:
        r = await self.c.post(
            "/api/join",
            json={
                "code": self.code,
                "alias": f"Sim{self.n:02d}",
                "ai_consent": self.rng.random() > 0.1,
                "share_consent": self.rng.random() > 0.1,
            },
        )
        r.raise_for_status()
        j = r.json()
        self.room, self.h = j["room_id"], {"Authorization": f"Bearer {j['token']}"}
        await asyncio.sleep(self.rng.uniform(0, 1))
        while not stop.is_set():
            s = (await self.c.get(f"/api/rooms/{self.room}/snapshot", headers=self.h)).json()
            phase, rnd = s["room"]["phase"], s.get("round")
            if phase == "ENDED":
                return
            if rnd and rnd["eligible"]:
                await self.step(phase, rnd)
            await asyncio.sleep(self.rng.uniform(0.8, 1.6))

    async def act(self, action: str, rid: str, text: str = "") -> None:
        await self.c.post(
            f"/api/rooms/{self.room}/me/act/{action}",
            json={"round_id": rid, "text": text},
            headers=self.h,
        )

    async def talk(self, rid: str, msg: str, req: str | None = None) -> None:
        t = time.perf_counter()
        await self.c.post(
            f"/api/rooms/{self.room}/me/dialogue",
            json={"round_id": rid, "request_id": req or uuid.uuid4().hex, "message": msg},
            headers=self.h,
        )
        self.latencies.append(time.perf_counter() - t)

    async def step(self, phase: str, rnd: dict) -> None:
        rid = rnd["id"]
        if phase == "THINK" and rnd["initial"]["status"] == "draft":
            await asyncio.sleep(self.rng.uniform(1, 4))
            if self.rng.random() < 0.08:
                await self.act("abstain_initial", rid)
            else:
                await self.act("submit_initial", rid, self.rng.choice(ANSWERS))
        elif phase == "DIALOGUE" and not rnd["dialogue_done"]:
            if rnd["tutor_available"]:
                if not rnd["dialogue"]:
                    await self.talk(rid, "", f"open-{rid}")
                    return
                if rnd["tutor_turns_left"] > 3:
                    await asyncio.sleep(self.rng.uniform(1, 3))
                    await self.talk(rid, self.rng.choice(REPLIES))
                    return
            await self.act("done", rid)
        elif phase == "REVISE" and rnd["revised"]["status"] == "draft":
            await asyncio.sleep(self.rng.uniform(1, 3))
            roll = self.rng.random()
            if roll < 0.5:
                await self.act(
                    "submit_revised", rid,
                    "Equal commands are not enough: measure the result and correct for it.",
                )
            elif roll < 0.9 and rnd["initial"]["status"] == "submitted":
                await self.act("unchanged_revised", rid)
            else:
                await self.act("abstain_revised", rid)


async def drive(c: httpx.AsyncClient, students: int, seed: int) -> None:
    lessons = (await c.get("/api/lessons")).json()
    # A server with EI_INSTRUCTOR_KEY set needs it to create rooms; read it from the
    # environment, not the command line, so it stays out of shell history and `ps`.
    body = {"lesson_key": lessons[0]["key"], "instructor_key": os.environ.get("EI_INSTRUCTOR_KEY")}
    resp = await c.post("/api/rooms", json=body)
    if resp.status_code >= 400:
        raise SystemExit(f"Could not create a room: HTTP {resp.status_code} {resp.text[:200]}")
    room = resp.json()
    h = {"Authorization": f"Bearer {room['instructor_token']}"}
    print(f"room {room['code']}  presenter token issued; projection key issued")

    async def cmd(t: str, **args: object) -> None:
        r = await c.post(
            f"/api/rooms/{room['room_id']}/commands", json={"type": t, "args": args}, headers=h
        )
        r.raise_for_status()

    async def phase() -> dict:
        return (await c.get(f"/api/rooms/{room['room_id']}/snapshot", headers=h)).json()

    stop = asyncio.Event()
    sims = [Student(c, room["code"], i, random.Random(seed + i)) for i in range(students)]
    tasks = [asyncio.create_task(s.run(stop)) for s in sims]
    await asyncio.sleep(2)
    await cmd("start")
    await cmd("launch")
    t0 = time.perf_counter()
    last = None
    while True:
        s = await phase()
        p = s["room"]["phase"]
        if p != last:
            prog = s["progress"]
            print(f"{time.perf_counter() - t0:6.1f}s  {p:<17} {prog}")
            last = p
        if p == "DISCUSSION_READY":
            break
        await asyncio.sleep(0.5)
    k = s.get("knowledge")
    if k:
        cov = k.get("coverage") or {}
        print(
            f"knowledge scan: {k['status']}  assessed {k.get('assessed', 0)}"
            f"/{k['counts'].get('submitted')}  coverage {cov.get('demonstrated')}/{cov.get('total')}"
            f"  typical: {k.get('typical_band')}"
        )
        for b in k["bands"]:
            print(f"   {b['label']:<26} {'#' * b['count']}")
    print("discussion slides:")
    for cand in s["candidates"]:
        print("   -", cand["content"]["type"], "|", cand["content"]["title"])
    await cmd("advance")
    await cmd("end")
    stop.set()
    await asyncio.gather(*tasks, return_exceptions=True)
    lat = [x for sim in sims for x in sim.latencies]
    if lat:
        print(
            f"tutor calls: {len(lat)}  median {statistics.median(lat) * 1000:.0f} ms  "
            f"max {max(lat) * 1000:.0f} ms"
        )


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--code", help="join an existing room")
    ap.add_argument("--students", type=int, default=8)
    ap.add_argument("--drive", action="store_true", help="also act as the instructor")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    limits = httpx.Limits(max_connections=200)
    async with httpx.AsyncClient(base_url=a.base, timeout=60, limits=limits) as c:
        if a.drive:
            await drive(c, a.students, a.seed)
        elif a.code:
            stop = asyncio.Event()
            sims = [Student(c, a.code.upper(), i, random.Random(a.seed + i)) for i in range(a.students)]
            print(f"{a.students} simulated students joining {a.code.upper()} (Ctrl+C to stop)")
            await asyncio.gather(*(s.run(stop) for s in sims))
        else:
            ap.error("give --code or --drive")


if __name__ == "__main__":
    asyncio.run(main())
