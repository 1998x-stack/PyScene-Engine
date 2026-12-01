import json
import pytest
from pyscene import Node2D, ColorRect2D, Sprite2D, SceneTree, Signal
from pyscene.scene import to_dict, from_dict, save_scene, load_scene
from pyscene.physics import overlaps
from pyscene.input import InputMap


def test_scene_roundtrip(tmp_path):
    root = Node2D(name='Root', x=10, y=20)
    player = root.add_child(ColorRect2D(name='Player', x=4, y=6,
                     width=28, height=31, color=(255, 120, 80), groups=['players']))
    root.add_child(Sprite2D(name='Prop', texture='assets/icon.png', x=20))
    assert player.global_position == (14, 26)
    target = tmp_path / 'level.scene.json'
    save_scene(target, root)
    copy = load_scene(target)
    assert to_dict(copy) == to_dict(root)
    assert copy.find('Player').global_position == (14, 26)
    assert copy.find('Player').groups == ['players']
    assert json.loads(target.read_text())['schema_version'] == 2


def test_scene_rejects_unknown_node_or_script():
    with pytest.raises(ValueError, match='Unknown node'):
        from_dict({'type':'ScriptInjection', 'name':'x'})
    with pytest.raises(ValueError, match='Unknown behavior'):
        from_dict({'type':'Node2D', 'name':'x', 'script':'does.not.exist'})
    with pytest.raises(ValueError, match='Unknown node fields'):
        from_dict({'type':'Node2D', 'name':'x', '__class__':'unexpected'})


def test_signal_reentrant_unsubscribe():
    s, calls = Signal(), []
    def first(value):
        calls.append(('first', value))
        s.disconnect(second)
    def second(value): calls.append(('second', value))
    s.connect(first)
    s.connect(second)
    s.emit(1)
    s.emit(2)
    assert calls == [('first',1),('second',1),('first',2)]


def test_input_map():
    inp = InputMap()
    inp.begin_frame()
    inp.press('w')
    assert inp.is_action_down('up')
    assert inp.is_action_just_pressed('up')
    inp.begin_frame()
    assert not inp.is_action_just_pressed('up')
    inp.release('w')
    assert not inp.is_action_down('up')


def test_collision_edges_and_overlap():
    a = ColorRect2D(x=0, y=0, width=10, height=10)
    b = ColorRect2D(x=10, y=0, width=10, height=10)
    assert not overlaps(a, b)  # Touching edge is not overlap.
    b.x = 9
    assert overlaps(a, b)
