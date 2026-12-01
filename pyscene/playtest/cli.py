"""Trusted local CLI for headless playtesting and trace replay.

The optional --module argument imports Python and MUST be operator-controlled.
It must never be exposed as a user-controlled Agent/MCP tool parameter.
"""
from __future__ import annotations

import argparse
import os
import tempfile
import importlib
import json
from pathlib import Path
import re
import sys
from .runner import ReplayMismatch, run_scenario
from .scenario import PlaytestScenario

_MODULE_PATTERN = re.compile(r"^[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*$")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pyscene-playtest")
    parser.add_argument("mode", choices=("run", "replay"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--module", action="append", default=[],
                        help="TRUSTED Python behavior registration module (executes code)")
    parser.add_argument("--trace", type=Path, help="trace output for run; reference input for replay")
    parser.add_argument("--capture", type=Path, help="optional PNG at end of playtest")
    opts = parser.parse_args(argv)
    try:
        if opts.mode == "replay" and opts.trace is None:
            parser.error("replay requires --trace")
        scenario = PlaytestScenario.from_path(opts.scenario)
        for module_name in opts.module:
            if not _MODULE_PATTERN.fullmatch(module_name):
                raise ValueError("Invalid module name")
            importlib.import_module(module_name)
        reference = None
        if opts.mode == "replay":
            if opts.trace.stat().st_size > 2_000_000:
                raise ValueError("Reference trace too large")
            reference = json.loads(opts.trace.read_text(encoding="utf-8"))
        result = run_scenario(opts.manifest, scenario, reference_trace=reference,
                              capture_path=opts.capture)
        if opts.mode == "run" and opts.trace is not None:
            opts.trace.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(result.trace, indent=2) + "\n"
            fd, tmp = tempfile.mkstemp(prefix=f".{opts.trace.name}.", suffix=".tmp",
                                        dir=opts.trace.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as output:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(tmp, opts.trace)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        print(json.dumps(result.summary(), ensure_ascii=False, indent=2))
        return 0 if result.passed else 3
    except (ValueError, OSError, RuntimeError, ImportError, json.JSONDecodeError, ReplayMismatch) as exc:
        print(json.dumps({"status": "error", "error_type": type(exc).__name__,
                          "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
