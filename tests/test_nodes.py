import pytest
from pyscene import Node, SceneTree


def test_lifecycle_order_and_dynamic_add():
    events = []
    class RecordingNode(Node):
        def _enter_tree(self): events.append(f'enter:{self.name}')
        def _ready(self): events.append(f'ready:{self.name}')
        def _exit_tree(self): events.append(f'exit:{self.name}')

    root = RecordingNode('root')
    a = root.add_child(RecordingNode('a'))
    a.add_child(RecordingNode('a1'))
    tree = SceneTree(root)
    assert events == ['enter:root', 'enter:a', 'enter:a1',
                      'ready:a1', 'ready:a', 'ready:root']
    events.clear()
    a.add_child(RecordingNode('a2'))
    assert events == ['enter:a2', 'ready:a2']
    events.clear()
    root.remove_child(a)
    assert events == ['exit:a1', 'exit:a2', 'exit:a']
    assert a.tree is None and a.parent is None


def test_deferred_free_and_find():
    root = Node('root')
    item = root.add_child(Node('item', groups=['collectables']))
    tree = SceneTree(root)
    assert tree.find('item') is item
    item.queue_free()
    assert tree.group('collectables') == ()
    assert item in root.children
    tree.flush()
    assert item not in root.children
    assert item.tree is None


def test_cycle_rejected():
    a, b = Node('a'), Node('b')
    a.add_child(b)
    with pytest.raises(ValueError, match='Cycle'):
        b.add_child(a)


def test_replacing_scene_resets_old_nodes():
    root = Node('old')
    tree = SceneTree(root)
    replacement = Node('new')
    tree.replace_root(replacement)
    assert root.tree is None
    assert replacement.tree is tree
