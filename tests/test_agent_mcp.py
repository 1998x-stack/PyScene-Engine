"""Optional MCP SDK v2 in-process protocol contract tests."""
from __future__ import annotations

import asyncio
import sys

import pytest

from test_agent_gateway import make_project


@pytest.mark.skipif(sys.version_info < (3, 11), reason="MCP Python SDK v2 requires Python 3.11+")
def test_mcp_tool_allowlist_and_data_roundtrip(tmp_path):
    pytest.importorskip("mcp")
    from mcp import Client
    from pyscene.agent.mcp_server import create_server

    manifest, scene = make_project(tmp_path)
    original = scene.read_bytes()
    server = create_server(manifest)

    async def run():
        async with Client(server) as client:
            listed = await client.list_tools()
            names = {tool.name for tool in listed.tools}
            assert names == {
                "project_info", "node_query", "node_get", "schema_list",
                "schema_describe", "changeset_preview", "changeset_validate",
                "changeset_discard",
            }
            assert not names.intersection({"commit", "rollback", "run", "exec", "import"})
            result = await client.call_tool("project_info", {})
            assert result.is_error is False
            assert result.structured_content["node_count"] >= 1
            query = await client.call_tool("node_query", {"limit": 1})
            assert query.is_error is False
            node_id = query.structured_content["nodes"][0]["node_id"]
            preview = await client.call_tool("changeset_preview", {
                "expected_revision": 0,
                "commands": [{"op": "node.rename", "target": {"node_id": node_id},
                              "args": {"new_name": "PreviewOnly"}}],
            })
            assert preview.is_error is False
            assert len(preview.structured_content["changes"]) == 1

    asyncio.run(run())
    assert scene.read_bytes() == original
