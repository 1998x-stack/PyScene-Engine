# P2 — Safe single-scene changesets (implemented, experimental)

## Overview

The P2 domain implementation adds a typed, bounded command interpreter, an isolated in-memory ChangeSet, stable-ID structural diffs, optimistic revision / content-hash compare-and-swap, a disk journal, an audit ledger, idempotency-key replay and revision-preserving rollback. It does **not** add MCP or network APIs.

### Commands supported

- `node.create` (parent target, explicit stable `new_id`, registered type, name, optional properties/tags/index)
- `node.delete` (root forbidden; children require `cascade=true`)
- `node.reparent` (cycles forbidden; index refers to target list **after** removal)
- `node.rename`
- `node.tag.add` / `node.tag.remove`
- `property.set` (direct schema-backed `properties.<field>` only)

Unsupported operations (including `signal.connect`, `asset.assign`, scripts, cross-scene moves) explicitly return `UNSUPPORTED_CAPABILITY`. No automatic Python imports occur during staging. Individual commands optionally accept preconditions including `scene_revision` and `old_value`. At commit time, the ChangeSet replays its original command log and rejects differences from the staged scene, preventing a Python caller from silently injecting otherwise schema-valid changes to `script_ref` or similar non-whitelisted fields.

### API example

```python
from pyscene.application.changesets import ChangeSet
from pyscene.application.scene_store import SceneStore

# The policy callback MUST be supplied by trusted host code, not copied
# from an Agent request body. With no callback, writes are denied.
store = SceneStore('examples/collect_gems/project.pyscene.json',
                   authorize=lambda actor, action: actor == 'local-trusted-user')
base = store.load()
change = ChangeSet(base=base, actor='local-trusted-user')
change.apply([{
    'op': 'node.rename', 'target': {'node_id': base.root['node_id']},
    'args': {'new_name': 'Level Two'},
    'preconditions': {'scene_revision': base.revision,
                      'old_value': base.root['name']},
}])
review = change.diff()  # inspect before committing
change.validate()       # purely in-memory, no writes
result = store.commit(change, idempotency_key='my-unique-agent-command-0001')
# Optional undo only when the committed revision remains current:
store.rollback(result.change_id, result.revision, actor='local-trusted-user',
               idempotency_key='my-unique-agent-command-0001-undo')
```

For safety, use this example with a **copy** of a project rather than directly editing checked-in example assets.

### Persistence and recovery

1. Only the `ProjectManifest`-validated `main_scene` is writable through `SceneStore`.
2. SQLite's file lock with `BEGIN IMMEDIATE` serializes cooperating local writers, and OS-managed locks release on process death. Direct out-of-band edits are detected by revision **and** canonical scene content hash checks.
3. Commit first persists the previous scene snapshot under `.scene.json.pyscene.history/`, then writes an intent `.journal`, then atomically replaces the scene (`fsync` / `os.replace`), appends a `*.audit.jsonl` record and clears the journal.
4. The next writer calls `recover()` (also called automatically by commit/rollback). If the on-disk scene matches the journal's post-state, its audit record is finalized once; if it matches the pre-state, the journal is discarded. Any third state yields `RECOVERY_REQUIRED` (manual review, no silent overwrite).
5. `rollback()` restores the before-image as a **new** revision. It is not allowed when another commit modified the scene. History/audit are intentionally retained.
6. Duplicate `idempotency_key` + matching actor / request fingerprint returns the original result without writing; key reuse with different content fails.

### Known scope / limitations

- Atomicity is **single scene file only**; the audit/history/journal files are recovered using an ordered protocol and are not a single atomic multi-file database transaction.
- The authorizer is a trusted Python callback and is **not** a security boundary against someone with OS-level write access or an Agent allowed to execute arbitrary Python code in the host process. P4 must provide a separate restricted gateway.
- The SQLite coordination protects cooperating `SceneStore` writers only; other editors modifying the same file may cause a conflict. Existing pygame editor `save_scene()` does not yet route through the store.
- Locks, journaling and `os.replace` provide crash consistency for typical local filesystems; network shares, power-failure filesystem behavior and disk-full fault injection need further independent verification.
- Audit log integrity relies on local filesystem permissions; signed ledger, retention policy, and audit size limits are future hardening work.
- `rollback()` supports undoing a **commit**, not undoing an already completed rollback or rebasing across intervening commits.
- No database-backed cross-process persistent ChangeSet staging and no end-user approval UI yet. This is an engine API prototype, not the final Agent Gateway.

### Tests

```bash
python -m pytest -q
python -m compileall -q pyscene examples
```

`tests/test_changesets.py` covers all-or-nothing batches, explicit unsupported operations, validation, 100 generated edit sequences, CAS, idempotency, disk tampering, rollback, failed permission checks, journal recovery and lock contention and a real child-process kill after scene replacement, and mutation attempts against staged scene/command log. Existing P0/P1 tests continue unchanged.

### Gate G2 status

- Domain API, transaction protocol and basic fault injection: **implemented, local unit-tested**.
- CI on Windows/macOS/Linux: **requires GitHub Actions confirmation on P2 PR**.
- Child-process kill immediately after scene replacement: **PASS locally**. Disk-full injection, concurrent multi-process racing writers and desktop editor integration: **NOT RUN / future hardening**.
- Accordingly, **G2 is not yet fully passed**; do not claim production-ready transactions.
