# P1 SceneIR v2 — Implemented Contract

## Document shape

```json
{
  "schema_version": 2,
  "scene_id": "scene_73ef5ff1c605558c9beca5265e5591eb",
  "revision": 0,
  "root": {
    "node_id": "node_ae39bc6acddf53b1a58494d49cf0af96",
    "type": "Node2D",
    "name": "Game",
    "properties": {"x": 0, "y": 0, "visible": true, "z_index": 0},
    "tags": [],
    "script_ref": "game_manager",
    "children": []
  }
}
```

Actual sample has children; this is a shortened example only. `scene_id` and `node_id` must use lowercase UUIDv4/UUIDv5-like 32-hex strings prefixed `scene_` and `node_` respectively. The schema validates their shape; it does not currently enforce UUID version bits.

- ID is identity, name/path is a human-friendly label.
- Type/field allowlists prevent arbitrary Python attribute injection.
- `SceneIR.parse()` is data-only: behavior names are never imported or executed.
- Script references are resolved only by the trusted runtime's registered `BEHAVIOR_TYPES`.
- `revision` increases on `save_scene`; no compare-and-swap until P2.
- v1 loader migration is in-memory and deterministic for the same v1 content. To preserve stable IDs during edits, write the migrated v2 file before changing the legacy structure.
- Node and scene ID collisions, oversized scenes, unknown fields and invalid properties are rejected.
- P1 only models built-in `Node`, `Node2D`, `ColorRect2D`, `Sprite2D`, `Label2D`. Registered custom runtime nodes require an explicit future extension to the schema registry.

## CLI

```bash
# Read-only schema introspection
python -m pyscene.cli schema
python -m pyscene.cli schema ColorRect2D

# Read-only project index, node metadata and paginated queries
python -m pyscene.cli inspect examples/collect_gems/project.pyscene.json --type ColorRect2D --limit 5
python -m pyscene.cli inspect examples/collect_gems/project.pyscene.json --tag gems --offset 0 --limit 3

# Dry-run is the default: no file writes
python -m pyscene.cli migrate tests/fixtures/legacy_simple.json
# Write explicit v2 conversion with a .v1.bak backup (on a working copy)
python -m pyscene.cli migrate path/to/legacy.scene.json --write
```

`main_scene` path is constrained to the project directory (including symlink resolution). `ProjectIndex` does not load textures or execute project behaviors. Paths in index responses are informative only; use `node_id` for future writes. Query returns `scene_revision`, `total`, `offset`, `limit` and `nodes` with deep-copied metadata.

## Compatibility

- Existing `Engine`, `SceneTree`, `Node` and Python Behavior APIs still work.
- `pyscene.scene.from_dict()` can still load bare v1 node mappings.
- `save_scene()` now writes SceneIR v2; code that checks `document["version"]` must migrate to `document["schema_version"]`.
- No reversible arbitrary-field schema extensions or arbitrary dynamic imports are supported.
