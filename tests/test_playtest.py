"""P3 contracts: headless execution, replay, deterministic input and assertions."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest
from examples.collect_gems import scripts  # registered trusted scripts
from pyscene.playtest import PlaytestScenario, run_scenario, ReplayMismatch
from pyscene.playtest.cli import main as cli_main

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "examples/collect_gems/project.pyscene.json"
SCENARIO = ROOT / "examples/collect_gems/playtest.json"
PLAYER = "node_2f74515012c65b09af3762bb84c8bb11"


def sample() -> dict:
    return json.loads(SCENARIO.read_text(encoding="utf-8"))


def test_headless_run_no_graphics_import_and_properties():
    prior = "pygame" in sys.modules
    result = run_scenario(MANIFEST, PlaytestScenario.from_path(SCENARIO))
    assert result.passed
    assert len(result.trace["frames"]) == 60
    assert all(a["passed"] for a in result.assertions)
    assert ("pygame" in sys.modules) == prior
    node = next(x for x in result.final_scene["children"] if x["node_id"] == PLAYER)
    assert abs(node["properties"]["x"] - 600) < 0.001


def test_two_runs_bitwise_equal_state_trace():
    scenario = PlaytestScenario.from_path(SCENARIO)
    a = run_scenario(MANIFEST, scenario)
    b = run_scenario(MANIFEST, scenario)
    assert a.trace == b.trace
    assert a.final_scene == b.final_scene


def test_replay_same_trace_passes():
    scenario = PlaytestScenario.from_path(SCENARIO)
    original = run_scenario(MANIFEST, scenario)
    replayed = run_scenario(MANIFEST, scenario, reference_trace=original.trace)
    assert replayed.passed
    assert replayed.trace == original.trace


def test_replay_detects_trace_tampering_at_exact_tick():
    scenario = PlaytestScenario.from_path(SCENARIO)
    trace = deepcopy(run_scenario(MANIFEST, scenario).trace)
    trace["frames"][17]["digest"] = "f" * 64
    with pytest.raises(ReplayMismatch, match="tick 17"):
        run_scenario(MANIFEST, scenario, reference_trace=trace)


def test_replay_rejects_malformed_frames_or_final_digest():
    scenario = PlaytestScenario.from_path(SCENARIO)
    trace = deepcopy(run_scenario(MANIFEST, scenario).trace)
    trace["frames"].pop()
    with pytest.raises(ReplayMismatch, match="exactly"):
        run_scenario(MANIFEST, scenario, reference_trace=trace)
    trace = deepcopy(run_scenario(MANIFEST, scenario).trace)
    trace["final_digest"] = "a" * 64
    with pytest.raises(ReplayMismatch, match="final digest"):
        run_scenario(MANIFEST, scenario, reference_trace=trace)


def test_scenario_provenance_is_checked():
    scenario = PlaytestScenario.from_path(SCENARIO)
    trace = run_scenario(MANIFEST, scenario).trace
    changed = sample()
    changed["events"] = [{"tick": 0, "action": "press", "key": "left"}]
    with pytest.raises(ReplayMismatch, match="Scenario fingerprint"):
        run_scenario(MANIFEST, PlaytestScenario.parse(changed), reference_trace=trace)


def test_failed_assertion_is_structured_without_writing_scene(tmp_path):
    doc = sample()
    doc["assertions"][0]["expected"] = 900
    scene_before = (ROOT / "examples/collect_gems/scene.json").read_bytes()
    result = run_scenario(MANIFEST, PlaytestScenario.parse(doc))
    assert not result.passed
    assert result.assertions[0]["actual"] != 900
    assert (ROOT / "examples/collect_gems/scene.json").read_bytes() == scene_before


def test_early_and_late_input_actions_change_state():
    doc = sample()
    doc["events"] = [
        {"tick": 0, "action": "press", "key": "right"},
        {"tick": 30, "action": "release", "key": "right"},
    ]
    doc["assertions"][0]["expected"] = 490
    assert run_scenario(MANIFEST, PlaytestScenario.parse(doc)).passed


@pytest.mark.parametrize("transform", [
    lambda d: d.update(ticks=0),
    lambda d: d.update(ticks=True),
    lambda d: d.update(ticks=3601),
    lambda d: d.update(fps=0),
    lambda d: d.update(fps=400),
    lambda d: d.update(scenario_version=2),
    lambda d: d.update(extra=True),
    lambda d: d["events"].append({"tick": 60, "action": "press", "key": "right"}),
    lambda d: d["events"].append({"tick": 12, "action": "eval", "key": "right"}),
    lambda d: d["events"].append({"tick": 12, "action": "press", "key": "../evil"}),
    lambda d: d["assertions"][0].update(expected=float("nan")),
    lambda d: d["assertions"][0].update(tolerance=-1),
    lambda d: d["assertions"][0].update(field="__dict__"),
    lambda d: d["assertions"][1].update(expected=True),
])
def test_reject_invalid_scenarios(transform):
    doc = sample()
    transform(doc)
    with pytest.raises(ValueError):
        PlaytestScenario.parse(doc)


def test_scenario_must_have_sorted_events():
    doc = sample()
    doc["events"] = [
        {"tick": 30, "action": "press", "key": "right"},
        {"tick": 0, "action": "release", "key": "right"},
    ]
    with pytest.raises(ValueError, match="sorted"):
        PlaytestScenario.parse(doc)


def test_unbound_input_key_is_rejected():
    doc = sample()
    doc["events"][0]["key"] = "unknown"
    with pytest.raises(ValueError, match="Unknown bound"):
        run_scenario(MANIFEST, PlaytestScenario.parse(doc))


def test_work_budget_rejects_large_scenario_before_execution(monkeypatch):
    doc = sample()
    doc["ticks"] = 3600
    doc["events"] = []
    doc["assertions"] = []
    monkeypatch.setattr("pyscene.playtest.runner.MAX_NODE_TICKS", 5)
    with pytest.raises(ValueError, match="work budget"):
        run_scenario(MANIFEST, PlaytestScenario.parse(doc))


def test_run_and_replay_cli_roundtrip(tmp_path, capsys):
    trace_path = tmp_path / "trace.json"
    args = ["run", str(MANIFEST), str(SCENARIO), "--trace", str(trace_path)]
    assert cli_main(args) == 0
    assert trace_path.is_file()
    assert json.loads(capsys.readouterr().out)["passed"]
    replay = ["replay", str(MANIFEST), str(SCENARIO), "--trace", str(trace_path)]
    assert cli_main(replay) == 0
    assert json.loads(capsys.readouterr().out)["passed"]


def test_cli_invalid_scenario_reports_error(tmp_path, capsys):
    invalid = tmp_path / "bad.json"
    invalid.write_text("{}")
    assert cli_main(["run", str(MANIFEST), str(invalid)]) == 2
    assert "error" in capsys.readouterr().err


def test_cli_assertion_failure_exit_code(tmp_path, capsys):
    doc = sample()
    doc["assertions"][0]["expected"] = -99
    invalid = tmp_path / "failing.json"
    invalid.write_text(json.dumps(doc))
    assert cli_main(["run", str(MANIFEST), str(invalid)]) == 3
    assert json.loads(capsys.readouterr().out)["passed"] is False


def test_cli_replay_requires_trace():
    with pytest.raises(SystemExit) as exc:
        cli_main(["replay", str(MANIFEST), str(SCENARIO)])
    assert exc.value.code == 2


def test_optional_sdl_dummy_screenshot(tmp_path, monkeypatch):
    pg = pytest.importorskip("pygame", reason="pygame-ce needed for optional off-screen capture")
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    dest = tmp_path / "end-frame.png"
    scenario = PlaytestScenario.from_path(SCENARIO)
    result = run_scenario(MANIFEST, scenario, capture_path=dest)
    assert result.passed
    assert dest.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
