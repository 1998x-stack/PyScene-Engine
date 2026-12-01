"""SceneIR contract: ID stability, explicit versioning and strict validation."""
import copy
import json
import math
import random
from pathlib import Path
import pytest
from pyscene import Node, Node2D, ColorRect2D, SceneTree
from pyscene.scene import load_scene, save_scene, to_dict, load_scene_ir, scene_from_runtime, parse_document, materialize
from pyscene.domain.ids import new_id
from pyscene.domain.scene_ir import SceneIR
from pyscene.domain.schema import validate_properties, describe_type, list_types
from pyscene.migrations import migrate_v1

LEGACY = Path(__file__).parent / 'fixtures/legacy_simple.json'


def sample():
    return json.loads(LEGACY.read_text())


def test_v1_migration_deterministic_and_pure():
    before = sample()
    frozen = copy.deepcopy(before)
    first = migrate_v1(before)
    second = migrate_v1(copy.deepcopy(before))
    assert first.to_dict() == second.to_dict()
    assert before == frozen
    assert first.scene_id.startswith('scene_')
    assert all(x['node_id'].startswith('node_') for x, _ in first.walk())


def test_version2_load_without_legacy_disk_changes(tmp_path):
    path = tmp_path / 'old.json'
    path.write_text(LEGACY.read_text())
    first = load_scene(path)
    second = load_scene(path)
    assert first.node_id == second.node_id
    assert path.read_text() == LEGACY.read_text()


def test_v2_save_load_and_revision(tmp_path):
    root = load_scene(LEGACY)
    old_id = root.node_id
    path = tmp_path / 'level.json'
    save_scene(path, root)
    assert root.scene_revision == 1
    save_scene(path, root)
    assert root.scene_revision == 2
    result = load_scene_ir(path)
    assert result.revision == 2
    assert result.root['node_id'] == old_id
    assert result.scene_id == root.scene_id


def test_rename_reparent_order_does_not_regenerate_ids():
    root = Node2D('Root')
    a = root.add_child(Node2D('A'))
    b = root.add_child(Node2D('B'))
    value = {x.name: x.node_id for x in root.walk()}
    a.name = 'Renamed'
    root.remove_child(a)
    b.add_child(a)
    assert a.node_id == value['A']
    assert b.node_id == value['B']
    assert scene_from_runtime(root).root['children'][0]['children'][0]['node_id'] == value['A']


def test_duplicate_runtime_ids_rejected():
    root = Node('root')
    child = root.add_child(Node('child'))
    with pytest.raises(ValueError, match='Duplicate node_id'):
        root.add_child(Node('other', node_id=child.node_id))


def test_duplicate_sceneir_ids_rejected():
    data = migrate_v1(sample()).to_dict()
    data['root']['children'][0]['node_id'] = data['root']['node_id']
    with pytest.raises(ValueError, match='Duplicate node_id'):
        SceneIR.parse(data)


def test_sceneir_defensive_copy():
    scene = migrate_v1(sample())
    out = scene.to_dict()
    out['root']['name'] = 'Poison'
    assert scene.root['name'] == 'Level'


def test_unknown_nested_property_rejected():
    data = migrate_v1(sample()).to_dict()
    data['root']['children'][0]['properties']['__class__'] = 'evil'
    with pytest.raises(ValueError, match='Unknown properties'):
        SceneIR.parse(data)


def test_invalid_node_id_rejected():
    data = migrate_v1(sample()).to_dict()
    data['root']['node_id'] = '../evil'
    with pytest.raises(ValueError, match='Invalid node ID'):
        SceneIR.parse(data)


def test_bad_revision_rejected():
    data = migrate_v1(sample()).to_dict()
    data['revision'] = True
    with pytest.raises(ValueError, match='revision'):
        SceneIR.parse(data)


def test_malformed_scene_root_rejected():
    data = migrate_v1(sample()).to_dict()
    data['root']['children'] = 'not an array'
    with pytest.raises(ValueError, match='children'):
        SceneIR.parse(data)


def test_legacy_unknown_attribute_rejected():
    data = sample()
    data['root']['eval'] = 'os.system'
    with pytest.raises(ValueError, match='Unknown node fields'):
        migrate_v1(data)


def test_runtime_legacy_and_v2_semantics_match():
    old = load_scene(LEGACY)
    ir = migrate_v1(sample())
    new = materialize(ir)
    assert to_dict(old) == to_dict(new)


def test_node_schema_introspection():
    assert set(list_types()) >= {'Node', 'Node2D', 'Sprite2D', 'ColorRect2D'}
    desc = describe_type('ColorRect2D')
    assert desc['properties']['width']['minimum'] > 0
    assert desc['properties']['color']['type'] == 'rgb'


@pytest.mark.parametrize('property_name,value', [
    ('x', True), ('x', float('nan')), ('x', float('inf')),
    ('y', '30'), ('visible', 1), ('visible', None), ('z_index', 2.5),
    ('width', -1), ('width', 0), ('height', False), ('color', [-1, 4, 10]),
    ('color', [300, 0, 0]), ('color', [2.0, 0, 0]), ('color', [1, 2]),
    ('color', '#fff'), ('texture', 1), ('texture', None), ('font_size', 0),
    ('font_size', True), ('font_size', 1.5)
])
def test_invalid_property_values_rejected(property_name, value):
    kinds = {'texture': 'Sprite2D', 'font_size': 'Label2D'}
    kind = kinds.get(property_name, 'ColorRect2D')
    with pytest.raises(ValueError, match='Invalid'):
        validate_properties(kind, {property_name: value})


@pytest.mark.parametrize('seed', range(100))
def test_generated_v1_scenes_preserve_semantics_and_ids(seed, tmp_path):
    rng = random.Random(seed)
    children = [{'type': 'ColorRect2D', 'name': f'Object{i}',
                 'x': rng.randint(-200, 200), 'y': rng.randint(-200, 200),
                 'width': rng.randint(1, 100), 'height': rng.randint(1, 100),
                 'color': [rng.randrange(256) for _ in range(3)]}
                for i in range(rng.randint(1, 12))]
    doc = {'version': 1, 'root': {'type': 'Node2D', 'name': 'World', 'children': children}}
    old_scene = migrate_v1(doc)
    path = tmp_path / 'generated.json'
    path.write_text(json.dumps(doc))
    loaded = load_scene(path)
    save_scene(path, loaded)
    v2 = load_scene_ir(path)
    assert [(n['name'], n['node_id']) for n, _ in v2.walk()] == [
        (n['name'], n['node_id']) for n, _ in old_scene.walk()]
    assert [x['properties'] for x, _ in v2.walk()] == [x['properties'] for x, _ in old_scene.walk()]
    assert v2.scene_id == old_scene.scene_id
