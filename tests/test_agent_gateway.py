"""P4 Alpha gateway: project binding, no execution, bounded preview and CAS."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pyscene.agent.gateway import AgentGateway, GatewayError, MAX_COMMAND_BYTES
from pyscene.domain.commands import CommandError
from pyscene.domain.ids import new_id

EXAMPLE = Path(__file__).parents[1] / "examples/collect_gems"


def make_project(tmp_path: Path) -> tuple[Path, Path]:
    scene = tmp_path / "scene.json"
    scene.write_bytes((EXAMPLE / "scene.json").read_bytes())
    doc = json.loads((EXAMPLE / "project.pyscene.json").read_text(encoding="utf-8"))
    doc["project_id"] = new_id("project")
    doc["main_scene"] = "scene.json"
    manifest = tmp_path / "project.pyscene.json"
    manifest.write_text(json.dumps(doc), encoding="utf-8")
    return manifest, scene


def rename_command(node_id: str, name: str = "Edited") -> dict:
    return {"op": "node.rename", "target": {"node_id": node_id},
            "args": {"new_name": name}}


def test_project_inspect_and_schema_without_scripts(tmp_path):
    manifest, _ = make_project(tmp_path)
    gateway = AgentGateway(manifest)
    info = gateway.project_info()
    assert info["node_count"] >= 2
    assert info["scene_revision"] == 0
    assert "ColorRect2D" in gateway.list_node_types()["types"]
    assert gateway.describe_node_type("ColorRect2D")["properties"]["x"]["type"] == "number"
    query = gateway.query_nodes(limit=2)
    assert query["total"] == info["node_count"]
    assert len(query["nodes"]) == 2
    identifier = query["nodes"][0]["node_id"]
    result = gateway.get_node(identifier)
    result["name"] = "mutated"
    assert gateway.get_node(identifier)["name"] != "mutated"


def test_stage_validate_discard_no_file_writes(tmp_path):
    manifest, scene = make_project(tmp_path)
    original = scene.read_bytes()
    gateway = AgentGateway(manifest)
    root = gateway.query_nodes(limit=1)["nodes"][0]
    plan = gateway.preview_changes([rename_command(root["node_id"])], 0)
    assert plan["changes"] and len(plan["diff_digest"]) == 64
    assert gateway.validate_preview(plan["proposal_id"])["valid"] is True
    assert scene.read_bytes() == original
    assert gateway.discard_preview(plan["proposal_id"])["discarded"] is True
    with pytest.raises(GatewayError) as exc:
        gateway.validate_preview(plan["proposal_id"])
    assert exc.value.code == "NOT_FOUND"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["project.pyscene.json", "scene.json"]


def test_preview_stale_revision_and_same_revision_tampering(tmp_path):
    manifest, scene = make_project(tmp_path)
    gateway = AgentGateway(manifest)
    info = gateway.project_info()
    node_id = gateway.query_nodes(limit=1)["nodes"][0]["node_id"]
    plan = gateway.preview_changes([rename_command(node_id)], info["scene_revision"])
    content = json.loads(scene.read_text())
    content["root"]["name"] = "external-edit"
    scene.write_text(json.dumps(content))
    with pytest.raises(GatewayError) as error:
        gateway.validate_preview(plan["proposal_id"])
    assert error.value.code == "REVISION_CONFLICT"
    with pytest.raises(GatewayError) as error:
        gateway.preview_changes([rename_command(node_id)], info["scene_revision"] + 1)
    assert error.value.code == "REVISION_CONFLICT"


def test_hostile_operations_and_nonfinite_payload_rejected(tmp_path):
    manifest, scene = make_project(tmp_path)
    gateway = AgentGateway(manifest)
    node_id = gateway.query_nodes(limit=1)["nodes"][0]["node_id"]
    for command in [
        {"op": "script.execute", "target": {"node_id": node_id}, "args": {}},
        {"op": "property.set", "target": {"node_id": node_id},
         "args": {"path": "__class__", "value": "danger"}},
    ]:
        with pytest.raises(CommandError):
            gateway.preview_changes([command], 0)
    with pytest.raises(GatewayError):
        gateway.preview_changes([{"op": "x", "target": {}, "args": {"value": float("nan")}}], 0)
    with pytest.raises(GatewayError):
        gateway.preview_changes([rename_command(node_id, "X" * (MAX_COMMAND_BYTES + 1))], 0)
    assert not any(p.name.endswith(".sqlite3") for p in tmp_path.iterdir())
    assert json.loads(scene.read_text())["revision"] == 0


def test_limited_proposals_and_time_expiry(tmp_path):
    manifest, _ = make_project(tmp_path)
    t = [100.0]
    gateway = AgentGateway(manifest, clock=lambda: t[0])
    node = gateway.query_nodes(limit=1)["nodes"][0]["node_id"]
    proposals = [gateway.preview_changes([rename_command(node, str(i))], 0)
                 for i in range(16)]
    with pytest.raises(GatewayError) as exc:
        gateway.preview_changes([rename_command(node)], 0)
    assert exc.value.code == "RESOURCE_LIMIT"
    t[0] += 901
    with pytest.raises(GatewayError) as exc:
        gateway.validate_preview(proposals[0]["proposal_id"])
    assert exc.value.code == "NOT_FOUND"
    assert gateway.preview_changes([rename_command(node)], 0)["proposal_id"]


def test_path_and_parameters_are_not_model_controlled(tmp_path):
    manifest, _ = make_project(tmp_path)
    gateway = AgentGateway(manifest)
    with pytest.raises(ValueError):
        gateway.query_nodes(limit=1000)
    with pytest.raises(ValueError):
        gateway.get_node("../../outside")
    with pytest.raises(TypeError):
        gateway.project_info(project="../../outside")
    with pytest.raises(GatewayError):
        gateway.preview_changes([], 0)
    with pytest.raises(GatewayError):
        gateway.preview_changes([rename_command("node_" + "0"*32)], True)


def test_consecutive_clean_previews_return_distinct_nonces(tmp_path):
    manifest, _ = make_project(tmp_path)
    gateway = AgentGateway(manifest)
    node = gateway.query_nodes(limit=1)["nodes"][0]["node_id"]
    p1 = gateway.preview_changes([rename_command(node, "One")], 0)
    p2 = gateway.preview_changes([rename_command(node, "Two")], 0)
    assert p1["proposal_id"] != p2["proposal_id"]
    assert p1["diff_digest"] != p2["diff_digest"]


def test_manifest_identity_is_pinned(tmp_path):
    manifest, scene = make_project(tmp_path)
    gateway = AgentGateway(manifest)
    data = json.loads(manifest.read_text())
    data["project_id"] = new_id("project")
    manifest.write_text(json.dumps(data))
    with pytest.raises(GatewayError) as exc:
        gateway.project_info()
    assert exc.value.code == "PROJECT_CHANGED"
    assert scene.exists()
