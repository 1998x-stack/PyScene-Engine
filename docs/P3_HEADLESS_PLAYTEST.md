# P3 — Headless Runner, deterministic-input traces and rule assertions

Status: **experimental first vertical slice**. This is not a full game sandbox or cross-platform deterministic engine.

## Goals

The P3 prototype separates the game **simulation** from the SDL/UI loop and exposes a bounded, read-only (with respect to project assets) test API. Developers and future Agents can:

1. Inspect a project and select its `main_scene` through the P1 `ProjectManifest` allowlist.
2. Register trusted gameplay Behavior modules in the calling process.
3. Execute exactly `ticks` physics and processing steps, with `delta=1/fps`.
4. Inject explicitly ordered `press` and `release` events before selected ticks.
5. Evaluate declarative assertions against serialized node properties, node presence and group cardinality.
6. Record per-tick SHA-256 digests of the canonical, JSON-compatible serialized scene state.
7. Replay the same scenario and fail at the **first divergent tick**.
8. Optionally render the final frame to PNG through `pygame-ce` using SDL dummy/headless mode.

## Development CLI

```bash
python -m pyscene.playtest.cli run \
  examples/collect_gems/project.pyscene.json \
  examples/collect_gems/playtest.json \
  --module examples.collect_gems.scripts \
  --trace /tmp/collect-gems.trace.json

python -m pyscene.playtest.cli replay \
  examples/collect_gems/project.pyscene.json \
  examples/collect_gems/playtest.json \
  --module examples.collect_gems.scripts \
  --trace /tmp/collect-gems.trace.json

# Requires pygame-ce, but no visible desktop window:
python -m pyscene.playtest.cli run \
  examples/collect_gems/project.pyscene.json \
  examples/collect_gems/playtest.json \
  --module examples.collect_gems.scripts \
  --capture /tmp/collect-gems.png
```

The installed `pyscene-playtest` console script is an alias for this module. Exit codes: `0` all assertions passed, `3` one or more assertions failed, `2` input/runtime/replay error. Errors have machine-readable JSON on stderr; successful runs return summary JSON on stdout. The original scene file is **not saved** or modified by the runner.

## Scenario contract, v1

Scenario is JSON with **exactly** five fields:

```json
{
  "scenario_version": 1,
  "ticks": 60,
  "fps": 60,
  "events": [{"tick": 0, "action": "press", "key": "right"}],
  "assertions": [{
    "tick": 59,
    "kind": "node_property",
    "subject": "node_2f74515012c65b09af3762bb84c8bb11",
    "field": "properties.x",
    "operator": "approx",
    "expected": 600,
    "tolerance": 0.001
  }]
}
```

- `ticks` is in `1..3600`, `fps` in `1..240`, maximum 4096 events and 1024 assertions.
- Events must be sorted in ascending tick order; order within a tick remains the input order.
- Only configured, bound action keys are allowed. No arbitrary input handler strings are executed.
- Assertions support `node_property` (`eq`, `approx`), `node_exists` (`eq`), `group_count` (`eq`). Use **stable node IDs**, not names or paths, for node assertions.
- Assertion observations take place **after** both fixed physics and process phases for that tick.
- `eq` compares types as well as values (e.g. `true` is not equal to `1`). `approx` accepts finite numeric values and explicit absolute tolerance.
- Missing nodes/properties fail assertions; they do not silently count as null.
- Work budget = `ticks × initial node count <= 1,000,000`, and scenario files are capped at 1 MiB.
- Behavior module loading is deliberately outside the scenario file. The `--module` option is for **trusted operators only**, as importing Python executes code.

## Trace contract, v2 (P4 Beta provenance update)

```json
{
  "trace_version": 2,
  "scene_digest": "sha256-hex-of-canonical-initial-scene",
  "scenario_digest": "sha256-hex-of-canonical-scenario",
  "provenance": {"engine_version": "...", "engine_source_digest": "...", "python": "...", "python_impl": "...", "platform": "...", "machine": "...", "scripts": {}, "assets": {}},
  "ticks": 60,
  "fps": 60,
  "frames": [{"tick": 0, "digest": "sha256-hex-of-scene-after-tick"}],
  "final_digest": "sha256-hex-of-scene-after-last-tick"
}
```

(The example above abbreviates the `frames` array; actual saved traces include every tick.) Replay validates initial scene and scenario fingerprints, trace version/length and per-tick digests, and emits a divergence error with the earliest different tick. Trace output is written via temporary file + fsync + atomic replacement.

The serialized digest covers node identity, hierarchy, type, name, tags, script reference and schema-backed properties. **It does not include arbitrary private Behavior state, nondeterministic external I/O or raw GPU pixels.** Trace v2 pins engine version and source subset, Python/runtime/platform, referenced registered Behavior source modules, and starting-scene texture assets. It does not pin transitive dependencies, dynamically loaded assets, hidden Behavior state, external I/O or clocks. Consequently, this is *same-environment observable-scene replay*, not a guarantee of cross-platform bit-for-bit determinism or deterministic arbitrary Python code.

## Architecture boundaries

```text
Trusted developer CLI / future secured Agent Gateway
             |
        ScenarioIR v1 (data-only, bounded)
             |
        HeadlessRunner (fixed-step, InputMap)
             |
      SceneTree + registered Behaviors
             |
        Observable SceneIR state
           /       \
  SHA-256 trace   Assertion evaluator
           \       /
         RunResult + optional PNG
```

The optional PNG uses the existing PygameRenderer, is non-authoritative and requires SDL support. Screenshot capture is **not** needed for the data-only trace. A future Agent must be sandboxed from Python module imports, file writes, system calls and network activity before allowing arbitrary game content to run.

## Test gates / known limitations

- PASS locally: replay identity, first-tick divergence, malformed trace, modified scenario, deterministic input press/release, structured failure, no gameplay scene writes, unbound keys and hostile scenario validation.
- SDL dummy PNG: supported by implementation and CI with pygame-ce. Skipped locally where the dependency is not present. Native desktop screenshots are not equivalent to the SDL dummy test.
- NOT IMPLEMENTED: snapshotting arbitrary Behavior internal state, deterministic RNG/time injection, substep scheduling, hard subprocess/CPU/memory isolation, graphically stable visual diffs, multi-scene replay, asset-independent captures, GPU screenshot equality, CI artefact publication of traces.
- A fully untrusted AI-created script **must not be executed directly on the host**. P4 requires a restricted job runner / sandbox before exposing `run` as an Agent tool.

### Follow-up P3 work

1. Sandboxed subprocess worker with wall-clock / memory / file/network restrictions.
2. Trace metadata for engine build, Python interpreter, script bundle digest and assets.
3. Stable observation hooks for selected Behavior state, deterministic RNG/clock injection.
4. Golden screenshot baselines and image comparison tolerances.
5. P2 hardening: integrate editor saves with the transaction path and add disk-full/multi-process fault tests.


For Trace v2 details, see [P4 Beta review/provenance contract](P4_BETA_TRUSTED_REVIEW.md). Legacy v1 trace replay is intentionally rejected.
