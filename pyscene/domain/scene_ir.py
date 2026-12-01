"""Versioned, JSON-compatible, pure-data SceneIR v2 and validators.

No third-party resource loads, script imports or code execution happen here.
"""
from __future__ import annotations
from dataclasses import dataclass
from copy import deepcopy
from typing import Any
from .ids import require_id
from .schema import validate_properties

SCHEMA_VERSION = 2
MAX_NODES = 20000
MAX_DEPTH = 128
_NODE_KEYS = frozenset({'node_id', 'type', 'name', 'properties', 'tags', 'script_ref', 'children'})
_DOC_KEYS = frozenset({'schema_version', 'scene_id', 'revision', 'root'})


@dataclass(frozen=True)
class SceneIR:
    scene_id: str
    revision: int
    root: dict[str, Any]

    @classmethod
    def parse(cls, data: dict[str, Any]) -> 'SceneIR':
        if not isinstance(data, dict) or set(data) != _DOC_KEYS:
            raise ValueError('SceneIR requires exactly schema_version, scene_id, revision, root')
        if data['schema_version'] != SCHEMA_VERSION or type(data['schema_version']) is not int:
            raise ValueError('Unsupported SceneIR schema_version')
        require_id(data['scene_id'], 'scene')
        if type(data['revision']) is not int or data['revision'] < 0:
            raise ValueError('revision must be a nonnegative integer')
        seen: set[str] = set()
        count = 0
        stack = [(data['root'], 0)]
        while stack:
            node, depth = stack.pop()
            count += 1
            if count > MAX_NODES or depth > MAX_DEPTH:
                raise ValueError('Scene size/depth limit exceeded')
            if not isinstance(node, dict) or set(node) != _NODE_KEYS:
                raise ValueError('SceneIR node has missing or unexpected fields')
            nid = require_id(node['node_id'], 'node')
            if nid in seen:
                raise ValueError(f'Duplicate node_id: {nid}')
            seen.add(nid)
            if not isinstance(node['name'], str) or not node['name'].strip():
                raise ValueError('Node name must be nonempty text')
            # Prevent names from acquiring semantics as paths / code.
            if not isinstance(node['type'], str):
                raise ValueError('Node type must be a string')
            validate_properties(node['type'], node['properties'])
            tags = node['tags']
            if not isinstance(tags, list) or any(not isinstance(x, str) or not x for x in tags):
                raise ValueError('tags must be an array of nonempty strings')
            if len(set(tags)) != len(tags):
                raise ValueError('Duplicate tags')
            if node['script_ref'] is not None and (not isinstance(node['script_ref'], str) or not node['script_ref']):
                raise ValueError('script_ref must be a nonempty string or null')
            children = node['children']
            if not isinstance(children, list):
                raise ValueError('children must be a list')
            stack.extend((child, depth + 1) for child in reversed(children))
        return cls(scene_id=data['scene_id'], revision=data['revision'], root=deepcopy(data['root']))

    def to_dict(self) -> dict[str, Any]:
        return {'schema_version': SCHEMA_VERSION, 'scene_id': self.scene_id,
                'revision': self.revision, 'root': deepcopy(self.root)}

    def walk(self):
        stack = [(self.root, '/' + self.root['name'])]
        while stack:
            node, path = stack.pop()
            yield node, path
            # Paths are for display only; siblings may share names.
            stack.extend((child, f'{path}/{child["name"]}') for child in reversed(node['children']))
