# P0 baseline audit — 2026-12-01

## Source and boundary

- Imported previously generated PyScene v0.1 implementation into a new GitHub repository (`main` initially empty).
- Original modules retained: `pyscene/{app,behavior,editor,input,node,physics,render,scene,signal,tree}.py`.
- Original `Collect Gems` sample retained with behavior scripts and converted to SceneIR v2.
- Added `.github/workflows/ci.yml` across Ubuntu Python 3.10/3.12, Windows Python 3.12, macOS Python 3.12.

## Reproducible local evidence

Environment: Linux container, Python 3.13.5 (not one of supported CI matrix versions), `pygame-ce` unavailable.

```text
Before P1: python -m pytest -q => 12 passed
After P0/P1: python -m pytest -q => 160 passed, 1 skipped
python -m compileall -q pyscene examples => passed
python -m pyscene.cli inspect examples/collect_gems/project.pyscene.json --tag gems --limit 2 => 5 total, 2 shown
```

Graphical smoke was **not** locally run: `pygame` import failed, and the package index available in this container could not resolve `pygame-ce`. The `tests/e2e/test_editor.py` SDL-dummy smoke test covers F5 Play/Stop, save/reload and quit when pygame-ce is installed. It is enabled in GitHub Actions CI, not silently considered passed here.

## P0 gate

- Existing 12 functional tests retained (v2 file version expectation updated); result 12/12 locally.
- Reproducible unit suite and SDL-dummy smoke test committed.
- CI workflow configured, but GitHub Actions status must be checked after opening PR.
- Windows/macOS real graphical interaction remains manual validation.

## P1 gate and non-goals

- SceneIR v2, stable IDs, strict schema, deterministic v1 migration, project manifest and read-only index implemented.
- 100 deterministic generated v1 scene migration/roundtrip test cases executed, plus negative tests.
- No P2 CommandBus, ChangeSet or transaction journal. `save_scene` uses atomic file replace only; this is **not** a concurrency/rollback guarantee.
- `ProjectIndex` is a snapshot that must be refreshed by re-instantiation after disk changes.
