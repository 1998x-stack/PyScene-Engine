"""P4 Beta replay rejects environment/source/asset provenance differences."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from examples.collect_gems import scripts  # trusted registered Behaviors
from pyscene.playtest import PlaytestScenario, ReplayMismatch, run_scenario
from pyscene.playtest.provenance import build_provenance
from pyscene.scene import load_scene_ir

ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "examples/collect_gems/project.pyscene.json"
SCENARIO = ROOT / "examples/collect_gems/playtest.json"


def test_trace_version2_provenance_and_replay():
    scenario = PlaytestScenario.from_path(SCENARIO)
    original = run_scenario(MANIFEST, scenario)
    prov = original.trace["provenance"]
    assert original.trace["trace_version"] == 2
    assert len(prov["engine_source_digest"]) == 64
    assert prov["python"] and prov["platform"]
    assert any(entry["registered"] and len(entry["sha256"]) == 64
               for entry in prov["scripts"].values())
    assert run_scenario(MANIFEST, scenario, reference_trace=original.trace).passed


@pytest.mark.parametrize("field", ["python", "engine_source_digest", "scripts", "assets"])
def test_replay_rejects_modified_provenance(field):
    scenario = PlaytestScenario.from_path(SCENARIO)
    reference = deepcopy(run_scenario(MANIFEST, scenario).trace)
    reference["provenance"][field] = "altered"
    with pytest.raises(ReplayMismatch, match="provenance"):
        run_scenario(MANIFEST, scenario, reference_trace=reference)


def test_v1_trace_explicitly_rejected():
    scenario = PlaytestScenario.from_path(SCENARIO)
    reference = deepcopy(run_scenario(MANIFEST, scenario).trace)
    reference["trace_version"] = 1
    with pytest.raises(ReplayMismatch, match="version"):
        run_scenario(MANIFEST, scenario, reference_trace=reference)


def test_asset_hash_changes_with_asset_contents(tmp_path):
    src = load_scene_ir(MANIFEST.parent / "scene.json").to_dict()
    asset = tmp_path / "pixel.png"
    asset.write_bytes(b"asset-data-A")
    sprite = {"node_id": "node_" + "1" * 32, "type": "Sprite2D", "name": "Test sprite",
              "properties": {"x": 0, "y": 0, "width": 1, "height": 1,
                             "visible": True, "z_index": 0, "texture": "pixel.png"},
              "tags": [], "script_ref": None, "children": []}
    src["root"]["children"].append(sprite)
    from pyscene.domain.scene_ir import SceneIR
    ir = SceneIR.parse(src)
    a = build_provenance(ir, tmp_path)["assets"]["pixel.png"]
    asset.write_bytes(b"asset-data-B")
    b = build_provenance(ir, tmp_path)["assets"]["pixel.png"]
    assert a != b


def test_asset_escape_rejected_before_runtime(tmp_path):
    src = load_scene_ir(MANIFEST.parent / "scene.json").to_dict()
    sprite = {"node_id": "node_" + "1" * 32, "type": "Sprite2D", "name": "Out",
              "properties": {"texture": "../secret.png"}, "tags": [],
              "script_ref": None, "children": []}
    src["root"]["children"].append(sprite)
    from pyscene.domain.scene_ir import SceneIR
    with pytest.raises(ValueError, match="escapes"):
        build_provenance(SceneIR.parse(src), tmp_path)
