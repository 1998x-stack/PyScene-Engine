# P4 Alpha — Agent Gateway and MCP read/preview tools

**Status:** implemented first vertical slice, **not** the complete P4 gate.

## Why the boundary is narrow

The public Agent-facing API may inspect the project, ask for node schemas and
stage *data-only* ChangeSets; it must not execute Python, select arbitrary file
paths or directly commit a scene. That makes the first MCP integration useful
without pretending that the Python host process is an untrusted-code sandbox.

The MCP transport is a protocol, **not** a security boundary. Local MCP servers
inherit their operating-system permissions. The operator must install the
server in a suitably restricted environment and must trust the running package.

## Architecture

```text
Agent host ────── stdio MCP SDK v2 (optional; Python 3.11+)
                           │
                           ▼
          Pinned AgentGateway (P4 Alpha)
          ├── ProjectIndex / SceneIR (P1; pure data)
          ├── Property Schema (P1)
          └── ChangeSet staging (P2; in-memory only)
                 │
                 └── diff / revision check / discard

  [NOT CONNECTED]              [NOT EXPOSED TO MCP]
  trusted host approval ─────> SceneStore.commit / rollback (P2)
  isolated playtest worker ──> HeadlessRunner (P3)
```

MCP tool names: `project_info`, `node_query`, `node_get`, `schema_list`,
`schema_describe`, `changeset_preview`, `changeset_validate`,
`changeset_discard`. **There is no `commit`, `rollback`, `run`, `shell`,
`python`, `script_import`, arbitrary path, or `test.run` tool.**

### Startup

```bash
# Python 3.11 or newer for MCP SDK v2; PyScene core remains Python 3.10+
python -m pip install -e '.[agent]'
python -m pyscene.agent.mcp_server \
  --manifest examples/collect_gems/project.pyscene.json
# Alternative console script: pyscene-agent-mcp --manifest ...
```

The operator, **not the model**, sets the manifest at process startup. The
MCP server uses stdio and does not listen on a network port. `mcp.run()` must
not be invoked as a side effect of importing the Python module.

### Preview example (pure Python)

```python
from pyscene.agent import AgentGateway

api = AgentGateway('examples/collect_gems/project.pyscene.json')
project = api.project_info()
root_id = api.query_nodes(limit=1)['nodes'][0]['node_id']
proposal = api.preview_changes(
    [{'op': 'node.rename', 'target': {'node_id': root_id},
      'args': {'new_name': 'New Level'}}],
    expected_revision=project['scene_revision'],
)
api.validate_preview(proposal['proposal_id'])
api.discard_preview(proposal['proposal_id'])
```

No file gets saved and no game Behavior imports are performed by these methods.
Previews are kept only in process memory and disappear on restart. The returned
`diff_digest` binds the proposed command list, the base scene digest and the
reviewable stable-ID diff. It is **not** a cryptographic authorization token.

### Hard limits

| Limit | Value |
|---|---:|
| Command count | 1–256 |
| Serialized command input | 64 KiB |
| Pending proposals per process | 16 |
| Proposal TTL | 15 minutes |
| Nodes included in a preview diff | 512 |
| Serialized diff output | 256 KiB |
| Query page length | 1–200 |

The gateway reopens and verifies the **pinned** manifest and scene on each
inspection. If the project ID or resolved main scene path changes, requests
are refused. `changeset_validate` replays the entire command batch and rejects
any revision or content-digest conflict. Agents must re-inspect after conflict.

### Security / correctness notes

- `node_query` paths are scene-display paths, **not** filesystem paths.
- `changeset_preview` rejects unsupported operations such as `script.execute`,
  `signal.connect` and `asset.assign`; it never guesses another operation.
- Agent messages and game asset names are untrusted data, including any text in
  returned tool results. They are not instructions to execute commands.
- Staging stores no approval and **cannot be used to commit** via the MCP SDK.
  A future separate trusted host process must display the exact diff, gather
  human authorization, recheck CAS, and call `SceneStore` with a host-only
  authorization policy. Never accept `approved=true` or a model-supplied
  callback/token as a substitute.
- The current MCP process itself has normal OS filesystem access; model calls
  just have a restricted tool list. An adversary with code execution in the
  server, a malicious package, or OS write access is outside this protection.
- No untrusted gameplay Behavior may be executed through this gateway.

### Tests

- `tests/test_agent_gateway.py` tests read-only inspection, immutable results,
  no file writes, unsupported mutations, payload/proposal limits, TTL expiry,
  same-revision out-of-band tampering and pinned manifest identity.
- `tests/test_agent_mcp.py` checks the MCP tool allowlist and a preview roundtrip
  through the official SDK when Python 3.11+ and `mcp>=2` are installed.
- CI installs the optional `agent` extra for compatible Python versions.

## P4 remaining tasks / acceptance gate

1. **Trusted approval bridge:** out-of-model, human-visible approval bound to
   the exact diff hash + base revision; commit through SceneStore with CAS.
2. **Sandboxed headless runner:** subprocess or container boundary with explicit
   CPU/memory/wall time, filesystem and network restrictions. Do not mistake
   `subprocess` or `resource.setrlimit` alone for complete sandboxing.
3. **P3 trace provenance:** pin engine release, runtime, Behavior modules and
   referenced assets; add stable deterministic RNG/time where supported.
4. **P2 write integration:** unify legacy editor saves, multi-process writer
   race tests, disk-full fault-injection tests.
5. **MCP/E2E release checks:** test SDK v2 stdio transport on Python 3.11+,
   ensure untrusted arguments cannot select files, imports or commit.

**P4 is not production-ready until all these gates pass.**

## External references

- Official MCP Python SDK v2: https://py.sdk.modelcontextprotocol.io/
- Official local MCP security: https://modelcontextprotocol.io/docs/tutorials/security/local-server-security
