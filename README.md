# PyScene Agent Engine — P0 + P1 + experimental P2/P3 (v0.4.0a1)

> **Current implementation**: P0 engineering baseline and P1 SceneIR v2, stable node IDs, schema validation, migration, manifest and read-only metadata index are implemented. Experimental P2 transactions and the first P3 headless playtest APIs are available; MCP and Godot adapter remain design-only.
> 正式产品规划：[PRD.md](PRD.md) · [24 周实施路线图](ROADMAP.md) · [目标架构](docs/ARCHITECTURE_AGENT_NATIVE.md) · [Agent 工具协议](docs/AGENT_API.md) · [GameSpec/Agent Loop](docs/GAMESPEC_AND_AGENT_LOOP.md) · [测试与安全](docs/VERIFICATION.md) · [技术取舍](docs/DECISION_BRIEF.md)。

**Pygame-ce runtime + Godot-inspired SceneTree, Node, Signal, scene data, Python behaviors and a tiny editor.**

> This remains an experimental 2D engine; it is **not** a production replacement for Godot.

## Requirements

- Python 3.10+
- `pygame-ce` 2.5.6+ (installed through pip, imported as `pygame`)

## Install and run

```bash
python -m venv .venv
source .venv/bin/activate       # on Windows: .venv\\Scripts\\activate
pip install -e .
python -m examples.collect_gems
```

For tests:

```bash
pip install -e '.[dev]'
python -m pytest -q
```

### Agent-oriented, data-only developer tools (P1)

```bash
# Built-in node type contract
python -m pyscene.cli schema ColorRect2D
# Read-only scene query without importing project scripts
python -m pyscene.cli inspect examples/collect_gems/project.pyscene.json --tag gems --limit 2
# Plan v1 -> v2 migration without modifying the original
python -m pyscene.cli migrate tests/fixtures/legacy_simple.json
# Convert an old scene with a .v1.bak backup
python -m pyscene.cli migrate path/to/legacy.scene.json --write
```

See [P1 SceneIR contract](docs/P1_SCENEIR.md) and [P0 baseline audit](docs/BASELINE_AUDIT.md). `save_scene` emits `schema_version: 2` scenes. P2 offers an experimental single-scene transaction/rollback API; legacy editor saves do not yet use that API.

### Editor controls

- **F5**: save and play, or stop and reload the saved scene
- **Left click / drag**: select and reposition a rectangle or sprite
- **N**: add a new rectangle node under the root
- **Delete / Backspace**: delete selected node
- **Arrow keys**: nudge selected node by 1px (**Shift** for 10px)
- **C**: cycle selected rectangle color
- **Ctrl+S**: save the scene file
- While playing: **WASD / arrows** move the player and collect five gems

### Architecture

```
examples/collect_gems/
├── project.pyscene.json # manifest
├── __main__.py          # launcher
├── scripts.py           # registered Behavior implementations
└── scene.json           # data-only scene (no executable code)

pyscene/
├── app.py               # Engine loop and fixed-step timing
├── node.py              # Node hierarchy, transform, built-in nodes
├── tree.py              # SceneTree lifecycle and deferred deletion
├── behavior.py          # named game script registry
├── signal.py            # event callbacks
├── input.py             # action binding
├── physics.py           # AABB overlap query only
├── scene.py             # SceneIR v2 JSON and v1 backwards compatibility
├── domain/              # versioned scene contract, stable IDs, property schema
├── migrations/          # data-only v1 to v2 migrator
├── application/         # ProjectIndex, ChangeSet, SceneStore
├── cli.py               # schema, inspect, migrate CLI
├── render.py            # pygame-ce backend and asset cache
└── editor.py            # minimal scene editor
```

## Design contracts

1. `Node` owns identity, hierarchy and lifecycle; subclasses implement capabilities.
2. `_enter_tree`: parent before child. `_ready`: child before parent. `_exit_tree`: child before parent.
3. `_physics_process(dt)` uses fixed-step simulation; `_process(dt)` is frame-driven.
4. `queue_free()` defers detachment until the current processing phase finishes.
5. Scene JSON uses an allowlisted node/behavior registry; it never `eval`s code.
6. `Node2D` supports translation-only parent transforms in v0.1. Rotation/scale are deliberately NOT promised.
7. AABB supports **overlap queries**, not rigidbody resolution, CCD or collision response.
8. The editor changes the loaded scene, while playing starts a newly deserialized copy; F5 stop restores from disk.
9. Render order uses z-index, with stable scene traversal for ties. Resource references resolve relative to the project folder, blocking `../` traversal.

## Scope / limitations

- No prefab overrides, undo/redo, docking editor, multiple scenes, sound nodes, animation graphs, TileMap, rigidbody physics, camera transforms, 3D or network multiplayer.
- Sprite2D supports static textures with width/height scaling only, no texture animation or rotation.
- Keys and mouse edit operations assume the 800×540 demo viewport; input profiles and editor re-layout are future work.
- This prototype has unit tests for the pure Python core. Graphical integration requires an environment with pygame-ce and a display or dummy SDL driver.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the technical PRD, implementation phases, invariants and acceptance criteria.

## P2 experimental ChangeSet API

The initial Agent-safe editing layer is available as Python APIs in
`pyscene.domain.commands`, `pyscene.application.changesets` and
`pyscene.application.scene_store`. It supports staged validated mutations,
reviewable diffs, single-scene CAS commits, idempotent retries, recovery and
revision-preserving rollback. **It is not yet exposed as MCP or integrated
with the editor.** See [P2_CHANGESETS](docs/P2_CHANGESETS.md) for an end-to-end
example, safety model and remaining verification gates.

## P3 experimental headless Playtest

Fixed-tick input scenarios, declarative assertions, state SHA-256 traces, first-divergence replay, and optional offscreen PNG capture are available via the local Python API and CLI.

```bash
python -m pyscene.playtest.cli run examples/collect_gems/project.pyscene.json examples/collect_gems/playtest.json --module examples.collect_gems.scripts --trace /tmp/gems.trace.json
python -m pyscene.playtest.cli replay examples/collect_gems/project.pyscene.json examples/collect_gems/playtest.json --module examples.collect_gems.scripts --trace /tmp/gems.trace.json
```

`--module` explicitly imports **trusted Python**, and must never be exposed as an untrusted Agent/MCP parameter. The runner does not sandbox game scripts or guarantee cross-platform deterministic floats. See [P3 contract](docs/P3_HEADLESS_PLAYTEST.md).
