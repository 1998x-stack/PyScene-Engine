"""Host-only review of exact Agent proposals before single-scene CAS commit.

The caller MUST supply a trusted reviewer callback and a trusted SceneStore
permission policy; neither can originate in the Agent/MCP request body. This
module is not an operating-system security sandbox or a remote approval server.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
from typing import Callable

from ..agent.gateway import AgentGateway, GatewayError, _digest
from ..application.changesets import ChangeSet
from ..application.scene_store import CommitResult, SceneStore


@dataclass(frozen=True)
class ApprovalReview:
    """Immutable, printable review artifact with a content-binding digest."""

    proposal_id: str
    project_id: str
    scene_id: str
    base_revision: int
    base_digest: str
    diff_digest: str
    reviewer: str
    changes_json: str


def console_reviewer(review: ApprovalReview) -> str | None:
    """Require a human at a local TTY to type the full digest to approve.

    This must only be called by a trusted operator process, not via MCP.
    """
    import sys

    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise GatewayError("APPROVAL_UNAVAILABLE", "Local interactive terminal required")
    print(f"Project: {review.project_id} | Scene: {review.scene_id}")
    print(f"Revision: {review.base_revision} | Reviewer: {review.reviewer}")
    print(review.changes_json)
    print(f"Diff SHA-256: {review.diff_digest}")
    typed = input("Type the complete diff SHA-256 to approve, or press Enter to deny: ")
    return typed if typed else None


class TrustedApprovalService:
    """Trusted-host-only bridge: no Agent API, no MCP tool, no token bypass.

    Human confirmation binds the *exact* scene/base/commands/diff digest.
    SceneStore performs an independent CAS check under its writer lock.
    """

    def __init__(self, gateway: AgentGateway, *,
                 reviewer_callback: Callable[[ApprovalReview], str | None],
                 authorization_policy: Callable[[str, str], bool]) -> None:
        if not isinstance(gateway, AgentGateway):
            raise TypeError("gateway must be AgentGateway")
        if not callable(reviewer_callback) or not callable(authorization_policy):
            raise TypeError("Trusted reviewer and authorization policy are required")
        self._gateway = gateway
        self._reviewer_callback = reviewer_callback
        self._store = SceneStore(gateway._manifest_path, authorize=authorization_policy)
        if self._store.path != gateway._scene_path:
            raise GatewayError("PROJECT_CHANGED", "Store targets a different scene")

    def commit_reviewed(self, proposal_id: str, *, reviewer: str,
                        idempotency_key: str, expected_diff_digest: str) -> CommitResult:
        """Review an ephemeral preview and atomically commit it if approved.

        Call this from host-controlled code only. ``reviewer`` and
        ``expected_diff_digest`` are provided by the host review UI, NOT an
        Agent tool argument. A denial never writes a game scene.
        """
        if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 128:
            raise GatewayError("INVALID_ARGUMENT", "Trusted reviewer is required")
        if not isinstance(expected_diff_digest, str) or len(expected_diff_digest) != 64:
            raise GatewayError("INVALID_ARGUMENT", "Expected full diff SHA-256")

        # Hold staging lock through confirmation: a concurrent preview action
        # cannot invalidate the reviewed proposal in this process. Separate
        # processes are still protected by SceneStore's revision+hash CAS.
        with self._gateway._lock:
            validation = self._gateway.validate_preview(proposal_id)
            pending = self._gateway._require_pending(proposal_id)
            base = pending.change.base
            commands = deepcopy(pending.change.commands)
            differences = pending.change.diff()
            computed = _digest({
                "scene_digest": _digest(base.to_dict()),
                "commands": commands, "diff": differences,
            })
            if (computed != pending.diff_digest
                    or computed != validation["diff_digest"]
                    or computed != expected_diff_digest):
                raise GatewayError("PREVIEW_CHANGED", "Review digest is no longer valid")
            manifest = self._gateway._fresh_index().manifest
            review = ApprovalReview(
                proposal_id=proposal_id, project_id=manifest.project_id,
                scene_id=base.scene_id, base_revision=base.revision,
                base_digest=pending.base_digest, diff_digest=computed,
                reviewer=reviewer,
                changes_json=json.dumps(differences, ensure_ascii=False,
                                        sort_keys=True, indent=2, allow_nan=False),
            )
            # The callback is injected by the trusted host. A bool, 'approved'
            # string, or model-supplied token cannot replace the exact digest.
            confirmed = self._reviewer_callback(review)
            if not isinstance(confirmed, str) or confirmed != computed:
                raise GatewayError("APPROVAL_DENIED", "Human did not confirm exact diff")
            change = ChangeSet(base=base, actor=reviewer)
            change.apply(commands)
            change.validate()
            if change.diff() != differences:
                raise GatewayError("PREVIEW_CHANGED", "Replayed diff differs from review")
            receipt = {
                "reviewer": reviewer, "proposal_id": proposal_id,
                "diff_digest": computed,
            }
            result = self._store.commit(change, idempotency_key=idempotency_key,
                                        approval_receipt=receipt)
            # Only consume a proposal after a successful commit. Permission/CAS
            # errors keep it pending for operator inspection until expiration.
            del self._gateway._pending[proposal_id]
            return result
