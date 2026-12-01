# PyScene Agent Engine — experimental P4 Beta slice 1 (v0.6.0a1)

> **Current implementation:** P0 baseline, P1 SceneIR v2, P2 experimental ChangeSets/transactions, P3 experimental headless Playtest/replay, and the P4 Alpha read/preview-only Agent Gateway are implemented. P4 Beta adds host-only trusted review and Trace v2 provenance; sandboxed execution, MCP-to-operator durable approval and Godot integration remain roadmap items.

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
python -m pyscene.cli schema ColorRect2D
python -m pyscene.cli inspect examples/collect_gems/project.pyscene.json --tag gems --limit 2
python -m pyscene.cli migrate tests/fixtures/legacy_simple.json
```

See [P1 SceneIR contract](docs/P1_SCENEIR.md). Writes through the P2 transaction API are experimental; the legacy editor does not yet use it.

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
├── project.pyscene.json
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
├── scene.py             # v2 SceneIR / legacy v1 migration
├── domain/              # stable IDs, strict schemas, bounded commands
├── migrations/          # v1 -> v2 pure-data migrator
├── application/         # ProjectIndex, ChangeSet, SceneStore
├── playtest/            # fixed-step runner, assertion and trace API
├── agent/               # pinned read/preview gateway + optional MCP v2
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
revision-preserving rollback. **Transaction commits are not exposed as MCP tools or integrated
with the editor.** See [P2_CHANGESETS](docs/P2_CHANGESETS.md) for an end-to-end
example, safety model and remaining verification gates.


## P3 experimental headless Playtest

Fixed-tick input scenario runner, declarative assertions, state traces, first-difference replay and optional PNG are available via local API and CLI.

```bash
python -m pyscene.playtest.cli run examples/collect_gems/project.pyscene.json examples/collect_gems/playtest.json --module examples.collect_gems.scripts --trace /tmp/gems.trace.json
python -m pyscene.playtest.cli replay examples/collect_gems/project.pyscene.json examples/collect_gems/playtest.json --module examples.collect_gems.scripts --trace /tmp/gems.trace.json
```

`--module` executes trusted Python; do not expose it to untrusted Agent requests. See [P3 documentation](docs/P3_HEADLESS_PLAYTEST.md).


## P4 Alpha: Agent Gateway + MCP preview tools

Agent tools can inspect project nodes and schemas and generate/validate
**in-memory** ChangeSet diffs; they cannot execute Behaviors, run shell
commands, choose arbitrary files or commit scene changes.

```bash
# Python 3.11+ for optional MCP SDK v2
python -m pip install -e '.[dev,agent]'
python -m pyscene.agent.mcp_server \
  --manifest examples/collect_gems/project.pyscene.json
```

The MCP server is stdio-only; the trusted operator selects the manifest.
**The MCP wire protocol does not sandbox the process.** Read the detailed
[P4 Alpha gateway contract](docs/P4_AGENT_GATEWAY.md) before integration.

## P4 Beta slice 1: trusted approval + trace provenance

`pyscene.operator.TrustedApprovalService` lets a **trusted host** ask a human to
review an exact ChangeSet Diff hash and then commit through the SceneStore CAS
writer. This service is **not** registered as an MCP tool; there is no `--yes`
flag or agent-supplied authorization token. A separate operator-only CLI can
review a JSON command file using a real interactive terminal:

```bash
python -m pyscene.operator.cli --manifest path/to/project.pyscene.json \
  --commands-file path/to/commands.json --reviewer local-operator
```

P3 trace format v2 now pins Python/runtime identifiers plus observable engine,
registered Behavior source and referenced asset digests. Prior trace v1 files
are not replayable under v2. Neither subprocess execution nor MCP stdio is a
secure sandbox for untrusted Python. See [P4 Beta review and gates](docs/P4_BETA_TRUSTED_REVIEW.md).
