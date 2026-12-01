"""Optional, stdio-only MCP v2 adapter for safe PyScene Agent tools.

No commit, rollback, playtest, dynamic import or arbitrary path tool is exposed.
MCP protocol transport alone is NOT an OS security sandbox.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from .gateway import AgentGateway


def create_server(manifest_path: str | Path):
    """Build an MCPServer with read/query/preview-only tool handlers."""
    from mcp.server import MCPServer  # Optional Python >=3.11 dependency.

    gateway = AgentGateway(manifest_path)
    mcp = MCPServer("PyScene Agent Gateway")

    @mcp.tool()
    def project_info() -> dict[str, Any]:
        """Describe the operator-selected PyScene project (read-only)."""
        return gateway.project_info()

    @mcp.tool()
    def node_query(node_type: str | None = None, tag: str | None = None,
                   path: str | None = None, offset: int = 0,
                   limit: int = 50) -> dict[str, Any]:
        """Search scene nodes by type/tag/path; results are read-only."""
        return gateway.query_nodes(node_type=node_type, tag=tag, path=path,
                                   offset=offset, limit=limit)

    @mcp.tool()
    def node_get(node_id: str) -> dict[str, Any]:
        """Inspect one node using its stable node_id (not a filesystem path)."""
        return gateway.get_node(node_id)

    @mcp.tool()
    def schema_list() -> dict[str, Any]:
        """List supported safe built-in node types."""
        return gateway.list_node_types()

    @mcp.tool()
    def schema_describe(node_type: str) -> dict[str, Any]:
        """Describe allowed fields and value types for a node type."""
        return gateway.describe_node_type(node_type)

    @mcp.tool()
    def changeset_preview(commands: list[dict[str, Any]], expected_revision: int) -> dict[str, Any]:
        """Stage a change IN MEMORY and return a reviewable diff; never commit."""
        return gateway.preview_changes(commands, expected_revision)

    @mcp.tool()
    def changeset_validate(proposal_id: str) -> dict[str, Any]:
        """Validate a staged proposal against the current scene and revision."""
        return gateway.validate_preview(proposal_id)

    @mcp.tool()
    def changeset_discard(proposal_id: str) -> dict[str, Any]:
        """Discard an in-memory proposal without modifying scene files."""
        return gateway.discard_preview(proposal_id)

    return mcp


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="PyScene read/preview-only MCP stdio server")
    parser.add_argument("--manifest", type=Path, required=True,
                        help="Trusted operator-selected project manifest")
    args = parser.parse_args(argv)
    create_server(args.manifest).run(transport="stdio")


if __name__ == "__main__":
    main()
