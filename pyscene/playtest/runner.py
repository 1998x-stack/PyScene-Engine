"""Headless fixed-tick scene execution and reproducible state tracing.

Determinism is scoped to identical trusted scripts / engine / Python runtime.
No pygame import, wall clock, random seed or rendering is required to run.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any

from ..application.project_index import ProjectManifest
from ..domain.ids import require_id
from ..input import InputMap
from ..scene import load_scene_ir, materialize, to_dict
from ..tree import SceneTree
from .scenario import Assertion, PlaytestScenario
from .provenance import build_provenance

TRACE_VERSION = 2
MAX_NODE_TICKS = 1_000_000


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_json_bytes(value)).hexdigest()


class ReplayMismatch(ValueError):
    """The supplied trusted trace is incompatible or diverged at a tick."""


@dataclass(frozen=True)
class RunResult:
    passed: bool
    trace: dict[str, Any]
    assertions: tuple[dict[str, Any], ...]
    final_scene: dict[str, Any]

    def summary(self) -> dict[str, Any]:
        return {"passed": self.passed, "frames": len(self.trace["frames"]),
                "final_digest": self.trace["final_digest"],
                "assertions": list(self.assertions)}


_MISSING = object()


def _get_observed(tree: SceneTree, assertion: Assertion) -> Any:
    if assertion.kind == "group_count":
        return len(tree.group(assertion.subject))
    node_id = require_id(assertion.subject, "node")
    node = next((n for n in tree.nodes() if n.node_id == node_id), None)
    if assertion.kind == "node_exists":
        return node is not None
    if node is None:
        return _MISSING
    field = assertion.field.split(".", 1)[1] if assertion.field else ""
    if field not in node.SERIAL_FIELDS:
        return _MISSING
    value = getattr(node, field)
    return list(value) if isinstance(value, tuple) else value


def _evaluate(tree: SceneTree, assertion: Assertion) -> dict[str, Any]:
    actual = _get_observed(tree, assertion)
    if actual is _MISSING:
        return {"tick": assertion.tick, "kind": assertion.kind,
                "subject": assertion.subject, "field": assertion.field,
                "operator": assertion.operator, "expected": assertion.expected,
                "actual": "<missing>", "passed": False}
    if assertion.operator == "approx":
        ok = (type(actual) in (int, float)
              and abs(actual - assertion.expected) <= assertion.tolerance)
    else:
        # Avoid Python's True == 1 equality pitfall.
        ok = type(actual) is type(assertion.expected) and actual == assertion.expected
    return {"tick": assertion.tick, "kind": assertion.kind,
            "subject": assertion.subject, "field": assertion.field,
            "operator": assertion.operator, "expected": assertion.expected,
            "actual": actual, "passed": ok}


def _check_reference(reference: Any, expected_scene: str, expected_scenario: str,
                     expected_provenance: dict[str, Any], ticks: int, fps: int) -> list[dict[str, Any]]:
    if not isinstance(reference, dict) or set(reference) != {
        "trace_version", "scene_digest", "scenario_digest", "provenance", "ticks", "fps", "frames", "final_digest"
    }:
        raise ReplayMismatch("Invalid trace fields")
    if type(reference["trace_version"]) is not int or reference["trace_version"] != TRACE_VERSION:
        raise ReplayMismatch("Unsupported trace version")
    if reference["scene_digest"] != expected_scene:
        raise ReplayMismatch("Scene fingerprint changed since reference trace")
    if reference["scenario_digest"] != expected_scenario:
        raise ReplayMismatch("Scenario fingerprint changed since reference trace")
    if reference["provenance"] != expected_provenance:
        raise ReplayMismatch("Runtime, Behavior or asset provenance changed since reference trace")
    if type(reference["ticks"]) is not int or reference["ticks"] != ticks or type(reference["fps"]) is not int or reference["fps"] != fps:
        raise ReplayMismatch("Trace timing contract changed")
    frames = reference["frames"]
    if not isinstance(frames, list) or len(frames) != ticks:
        raise ReplayMismatch("Trace does not cover exactly the expected tick count")
    for idx, frame in enumerate(frames):
        if (not isinstance(frame, dict) or set(frame) != {"tick", "digest"}
            or type(frame["tick"]) is not int or frame["tick"] != idx
            or not isinstance(frame["digest"], str) or len(frame["digest"]) != 64):
            raise ReplayMismatch(f"Malformed reference frame {idx}")
    if reference["final_digest"] != frames[-1]["digest"]:
        raise ReplayMismatch("Reference final digest does not match final frame")
    return frames


def run_scenario(manifest_path: str | Path, scenario: PlaytestScenario,
                 *, reference_trace: dict[str, Any] | None = None,
                 capture_path: str | Path | None = None,
                 capture_width: int = 800, capture_height: int = 540) -> RunResult:
    """Run a trusted local scene without real-time waits or a pygame window.

    Behavior modules must be registered by trusted caller code BEFORE entering.
    Scenario data and trace data never trigger imports or arbitrary evaluation.
    """
    manifest_file = Path(manifest_path).resolve()
    manifest = ProjectManifest.read(manifest_file)
    scene_path = (manifest_file.parent / manifest.main_scene).resolve()
    scene = load_scene_ir(scene_path)
    node_count = sum(1 for _ in scene.walk())
    if scenario.ticks * node_count > MAX_NODE_TICKS:
        raise ValueError("Playtest work budget exceeded (ticks * nodes)")
    scene_digest = _digest(scene.to_dict())
    scenario_digest = _digest(scenario.to_dict())
    provenance = build_provenance(scene, manifest_file.parent)
    expected_frames = (_check_reference(reference_trace, scene_digest, scenario_digest,
                                        provenance, scenario.ticks, scenario.fps)
                       if reference_trace is not None else None)
    # Materialization invokes only already registered trusted Behavior implementations.
    input_map = InputMap()
    allowed_keys = {key for binding in input_map.bindings.values() for key in binding}
    for event in scenario.events:
        if event.key not in allowed_keys:
            raise ValueError(f"Unknown bound input key: {event.key}")
    root = materialize(scene)
    tree = SceneTree(root, input_map=input_map)
    events_by_tick: dict[int, list[Any]] = {}
    assertions_by_tick: dict[int, list[Assertion]] = {}
    for event in scenario.events:
        events_by_tick.setdefault(event.tick, []).append(event)
    for assertion in scenario.assertions:
        assertions_by_tick.setdefault(assertion.tick, []).append(assertion)
    frames: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    fixed_dt = 1.0 / scenario.fps
    for tick in range(scenario.ticks):
        input_map.begin_frame()
        for event in events_by_tick.get(tick, []):
            if event.action == "press":
                input_map.press(event.key)
            else:
                input_map.release(event.key)
        tree.physics_process(fixed_dt)
        tree.process(fixed_dt)
        state_digest = _digest(to_dict(tree.root))
        frames.append({"tick": tick, "digest": state_digest})
        if expected_frames is not None and state_digest != expected_frames[tick]["digest"]:
            raise ReplayMismatch(f"Divergence at tick {tick}: expected {expected_frames[tick]['digest']}, got {state_digest}")
        for assertion in assertions_by_tick.get(tick, []):
            results.append(_evaluate(tree, assertion))
    if capture_path is not None:
        from .capture import capture_png
        capture_png(tree, project_dir=manifest_file.parent, destination=capture_path,
                    width=capture_width, height=capture_height)
    trace = {"trace_version": TRACE_VERSION, "scene_digest": scene_digest,
             "scenario_digest": scenario_digest, "provenance": provenance,
             "ticks": scenario.ticks, "fps": scenario.fps,
             "frames": frames, "final_digest": frames[-1]["digest"]}
    return RunResult(passed=all(x["passed"] for x in results),
                     trace=trace, assertions=tuple(results), final_scene=to_dict(tree.root))
