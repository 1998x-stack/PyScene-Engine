"""SceneIR v2 codec; v1 files transparently load without implicit disk writes.

Parsing and migration are data-only. Runtime instantiation is an explicit step.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import tempfile
from typing import Any
from .node import NODE_TYPES, Node
from .behavior import BEHAVIOR_TYPES
from .domain.ids import new_id
from .domain.scene_ir import SceneIR, SCHEMA_VERSION, MAX_NODES, MAX_DEPTH
from .domain.schema import validate_properties
from .migrations import migrate_v1

VERSION = SCHEMA_VERSION


def to_dict(node: Node) -> dict[str, Any]:
    """Export one runtime node in canonical SceneIR v2 node representation."""
    props = {field: getattr(node, field) for field in node.SERIAL_FIELDS}
    return {'node_id': node.node_id, 'type': type(node).__name__, 'name': node.name,
            'properties': validate_properties(type(node).__name__, props),
            'tags': list(node.groups), 'script_ref': node.script_name,
            'children': [to_dict(child) for child in node.children]}


def parse_document(data: dict[str, Any]) -> SceneIR:
    """Accept v2 or upgrade v1 in memory; never import/register scripts."""
    if not isinstance(data, dict):
        raise ValueError('Scene document must be an object')
    if data.get('version') == 1 and type(data.get('version')) is int:
        return migrate_v1(data)
    return SceneIR.parse(data)


def from_dict(data: dict[str, Any]) -> Node:
    """Materialize a v2 node or a bare legacy v1 node (compatibility)."""
    if not isinstance(data, dict):
        raise ValueError('Node must be an object')
    if 'node_id' not in data:
        ir = migrate_v1({'version': 1, 'root': data})
    else:
        ir = SceneIR.parse({'schema_version': VERSION, 'scene_id': new_id('scene'),
                            'revision': 0, 'root': data})
    return materialize(ir)


def materialize(scene: SceneIR) -> Node:
    def build(payload: dict[str, Any]) -> Node:
        type_name = payload['type']
        if type_name not in NODE_TYPES:
            raise ValueError(f'Unknown node type: {type_name!r}')
        cls = NODE_TYPES[type_name]
        props = validate_properties(type_name, payload['properties'])
        node = cls(name=payload['name'], node_id=payload['node_id'],
                   groups=list(payload['tags']), **props)
        script_key = payload['script_ref']
        if script_key is not None:
            if script_key not in BEHAVIOR_TYPES:
                raise ValueError(f'Unknown behavior {script_key!r}; import its registration first')
            node.script = BEHAVIOR_TYPES[script_key](node)
            node.script_name = script_key
        for child in payload['children']:
            node.add_child(build(child))
        return node
    root = build(scene.root)
    root.scene_id = scene.scene_id
    root.scene_revision = scene.revision
    return root


def scene_from_runtime(root: Node) -> SceneIR:
    scene_id = getattr(root, 'scene_id', None) or new_id('scene')
    revision = getattr(root, 'scene_revision', 0)
    return SceneIR.parse({'schema_version': VERSION, 'scene_id': scene_id,
                          'revision': revision, 'root': to_dict(root)})


def load_scene_ir(path: str | Path) -> SceneIR:
    return parse_document(json.loads(Path(path).read_text(encoding='utf-8')))


def load_scene(path: str | Path) -> Node:
    return materialize(load_scene_ir(path))


def save_scene(path: str | Path, root: Node) -> None:
    """Save canonical v2. This is not a P2 multi-writer transaction."""
    scene = scene_from_runtime(root)
    revision = scene.revision + 1
    doc = scene.to_dict()
    doc['revision'] = revision
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    # Same-directory atomic replacement prevents a partially overwritten JSON file.
    fd, temp = tempfile.mkstemp(prefix=f'.{target.name}.', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
        root.scene_id = scene.scene_id
        root.scene_revision = revision
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
