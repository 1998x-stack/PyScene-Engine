"""P4 Beta: only an out-of-model trusted reviewer may commit a preview."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pyscene.agent.gateway import AgentGateway, GatewayError
from pyscene.application.scene_store import SceneStore, StoreError
from pyscene.domain.ids import new_id
from pyscene.operator.approval import ApprovalReview, TrustedApprovalService

SOURCE = Path(__file__).parents[1] / "examples" / "collect_gems"


def project(tmp_path):
    scene = tmp_path / "scene.json"
    scene.write_bytes((SOURCE / "scene.json").read_bytes())
    doc = json.loads((SOURCE / "project.pyscene.json").read_text())
    doc["project_id"] = new_id("project")
    manifest = tmp_path / "project.pyscene.json"
    manifest.write_text(json.dumps(doc))
    gateway = AgentGateway(manifest)
    root = gateway.query_nodes(limit=1)["nodes"][0]["node_id"]
    proposal = gateway.preview_changes([{
        "op": "node.rename", "target": {"node_id": root},
        "args": {"new_name": "Reviewed Level"},
    }], expected_revision=gateway.project_info()["scene_revision"])
    return gateway, scene, proposal


def service(gateway, callback, permission=True):
    return TrustedApprovalService(
        gateway, reviewer_callback=callback,
        authorization_policy=lambda actor, action: permission and actor == "operator" and action == "scene:commit",
    )


def commit(svc, proposal, digest=None, key="approval-1"):
    return svc.commit_reviewed(
        proposal["proposal_id"], reviewer="operator", idempotency_key=key,
        expected_diff_digest=proposal["diff_digest"] if digest is None else digest,
    )


def test_trusted_review_commits_exact_digest_and_audits(tmp_path):
    gateway, path, proposal = project(tmp_path)
    reviews: list[ApprovalReview] = []
    def reviewer(review):
        reviews.append(review)
        assert "Reviewed Level" in review.changes_json
        return review.diff_digest
    result = commit(service(gateway, reviewer), proposal)
    assert result.revision == 1
    assert json.loads(path.read_text())["root"]["name"] == "Reviewed Level"
    assert reviews[0].base_revision == 0
    assert reviews[0].diff_digest == proposal["diff_digest"]
    history = SceneStore(gateway._manifest_path, authorize=lambda *_: True)._read_audit()
    assert history[-1]["approval"] == {
        "reviewer": "operator", "proposal_id": proposal["proposal_id"],
        "diff_digest": proposal["diff_digest"]}
    with pytest.raises(GatewayError) as exc:
        commit(service(gateway, reviewer), proposal)
    assert exc.value.code == "NOT_FOUND"


@pytest.mark.parametrize("answer", [None, False, True, "approved", "0" * 64])
def test_denial_or_nonmatching_confirmation_does_not_write(tmp_path, answer):
    gateway, path, proposal = project(tmp_path)
    before = path.read_bytes()
    with pytest.raises(GatewayError) as exc:
        commit(service(gateway, lambda review: answer), proposal)
    assert exc.value.code == "APPROVAL_DENIED"
    assert path.read_bytes() == before
    assert gateway.validate_preview(proposal["proposal_id"])["valid"]


def test_displayed_digest_mismatch_does_not_show_approval(tmp_path):
    gateway, path, proposal = project(tmp_path)
    before = path.read_bytes()
    with pytest.raises(GatewayError, match="digest"):
        commit(service(gateway, lambda _: pytest.fail("review must not run")),
               proposal, digest="f" * 64)
    assert path.read_bytes() == before


def test_untrusted_permission_denied_even_if_callback_approves(tmp_path):
    gateway, path, proposal = project(tmp_path)
    before = path.read_bytes()
    with pytest.raises(StoreError) as exc:
        commit(service(gateway, lambda review: review.diff_digest, permission=False), proposal)
    assert exc.value.code == "PERMISSION_DENIED"
    assert path.read_bytes() == before


def test_toctou_external_edit_during_human_review_fails_cas(tmp_path):
    gateway, path, proposal = project(tmp_path)
    def mutate_during_approval(review):
        data = json.loads(path.read_text())
        data["root"]["name"] = "external-editor"
        path.write_text(json.dumps(data))
        return review.diff_digest
    with pytest.raises(StoreError) as exc:
        commit(service(gateway, mutate_during_approval), proposal)
    assert exc.value.code == "REVISION_CONFLICT"
    assert json.loads(path.read_text())["root"]["name"] == "external-editor"


def test_replay_rejected_if_private_pending_diff_mutated(tmp_path):
    gateway, path, proposal = project(tmp_path)
    pending = gateway._pending[proposal["proposal_id"]]
    pending.diff_digest = "0" * 64
    with pytest.raises(GatewayError) as exc:
        commit(service(gateway, lambda _: pytest.fail("must not approve")), proposal)
    assert exc.value.code == "PREVIEW_CHANGED"
    assert json.loads(path.read_text())["revision"] == 0


def test_host_reviewer_required_and_no_mcp_registration(tmp_path):
    gateway, _, _ = project(tmp_path)
    with pytest.raises(TypeError):
        TrustedApprovalService(gateway, reviewer_callback=None,
                               authorization_policy=lambda *_: True)
    from pyscene.agent import mcp_server
    source = Path(mcp_server.__file__).read_text()
    assert "commit_reviewed" not in source
    assert "TrustedApprovalService" not in source


def test_operator_cli_uses_host_reviewer_not_json_approval(tmp_path, monkeypatch, capsys):
    from pyscene.operator import cli as operator_cli
    gateway, scene, proposal = project(tmp_path)
    manifest = gateway._manifest_path
    root_id = gateway.query_nodes(limit=1)["nodes"][0]["node_id"]
    payload = tmp_path / "commands.json"
    payload.write_text(json.dumps([{
        "op": "node.rename", "target": {"node_id": root_id},
        "args": {"new_name": "Operator CLI"},
    }]), encoding="utf-8")
    monkeypatch.setattr(operator_cli, "console_reviewer", lambda review: review.diff_digest)
    assert operator_cli.main(["--manifest", str(manifest), "--commands-file", str(payload),
                              "--reviewer", "operator"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "committed"
    assert json.loads(scene.read_text())["root"]["name"] == "Operator CLI"


def test_operator_cli_cannot_skip_review_with_json_flag(tmp_path, monkeypatch, capsys):
    from pyscene.operator import cli as operator_cli
    gateway, scene, proposal = project(tmp_path)
    payload = tmp_path / "commands.json"
    payload.write_text(json.dumps({"approved": True, "commands": []}))
    monkeypatch.setattr(operator_cli, "console_reviewer",
                        lambda review: pytest.fail("should not approve"))
    before = scene.read_bytes()
    assert operator_cli.main(["--manifest", str(gateway._manifest_path),
                              "--commands-file", str(payload),
                              "--reviewer", "operator"]) == 2
    assert scene.read_bytes() == before
