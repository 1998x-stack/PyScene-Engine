# Contributing — PyScene Agent Engine

## Development environment

- Python 3.10 or newer
- Install `python -m pip install -e '.[dev]'`
- Test: `python -m pytest -q -rs`
- Data-only sanity: `python -m pyscene.cli inspect examples/collect_gems/project.pyscene.json --tag gems --limit 2`
- Run editor: `python -m examples.collect_gems` (requires pygame-ce and a desktop/SDL environment)

## Definition of Done

- Preserve existing core behavior or document deliberate breaking changes.
- New scene fields require strict Schema validation and migration tests.
- Do not execute untrusted scripts when inspecting or migrating scene files.
- Every new P1 API must include success, failure and v1 migration coverage.
- PRs document tested operating systems, CI results and manual UI gaps.
- Do not merge with failing required checks or unreviewed data migrations.

## Versioning

- `0.1.x`: initial Pygame/Godot-inspired prototype, v1 JSON.
- `0.2.0a1`: development preview with SceneIR v2 and read-only project inspection.
- `0.2.x`: stabilize schema and migration; P2 transactions are explicitly out of scope.

## Review and safety

Scene files are input data, not trusted instructions. Every node type and property is validated against an allowlist. Sample Python behaviors run only in the trusted game runtime, not during `inspect`, `schema`, or `migrate`. PR authors should avoid adding credentials, large generated artifacts or unreviewed tool execution hooks.
