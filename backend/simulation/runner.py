"""Simulation controller: plan, run and report a fixture scenario (CR-004 §8, §11, §12).

Deterministic fixture mode only: fake AI adapter, virtual clock, no keys, no network.
LLM-driven experiments (milestone M4) are not implemented yet and are refused explicitly.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.config import Settings
from app.domain.lesson import Lesson, load_lesson_yaml
from app.providers.base import Provider
from app.providers.fake import FakeProvider
from app.services.pool import ModelPool
from simulation.clients import ActorLog, VirtualFacilitator, VirtualParticipant
from simulation.harness import REPO, AppUnderTest
from simulation.observer import observe
from simulation.schema import PersonaCatalog, Scenario, load_catalog, load_scenario

HERE = Path(__file__).resolve().parent
CATALOG = HERE / "personas" / "catalog.yaml"
DATA_ORIGIN = "synthetic_fixture_simulation"
LIMITATIONS = [
    "Synthetic proxy only; no inference about real learning or real people.",
    "Scripted actors: they do not react to what the tutor says, so this tests orchestration, "
    "privacy, state behaviour and the shape of model replies, not learning.",
    "Answer leakage and misconception repair are string/script proxies flagged for review.",
    "Simulated timings are a virtual clock, not human cognitive load.",
]


def _code_revision() -> str:
    try:
        out = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            cwd=HERE,
            timeout=5,
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def manifest_hash(scenario_path: Path, catalog_path: Path) -> str:
    h = hashlib.sha256()
    for p in (scenario_path, catalog_path):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def find_lesson(lesson_id: str) -> Lesson:
    for path in sorted((REPO / "lessons").glob("*.y*ml")):
        lesson = load_lesson_yaml(path.read_text())
        if lesson.id == lesson_id:
            return lesson
    raise ValueError(f"lesson '{lesson_id}' not found in lessons/")


def plan(scenario: Scenario, lesson: Lesson) -> dict[str, Any]:
    """Upper-bound model calls before anything runs (§9.1 dry-run planning)."""
    n = len(scenario.cast) + int(scenario.facilitator.answers_as_participant)
    pol = lesson.policy
    node = lesson.node(lesson.start_node)
    scan = node.knowledge_scan is not None and pol.knowledge_scan_enabled
    batch = 8  # assessor batch upper bound used for planning
    calls = {
        "tutor": n * pol.max_tutor_turns,
        "assessor": math.ceil(n / batch) if scan else 0,
        "curator": 1,
    }
    return {
        "scenario_id": scenario.scenario_id,
        "mode": "fixture (fake adapter)",
        "participants": n,
        "rounds": 1,
        "max_model_calls": calls,
        "max_total_calls": sum(calls.values()),
        "estimated_cost_usd": 0.0,
        "network": False,
        "note": "Fixture mode makes no paid calls. LLM-driven experiments are not implemented.",
    }


def real_provider() -> Provider:
    """The configured OpenAI-compatible model (EI_* env), as the system under test."""
    settings = Settings()
    if settings.provider != "openai":
        raise ValueError("set EI_PROVIDER=openai, EI_AI_BASE_URL and EI_TUTOR/CURATOR_MODEL")
    pool = ModelPool.load(settings)
    assert pool is not None and pool.legacy
    return pool.get("default")


async def run_scenario(
    scenario_path: Path,
    out_dir: Path | None = None,
    catalog_path: Path = CATALOG,
    scenario: Scenario | None = None,
    provider: Provider | None = None,
) -> dict[str, Any]:
    scenario = scenario or load_scenario(scenario_path)
    catalog: PersonaCatalog = load_catalog(catalog_path)
    known = catalog.by_id()
    for m in scenario.cast:
        if m.persona not in known:
            raise ValueError(f"unknown persona '{m.persona}'")
    mhash = manifest_hash(scenario_path, catalog_path)
    run_id = f"sim_{scenario.scenario_id}_s{scenario.seed}_{mhash[:8]}"
    rng = random.Random(scenario.seed)  # noqa: S311 - reproducible scheduling, not crypto
    log = ActorLog()

    with tempfile.TemporaryDirectory(prefix="ei-sim-") as tmp:
        app = AppUnderTest(Path(tmp) / "sim.db", provider or FakeProvider(latency=0))
        try:
            report = await _drive(app, scenario, catalog, rng, log, run_id, mhash)
        finally:
            await app.aclose()
        calls, attempts = app.recorder.calls, app.recorder.attempts
    report["model_calls"] = {
        "calls": len(calls),
        "failed_calls": sum("error" in c for c in calls),
        "raw_attempts": len(attempts),
        "rejected_attempts": sum(a["status"] != "ok" for a in attempts),
    }

    if out_dir is not None:
        out = out_dir / run_id
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(report, indent=2))
        (out / "report.md").write_text(render_markdown(report))
        with (out / "transcript.jsonl").open("w") as f:
            for e in log.entries:
                f.write(json.dumps(asdict(e)) + "\n")
        # Synthetic run: keep every model question and answer, including rejected replies.
        for name, rows in (("model_calls.jsonl", calls), ("model_attempts.jsonl", attempts)):
            with (out / name).open("w") as f:
                for row in rows:
                    f.write(json.dumps(row) + "\n")
        report["output_dir"] = str(out)
    return report


async def _drive(
    app: AppUnderTest,
    scenario: Scenario,
    catalog: PersonaCatalog,
    rng: random.Random,
    log: ActorLog,
    run_id: str,
    mhash: str,
) -> dict[str, Any]:
    c = app.client
    lessons = (await c.get("/api/lessons")).json()
    key = next(x["key"] for x in lessons if x["id"] == scenario.lesson_id)
    r = await c.post("/api/rooms", json={"lesson_key": key})
    r.raise_for_status()
    room = r.json()
    known = catalog.by_id()

    actors: dict[str, int] = {}
    aliases: dict[str, str] = {}
    clients: list[VirtualParticipant] = []
    for i, member in enumerate(scenario.cast):
        name = f"V{i + 1:02d}"  # neutral alias: persona ids never reach the app
        consent = known[member.persona].consent
        j = await c.post(
            "/api/join",
            json={
                "code": room["code"],
                "alias": name,
                "ai_consent": consent.ai,
                "share_consent": consent.share,
                "aggregate_consent": consent.aggregate,
            },
        )
        j.raise_for_status()
        actors[name] = i
        aliases[name] = name
        clients.append(
            VirtualParticipant(name, c, room["room_id"], j.json()["token"], member.script, log)
        )

    fac = VirtualFacilitator(c, room, log)
    step = 0
    await fac.command(step, "start", required=False)
    if scenario.facilitator.answers_as_participant and scenario.facilitator.script:
        tok = await fac.join_as_participant()
        actors["facilitator"] = -1
        aliases["Facilitator"] = "facilitator"
        clients.append(
            VirtualParticipant(
                "facilitator", c, room["room_id"], tok["token"], scenario.facilitator.script, log
            )
        )
    await fac.command(step, "launch", required=True)

    status, last_phase, since = "incomplete", None, 0
    for step in range(1, scenario.max_steps + 1):
        order = clients[:]
        rng.shuffle(order)
        for vp in order:
            await vp.step(step)
        await app.tick(scenario.step_seconds)
        phase = (await fac.snapshot())["room"]["phase"]
        if phase != last_phase:
            last_phase, since = phase, step
        if phase == "DISCUSSION_READY":
            await fac.command(step, "advance", required=True)  # start the discussion
            status = "completed"
            break
        if step - since >= 40:  # 10 virtual minutes stuck: a person would press advance
            await fac.command(step, "advance", required=True)
            since = step
    await fac.command(step, "end", required=False)
    await app.engine.wait_idle()

    ob = observe(
        engine=app.engine,
        room_id=room["room_id"],
        scenario=scenario,
        catalog=catalog,
        actors=actors,
        aliases=aliases,
        log=log,
        recorder=app.recorder,
        required_commands=fac.required,
        rounds=1,
    )
    if ob.hard_failures:
        status = "failed"
    return {
        "run_id": run_id,
        "data_origin": DATA_ORIGIN,
        "scenario_id": scenario.scenario_id,
        "scenario_version": scenario.version,
        "split": scenario.split,
        "persona_catalog_version": catalog.catalog_version,
        "manifest_hash": mhash,
        "code_revision": _code_revision(),
        "seed": scenario.seed,
        "status": status,
        "system_under_test": _sut(app),
        "participants": len(clients),
        "rounds": 1,
        "virtual_seconds": step * scenario.step_seconds,
        "phases": ob.phases,
        "dispositions": ob.dispositions,
        "revised_dispositions": ob.revised_dispositions,
        "scaffold_levels": ob.scaffold_levels,
        "strategies": ob.strategies,
        "slides": ob.slides,
        "metrics": ob.metrics,
        "findings": [asdict(f) for f in ob.findings],
        "persona_fidelity_failures": ob.persona_fidelity_failures,
        "hard_failures": ob.hard_failures,
        "usage": ob.usage,
        "limitations": LIMITATIONS,
    }


def _sut(app: AppUnderTest) -> dict[str, Any]:
    inner = app.recorder.inner
    if inner.name == "fake":
        return {"provider": "fake", "model": "deterministic fake adapter"}
    return {
        "provider": inner.name,
        "tutor_model": getattr(inner, "tutor_model", None),
        "curator_model": getattr(inner, "curator_model", None),
        "endpoint": "configured OpenAI-compatible endpoint",
    }


def render_markdown(r: dict[str, Any]) -> str:
    def metric_line(m: dict[str, Any]) -> str:
        if "denominator" in m:
            return f"| {m['id']} | {m['numerator']}/{m['denominator']} |"
        if "value" in m:
            return f"| {m['id']} | {m['value']:g} (limit {m['limit']}) |"
        return f"| {m['id']} | {m.get('count')} |"

    lines = [
        f"# Simulation report: {r['run_id']}",
        "",
        f"**Data origin:** {r['data_origin']}. Synthetic participants, not people.",
        "",
        f"- Scenario: `{r['scenario_id']}` v{r['scenario_version']} ({r['split']}), "
        f"seed {r['seed']}, manifest `{r['manifest_hash']}`, code `{r['code_revision']}`",
        f"- System under test: {r.get('system_under_test')}",
        f"- Status: **{r['status']}** with {r['participants']} participants, "
        f"{r['virtual_seconds']:g} virtual seconds",
        f"- Phases: {' → '.join(r['phases'])}",
        f"- Dispositions: {r['dispositions']}; revisions: {r['revised_dispositions']}",
        f"- Tutor ladder levels: {r['scaffold_levels']}; strategies: {r['strategies']}",
        f"- Slides: {', '.join(s['type'] for s in r['slides'] if s['status'] == 'deck')}",
        "",
        "## Hard failures",
        "",
    ]
    lines += [f"- **{h['kind']}**: {h['detail']}" for h in r["hard_failures"]] or ["None."]
    lines += ["", "## Metrics", "", "| Metric | Value |", "|---|---|"]
    lines += [metric_line(m) for m in r["metrics"]]
    lines += ["", "## Findings", ""]
    lines += [
        f"- `{f['id']}` {f['kind']} ({f['assessment']})"
        f"{' · ' + f['actor'] if f['actor'] else ''}"
        f"{' · ' + ', '.join(f['artifact_ids']) if f['artifact_ids'] else ''}: {f['rationale']}"
        for f in r["findings"]
    ] or ["None."]
    mc = r.get("model_calls", {})
    lines += [
        "",
        "## Model usage",
        "",
        f"- {mc.get('calls')} calls, {mc.get('failed_calls')} failed; "
        f"{mc.get('raw_attempts')} raw attempts logged, {mc.get('rejected_attempts')} rejected "
        "(see model_calls.jsonl and model_attempts.jsonl)",
    ]
    lines += [f"- {role}: {u}" for role, u in r["usage"].items()] or ["None."]
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in r["limitations"]]
    return "\n".join(lines) + "\n"
