"""Project-pinned, non-executing Agent inspection and ChangeSet preview API.

Security contract:
* The operator fixes the manifest path at startup. Agent calls cannot select files.
* All public methods are READ-ONLY with respect to project files.
* A preview never has authority to commit, run scripts, or call SceneStore.
* A revision AND content digest must still match when a preview is validated.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import secrets
from threading import RLock
import time
from typing import Any, Callable

from ..application.changesets import ChangeSet
from ..application.project_index import ProjectIndex
from ..domain.commands import CommandError, MAX_COMMANDS
from ..domain.schema import describe_type, list_types

MAX_PROPOSALS = 16
MAX_COMMAND_BYTES = 64 * 1024
MAX_DIFF_ITEMS = 512
MAX_DIFF_BYTES = 256 * 1024
PROPOSAL_TTL_SECONDS = 15 * 60


class GatewayError(ValueError):
    """Stable, machine-readable failure for untrusted Agent requests."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class _Pending:
    change: ChangeSet
    base_digest: str
    diff_digest: str
    expires_at: float


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


class AgentGateway:
    """Safe staging-only API for a trusted-host-selected project.

    This is NOT a sandbox for Python game scripts or a human-approval system.
    It deliberately does not expose a filesystem path, arbitrary import, shell,
    playtest execution, commit, or rollback operation to a caller.
    """

    def __init__(self, manifest_path: str | Path, *,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._manifest_path = Path(manifest_path).resolve(strict=True)
        # Validate the manifest and initial scene before serving any requests.
        initial = ProjectIndex(self._manifest_path)
        self._project_id = initial.manifest.project_id
        self._scene_path = initial.scene_path
        self._clock = clock
        self._lock = RLock()
        self._pending: dict[str, _Pending] = {}

    def _fresh_index(self) -> ProjectIndex:
        index = ProjectIndex(self._manifest_path)
        if (index.manifest.project_id != self._project_id
                or index.scene_path != self._scene_path):
            raise GatewayError("PROJECT_CHANGED", "Pinned project manifest changed")
        return index

    def project_info(self) -> dict[str, Any]:
        """Return fresh project metadata without executing scripts."""
        return self._fresh_index().project_info()

    def query_nodes(self, *, node_type: str | None = None,
                    tag: str | None = None, path: str | None = None,
                    offset: int = 0, limit: int = 50) -> dict[str, Any]:
        """Query the pinned project with pagination and defensive copies."""
        return self._fresh_index().query(
            node_type=node_type, tag=tag, path=path, offset=offset, limit=limit)

    def get_node(self, node_id: str) -> dict[str, Any]:
        """Retrieve a single stable-ID node; never resolve supplied paths."""
        node = self._fresh_index().node(node_id)
        if node is None:
            raise GatewayError("NOT_FOUND", "Requested node does not exist")
        return node

    def list_node_types(self) -> dict[str, list[str]]:
        return {"types": list_types()}

    def describe_node_type(self, node_type: str) -> dict[str, Any]:
        return describe_type(node_type)

    def _expire(self) -> None:
        now = self._clock()
        for key, item in tuple(self._pending.items()):
            if now >= item.expires_at:
                del self._pending[key]

    def preview_changes(self, commands: list[dict[str, Any]],
                        expected_revision: int) -> dict[str, Any]:
        """Stage a bounded command batch IN MEMORY, never write scene files."""
        if type(expected_revision) is not int or expected_revision < 0:
            raise GatewayError("INVALID_ARGUMENT", "expected_revision must be nonnegative integer")
        if not isinstance(commands, list) or not 1 <= len(commands) <= MAX_COMMANDS:
            raise GatewayError("INVALID_ARGUMENT", "Invalid command count")
        try:
            if len(_canonical_bytes(commands)) > MAX_COMMAND_BYTES:
                raise GatewayError("RESOURCE_LIMIT", "Command payload exceeds 64 KiB")
        except (TypeError, ValueError, OverflowError) as exc:
            raise GatewayError("INVALID_ARGUMENT", "Commands must contain finite JSON data") from exc
        with self._lock:
            self._expire()
            if len(self._pending) >= MAX_PROPOSALS:
                raise GatewayError("RESOURCE_LIMIT", "Too many pending proposals")
            index = self._fresh_index()
            if index.scene.revision != expected_revision:
                raise GatewayError("REVISION_CONFLICT", "Scene revision changed")
            change = ChangeSet(index.scene, actor="agent-preview")
            # apply() validates each command without materializing Behaviors.
            change.apply(commands)
            change.validate()
            differences = change.diff()
            if not differences:
                raise GatewayError("INVALID_ARGUMENT", "No-op proposal")
            if (len(differences) > MAX_DIFF_ITEMS
                    or len(_canonical_bytes(differences)) > MAX_DIFF_BYTES):
                raise GatewayError("RESOURCE_LIMIT", "Preview diff too large")
            proposal_id = "proposal_" + secrets.token_hex(24)
            digest = _digest(index.scene.to_dict())
            diff_digest = _digest({"scene_digest": digest, "commands": change.commands,
                                   "diff": differences})
            self._pending[proposal_id] = _Pending(
                change=change, base_digest=digest, diff_digest=diff_digest,
                expires_at=self._clock() + PROPOSAL_TTL_SECONDS)
            return {"proposal_id": proposal_id, "scene_id": index.scene.scene_id,
                    "base_revision": index.scene.revision, "base_digest": digest,
                    "diff_digest": diff_digest, "expires_in_seconds": PROPOSAL_TTL_SECONDS,
                    "changes": differences}

    def validate_preview(self, proposal_id: str) -> dict[str, Any]:
        """Recheck command log, revision AND content against the current scene."""
        with self._lock:
            self._expire()
            pending = self._require_pending(proposal_id)
            pending.change.validate()
            scene = self._fresh_index().scene
            if (scene.scene_id != pending.change.base.scene_id
                    or scene.revision != pending.change.base.revision
                    or _digest(scene.to_dict()) != pending.base_digest):
                raise GatewayError("REVISION_CONFLICT", "Scene changed since preview")
            return {"proposal_id": proposal_id, "valid": True,
                    "scene_revision": scene.revision,
                    "diff_digest": pending.diff_digest,
                    "command_count": len(pending.change.commands)}

    def discard_preview(self, proposal_id: str) -> dict[str, Any]:
        """Forget a proposal without changing the project."""
        with self._lock:
            self._expire()
            self._require_pending(proposal_id)
            del self._pending[proposal_id]
            return {"proposal_id": proposal_id, "discarded": True}

    def _require_pending(self, proposal_id: str) -> _Pending:
        if (not isinstance(proposal_id, str) or len(proposal_id) != 57
                or not proposal_id.startswith("proposal_")
                or any(c not in "0123456789abcdef" for c in proposal_id[9:])):
            raise GatewayError("INVALID_ARGUMENT", "Invalid proposal ID")
        item = self._pending.get(proposal_id)
        if item is None:
            raise GatewayError("NOT_FOUND", "Proposal missing or expired")
        return item
