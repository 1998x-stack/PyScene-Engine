"""Strict, data-only playtest scenario contract.

Scenario files describe inputs and observations, never Python to execute.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from typing import Any

from ..domain.ids import require_id

MAX_TICKS = 3600
MAX_EVENTS = 4096
MAX_ASSERTIONS = 1024
MAX_SCENARIO_BYTES = 1024 * 1024
_INPUT_NAME = re.compile(r"^[a-z0-9_-]{1,32}$")


def _integer(value: Any, description: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{description} must be an integer in {low}..{high}")
    return value


def _exact_keys(value: Any, expected: set[str], label: str) -> None:
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"{label} must contain exactly {sorted(expected)}")


def _primitive(value: Any) -> bool:
    """Allow only bounded JSON-friendly assertion values, never NaN/Inf."""
    return (value is None or type(value) in (str, bool, int)
            or (type(value) is float and math.isfinite(value)))


@dataclass(frozen=True)
class InputEvent:
    tick: int
    action: str
    key: str

    @classmethod
    def parse(cls, payload: Any, ticks: int) -> "InputEvent":
        _exact_keys(payload, {"tick", "action", "key"}, "event")
        tick = _integer(payload["tick"], "event.tick", 0, ticks - 1)
        if payload["action"] not in ("press", "release"):
            raise ValueError("event.action must be press or release")
        if not isinstance(payload["key"], str) or not _INPUT_NAME.fullmatch(payload["key"]):
            raise ValueError("event.key must be a lowercase input name")
        return cls(tick=tick, action=payload["action"], key=payload["key"])

    def to_dict(self) -> dict[str, Any]:
        return {"tick": self.tick, "action": self.action, "key": self.key}


@dataclass(frozen=True)
class Assertion:
    tick: int
    kind: str
    subject: str
    field: str | None
    operator: str
    expected: Any
    tolerance: float

    @classmethod
    def parse(cls, payload: Any, ticks: int) -> "Assertion":
        required = {"tick", "kind", "subject", "field", "operator", "expected", "tolerance"}
        _exact_keys(payload, required, "assertion")
        tick = _integer(payload["tick"], "assertion.tick", 0, ticks - 1)
        kind = payload["kind"]
        if kind not in ("node_property", "node_exists", "group_count"):
            raise ValueError("Unknown assertion kind")
        subject = payload["subject"]
        if not isinstance(subject, str) or not 0 < len(subject) <= 128:
            raise ValueError("assertion.subject must be nonempty and <=128 characters")
        if kind != "group_count":
            require_id(subject, "node")
        field = payload["field"]
        operator = payload["operator"]
        if kind == "node_property":
            if not isinstance(field, str) or not re.fullmatch(r"properties\.[a-z_][a-z0-9_]*", field):
                raise ValueError("node_property needs a direct properties.<field> path")
            if operator not in ("eq", "approx"):
                raise ValueError("Invalid node_property operator")
        else:
            if field is not None or operator != "eq":
                raise ValueError("node_exists and group_count require field=null, operator=eq")
        expected = payload["expected"]
        if not _primitive(expected) or (type(expected) is str and len(expected) > 512):
            raise ValueError("expected must be a bounded JSON primitive")
        if kind == "node_exists" and type(expected) is not bool:
            raise ValueError("node_exists expects boolean")
        if kind == "group_count" and (type(expected) is not int or expected < 0):
            raise ValueError("group_count expects nonnegative integer")
        tolerance = payload["tolerance"]
        if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("assertion tolerance must be finite and nonnegative")
        if operator == "approx" and (type(expected) not in (int, float) or type(expected) is bool):
            raise ValueError("approx requires a numeric expected value")
        if operator != "approx" and tolerance != 0:
            raise ValueError("Only approx assertions may use nonzero tolerance")
        return cls(tick, kind, subject, field, operator, expected, float(tolerance))

    def to_dict(self) -> dict[str, Any]:
        return {"tick": self.tick, "kind": self.kind, "subject": self.subject,
                "field": self.field, "operator": self.operator,
                "expected": self.expected, "tolerance": self.tolerance}


@dataclass(frozen=True)
class PlaytestScenario:
    ticks: int
    fps: int
    events: tuple[InputEvent, ...]
    assertions: tuple[Assertion, ...]

    @classmethod
    def parse(cls, payload: Any) -> "PlaytestScenario":
        _exact_keys(payload, {"scenario_version", "ticks", "fps", "events", "assertions"}, "scenario")
        if type(payload["scenario_version"]) is not int or payload["scenario_version"] != 1:
            raise ValueError("Unsupported scenario_version")
        ticks = _integer(payload["ticks"], "ticks", 1, MAX_TICKS)
        fps = _integer(payload["fps"], "fps", 1, 240)
        if not isinstance(payload["events"], list) or len(payload["events"]) > MAX_EVENTS:
            raise ValueError("events must be a bounded array")
        if not isinstance(payload["assertions"], list) or len(payload["assertions"]) > MAX_ASSERTIONS:
            raise ValueError("assertions must be a bounded array")
        events = tuple(InputEvent.parse(event, ticks) for event in payload["events"])
        assertions = tuple(Assertion.parse(a, ticks) for a in payload["assertions"])
        if any(events[i].tick > events[i + 1].tick for i in range(len(events) - 1)):
            raise ValueError("events must be sorted by tick to preserve explicit ordering")
        return cls(ticks=ticks, fps=fps, events=events, assertions=assertions)

    @classmethod
    def from_path(cls, path: str | Path) -> "PlaytestScenario":
        source = Path(path)
        if source.stat().st_size > MAX_SCENARIO_BYTES:
            raise ValueError("Scenario file exceeds size limit")
        return cls.parse(json.loads(source.read_text(encoding="utf-8")))

    def to_dict(self) -> dict[str, Any]:
        return {"scenario_version": 1, "ticks": self.ticks, "fps": self.fps,
                "events": [x.to_dict() for x in self.events],
                "assertions": [x.to_dict() for x in self.assertions]}
