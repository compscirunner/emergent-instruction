"""CLI: ``python -m simulation plan|run|report`` (CR-004 §12).

    uv run python -m simulation plan simulation/scenarios/development/robotics-mixed-v1.yaml
    uv run python -m simulation run  simulation/scenarios/development/robotics-mixed-v1.yaml
    uv run python -m simulation report sim-runs/<run_id>/report.json
    uv run python -m simulation evalmodel --base-url http://127.0.0.1:8081/v1 --model m \
        --label qwen4-35b-q5 --no-thinking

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
    ev = sub.add_parser("evalmodel", help="tutor/assessor/curator/load battery on one model")
    ev.add_argument("--base-url", required=True)
    ev.add_argument("--model", required=True)
    ev.add_argument("--label", required=True)
    ev.add_argument("--out", type=Path, default=Path("sim-runs/model-eval"))
    ev.add_argument("--reps", type=int, default=3, help="repeats per tutor case/curator run")
    ev.add_argument("--load", type=int, default=24, help="simultaneous tutor requests")
    ev.add_argument("--parts", default="tutor,assessor,curator,load,scenario")
    ev.add_argument(
        "--no-thinking", action="store_true", help="chat_template enable_thinking=false"
    )
    cmp_ = sub.add_parser("evalreport", help="compare evalmodel results across models")
    cmp_.add_argument("root", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "evalreport":
        from simulation.model_eval import compare

        print(compare(a.root))
        return 0
    if a.cmd == "evalmodel":
        from simulation.model_eval import Evaluator

        extra = {"chat_template_kwargs": {"enable_thinking": False}} if a.no_thinking else {}
        ev_ = Evaluator(a.base_url, a.model, a.label, extra, a.out / a.label)
        res = asyncio.run(ev_.run(a.reps, a.load, a.parts.split(",")))
        print(json.dumps(res, indent=1))
        return 0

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
