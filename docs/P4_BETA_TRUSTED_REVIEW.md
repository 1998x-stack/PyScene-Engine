# P4 Beta slice 1 — Human review, replay provenance, transaction fault gates

**Status:** implemented experimental slice. This is **not** P4 G4 completion, a remote approval service, or a sandbox for untrusted game scripts. No MCP commit/run tool is added.

## Product problem

An Agent can preview data-only changes through the existing read-only MCP gateway, but a proposal hash does not grant authorization. A trusted operator must verify the exact base scene, commands and resulting Diff and explicitly approve before a writer commits.

## Trust architecture

```text
Untrusted Agent    MCP stdio (read / query / stage only)
       |                         |
       +----- ChangeSet preview -+------ in-memory (expires)
                                       |
                                       v
Trusted host operator ── TrustedApprovalService ── SceneStore (CAS + lock)
                  |            |                    |
                  |    review exact diff            +-- history / journal / audit
                  +── return full diff SHA-256
```

- MCP tool allowlist remains `project_info`, `node_query`, `node_get`, `schema_list`, `schema_describe`, `changeset_preview`, `changeset_validate`, `changeset_discard`.
- The `pyscene.operator` Python package and `pyscene-operator-review` console command are **host-controlled**. They are not exported as MCP tools.
- The host supplies the manifest, reviewer identity, authorization policy and idempotency key. `approved:true` in model-generated JSON does not count as approval.
- `ApprovalReview` is frozen and displays stable node IDs and complete before/after Diff, base revision, project/scene IDs, and the full SHA-256 review digest.
- `console_reviewer` requires a local interactive TTY and typing the complete hash. No `--yes`, `--force-approve`, `approval_token` or environment bypass is supported.
- Before the review, staged commands are replayed and the pinned scene is checked again. After approval, a fresh `ChangeSet` is replayed and SceneStore performs revision + scene hash CAS under the writer lock. An external edit during review is rejected.
- Audit records the `reviewer`, `proposal_id`, and digest in an optional `approval` field. Callers bypassing the reviewer must already hold *trusted* SceneStore commit permission; this layer is not an OS security boundary.

### Manual, trusted operator CLI example

```bash
python -m pip install -e '.[dev]'
# Prepare a JSON array of allowlisted commands in /tmp/changes.json
# Work from a copy of a project, never a production scene during evaluation.
python -m pyscene.operator.cli \
  --manifest examples/collect_gems/project.pyscene.json \
  --commands-file /tmp/changes.json \
  --reviewer local-operator
```

This starts a **separate** temporary preview from the operator-chosen JSON file. It does not restore an MCP preview from another process: P4 Alpha pending proposals are intentionally volatile. The full MCP-preview-to-operator queue/IPC handshake and durable review workflow remain future work.

### Python host integration

```python
from pyscene.agent.gateway import AgentGateway
from pyscene.operator import TrustedApprovalService, console_reviewer

agent = AgentGateway('trusted/path/project.pyscene.json')
# The Agent can stage, but CANNOT call the following trusted host API.
proposal = agent.preview_changes(commands, expected_revision=revision)
operator = TrustedApprovalService(
    agent,
    reviewer_callback=console_reviewer,
    authorization_policy=lambda actor, scope: (
        actor == 'local-operator' and scope == 'scene:commit'),
)
operator.commit_reviewed(
    proposal['proposal_id'],
    reviewer='local-operator',
    idempotency_key='operator-generated-unique-key',
    expected_diff_digest=proposal['diff_digest'],
)
```

Do not expose `TrustedApprovalService` via an Agent-accessible Python tool or pass an Agent-supplied review callback. An attacker who can execute arbitrary Python in the host process or write directly to project files bypasses these boundaries.

## Trace v2 provenance

The playtest trace format has been advanced to `trace_version: 2`. It adds a `provenance` field with:

- `engine_version`, digest of a documented subset of engine `.py` files;
- Python version/implementation and platform/machine;
- hashes of already-registered Behavior Python modules referenced by the starting scene;
- hashes or explicit missing markers for Sprite2D texture files referenced by the starting scene.

The recorder and replayer compare the complete provenance object **before executing** any ticks. V1 traces are rejected rather than silently compared under a weaker contract. The provenance does not capture transitive third-party imports, dynamic files/IO performed by scripts, RNG state, clocks, hidden Behavior fields or GPU pixel output. It is **diagnostic fidelity**, not an attestation or cross-platform determinism guarantee.

## Failure injection evidence

- Two independent Python processes stage against the same base revision; exactly one can commit, and the other sees a lock/revision conflict.
- Simulated `ENOSPC` after history/journal but before scene replacement leaves the original scene intact. Recovery verifies checksums, clears the precommit journal and abandoned before-image, and permits a later retry.
- These tests cover selected failure points, **not** arbitrary disk-full timings, multi-host network shares, power-loss ordering or filesystem-level adversaries.

## Open P4 gates

1. Secure execution of **untrusted** game scripts must use a real OS/container/microVM sandbox with isolation of network, filesystem, CPU, memory and credentials. `subprocess`, timeouts and `rlimit` alone are insufficient.
2. Durable approval transport: operator can retrieve and review the same pending proposal across process boundaries, with TTL, actor binding, authentication and replay defense.
3. Legacy editor `save_scene` still bypasses the SceneStore writer; bring it under CommandBus/SceneStore before multi-actor use.
4. Deterministic RNG/time injection, visual-diff baselines and extended asset/script provenance.
5. MCP stdio real-client E2E, 30 golden Agent tasks, permission red-team matrix, and G4 >=70% benchmark target.

**Merging this PR does not certify G4 or make the engine production-ready.**
