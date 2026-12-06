"""CLI: ``python -m simulation plan|run|report`` (CR-004 §12).

    uv run python -m simulation plan simulation/scenarios/development/robotics-mixed-v1.yaml
    uv run python -m simulation run  simulation/scenarios/development/robotics-mixed-v1.yaml
    uv run python -m simulation report sim-runs/<run_id>/report.json

Fixture mode only (fake adapter, no keys, no network). Exit status 1 if the run failed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from simulation.runner import find_lesson, plan, real_provider, render_markdown, run_scenario
from simulation.schema import load_scenario


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m simulation",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="upper-bound model calls; runs nothing")
    p.add_argument("scenario", type=Path)
    r = sub.add_parser("run", help="run a fixture scenario against the real app in-process")
    r.add_argument("scenario", type=Path)
    r.add_argument("--out", type=Path, default=Path("sim-runs"))
    r.add_argument(
        "--provider",
        choices=["fake", "openai"],
        default="fake",
        help="AI under test: fake (default, offline) or openai (EI_* env: base URL, models)",
    )
    r.add_argument("--live", action="store_true", help="LLM-driven actors (not implemented)")
    rep = sub.add_parser("report", help="render report.md from a report.json")
    rep.add_argument("report", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "plan":
        sc = load_scenario(a.scenario)
        print(json.dumps(plan(sc, find_lesson(sc.lesson_id)), indent=2))
        return 0
    if a.cmd == "report":
        print(render_markdown(json.loads(a.report.read_text())))
        return 0
    if a.live:
        print(
            "LLM-driven experiments (CR-004 M4) are not implemented; fixture mode only.",
            file=sys.stderr,
        )
        return 2
    provider = real_provider() if a.provider == "openai" else None
    report = asyncio.run(run_scenario(a.scenario, a.out, provider=provider))
    print(render_markdown(report))
    print(f"written to {report['output_dir']}")
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
