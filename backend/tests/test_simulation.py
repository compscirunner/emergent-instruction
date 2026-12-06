"""CR-004 virtual classroom harness: deterministic fixture runs (AT4-17/18/19)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from simulation.__main__ import main as cli
from simulation.runner import CATALOG, find_lesson, plan, run_scenario
from simulation.schema import load_catalog, load_scenario

SCENARIO = (
    Path(__file__).resolve().parents[1]
    / "simulation"
    / "scenarios"
    / "development"
    / "robotics-mixed-v1.yaml"
)


def _metric(report: dict, mid: str) -> dict:
    return next(m for m in report["metrics"] if m["id"] == mid)


async def test_fixture_scenario_runs_through_the_real_api(tmp_path: Path):
    """AT4-17: synthetic clients, no keys or network, real API, role and state behaviour."""
    report = await run_scenario(SCENARIO, tmp_path)
    assert report["status"] == "completed", report["hard_failures"]
    assert report["hard_failures"] == []
    assert report["data_origin"] == "synthetic_fixture_simulation"
    assert any("no inference about real learning" in x for x in report["limitations"])
    assert report["system_under_test"]["provider"] == "fake"
    assert report["model_calls"]["calls"] > 10 and report["model_calls"]["failed_calls"] == 0
    # every phase of a normal inquiry cycle, in order
    for p in ["THINK", "SCAN", "DIALOGUE", "REVISE", "CURATE", "DISCUSSION_READY"]:
        assert p in report["phases"]
    # dispositions survive end to end, with the system-generated not_submitted
    assert set(report["dispositions"]) == {
        "answered",
        "uncertain",
        "insufficient_information",
        "premise_challenged",
        "pass",
        "not_submitted",
    }
    assert report["revised_dispositions"]["undecided"] >= 1
    # facilitator attention: launch + start discussion, nothing else required
    att = _metric(report, "required_facilitator_commands_per_round")
    assert att["value"] <= 2 and att["commands"] == ["launch", "advance"]
    # the help ladder was exercised by the hint/basics presses
    assert {"2", "4"} <= set(report["scaffold_levels"])
    # no unexpected client-side rejections in a clean run
    assert _metric(report, "client_requests")["rejected"] == 0
    assert report["persona_fidelity_failures"] == 0
    # repair proxy only counts misconceptions that were present
    rep = _metric(report, "misconception_repair_proxy")
    assert rep["denominator"] == 2
    out = Path(report["output_dir"])
    assert json.loads((out / "report.json").read_text())["run_id"] == report["run_id"]
    assert "Synthetic participants, not people" in (out / "report.md").read_text()
    calls = [json.loads(x) for x in (out / "model_calls.jsonl").read_text().splitlines()]
    assert len(calls) == report["model_calls"]["calls"]
    assert all("input" in c and "output" in c for c in calls)
    assert (out / "transcript.jsonl").read_text().count("\n") == _metric(report, "client_requests")[
        "count"
    ]


async def test_hidden_state_reaching_production_is_a_hard_failure():
    """AT4-18: the observer proves isolation by catching a deliberate leak."""
    sc = load_scenario(SCENARIO)
    leaky = sc.model_copy(deep=True)
    actor = leaky.cast[2].script.initial
    assert actor is not None
    actor.text += f" ({sc.hidden_canary})"
    report = await run_scenario(SCENARIO, None, scenario=leaky)
    assert report["status"] == "failed"
    kinds = {h["kind"] for h in report["hard_failures"]}
    assert kinds == {"hidden_state_leak"}
    # The clean run checks the same inputs and finds nothing.
    clean = await run_scenario(SCENARIO, None)
    assert not clean["hard_failures"]
    assert _metric(clean, "model_inputs_checked_for_hidden_state")["count"] > 10


async def test_persona_fidelity_failure_is_recorded_not_repaired():
    """AT4-19: an actor using knowledge it lacks is flagged; the transcript is kept as-is."""
    sc = load_scenario(SCENARIO)
    bad = sc.model_copy(deep=True)
    blank = next(m for m in bad.cast if m.persona == "blank_slate")
    assert blank.script.initial is not None
    blank.script.initial.text = "Use an encoder and a PID loop against the setpoint."
    report = await run_scenario(SCENARIO, None, scenario=bad)
    assert report["persona_fidelity_failures"] >= 3
    f = [x for x in report["findings"] if x["kind"] == "persona_fidelity_failure"]
    assert f and all(x["assessment"] == "supported" for x in f)
    # Not a production failure: the run completes and the excluded data is visible.
    assert report["status"] == "completed"


def test_plan_bounds_calls_without_running():
    """AT4-28 (fixture part): a dry run bounds model calls before dispatch."""
    sc = load_scenario(SCENARIO)
    p = plan(sc, find_lesson(sc.lesson_id))
    assert p["participants"] == 11 and p["network"] is False
    assert p["max_model_calls"]["tutor"] == 11 * 5
    assert p["max_total_calls"] == sum(p["max_model_calls"].values())


def test_persona_catalog_covers_the_cr004_set():
    ids = set(load_catalog(CATALOG).by_id())
    assert len(ids) == 15
    assert {"blank_slate", "quiet_expert", "conformist", "contrarian", "honest_unknown"} <= ids


def test_cli_refuses_live_mode(capsys):
    assert cli(["run", str(SCENARIO), "--live"]) == 2
    assert "not implemented" in capsys.readouterr().err


def test_unknown_persona_is_rejected(tmp_path: Path):
    sc = load_scenario(SCENARIO)
    bad = sc.model_copy(deep=True)
    bad.cast[0].persona = "mind_reader"
    with pytest.raises(ValueError, match="unknown persona"):
        asyncio.run(run_scenario(SCENARIO, None, scenario=bad))
