"""Operator-only interactive review; intentionally NOT an MCP tool.

The trusted operator chooses the manifest and proposal file. The JSON file is
untrusted data and cannot request execution, shell commands or approval.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import sys

from ..agent.gateway import AgentGateway, GatewayError, MAX_COMMAND_BYTES
from ..application.scene_store import StoreError
from .approval import TrustedApprovalService, console_reviewer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Trusted PyScene review and commit (TTY only)")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--commands-file", type=Path, required=True)
    parser.add_argument("--reviewer", required=True, help="Trusted local reviewer identity")
    args = parser.parse_args(argv)
    try:
        if args.commands_file.stat().st_size > MAX_COMMAND_BYTES:
            raise GatewayError("RESOURCE_LIMIT", "Command file exceeds size limit")
        commands = json.loads(args.commands_file.read_text(encoding="utf-8"))
        gateway = AgentGateway(args.manifest)
        revision = gateway.project_info()["scene_revision"]
        proposal = gateway.preview_changes(commands, expected_revision=revision)
        service = TrustedApprovalService(
            gateway, reviewer_callback=console_reviewer,
            authorization_policy=lambda actor, action: (
                actor == args.reviewer and action == "scene:commit"),
        )
        result = service.commit_reviewed(
            proposal["proposal_id"], reviewer=args.reviewer,
            idempotency_key="human-" + secrets.token_hex(24),
            expected_diff_digest=proposal["diff_digest"],
        )
        print(json.dumps({"status": "committed", "change_id": result.change_id,
                          "revision": result.revision}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, StoreError, GatewayError) as exc:
        print(json.dumps({"status": "error", "code": getattr(exc, "code", type(exc).__name__),
                          "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
