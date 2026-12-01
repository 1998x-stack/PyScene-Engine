"""Validated, data-only mutations for one SceneIR document.

Commands never import behaviors, access assets, or mutate input SceneIR objects.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Sequence

from .ids import require_id
from .scene_ir import SceneIR
from .schema import validate_properties

MAX_COMMANDS = 256
SUPPORTED_OPS = frozenset({
    'node.create', 'node.delete', 'node.reparent', 'node.rename',
    'node.tag.add', 'node.tag.remove', 'property.set',
})


class CommandError(ValueError):
    """A command is unsupported or invalid for the current staged state."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _require_fields(value: Any, fields: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(value, dict) or fields - value.keys() or value.keys() - fields - optional:
        raise CommandError('INVALID_ARGUMENT', f'Expected fields {sorted(fields)}; optional {sorted(optional)}')
    return value


def _node_map(root: dict) -> dict[str, tuple[dict, dict | None]]:
    result: dict[str, tuple[dict, dict | None]] = {}
    stack = [(root, None)]
    while stack:
        node, parent = stack.pop()
        result[node['node_id']] = (node, parent)
        stack.extend((child, node) for child in reversed(node['children']))
    return result


def _target(command: dict) -> str:
    target = _require_fields(command['target'], {'node_id'})
    return require_id(target['node_id'], 'node')


def _strict_index(value: Any, maximum: int) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise CommandError('INVALID_ARGUMENT', f'index must be in [0, {maximum}]')
    return value


def apply_commands(scene: SceneIR, commands: Sequence[dict[str, Any]]) -> SceneIR:
    """Apply a bounded batch atomically in memory, preserving scene revision.

    All commands are applied to a defensive copy. If one fails, no partial
    SceneIR is returned and the input scene remains unchanged.
    """
    if not isinstance(commands, (list, tuple)) or not 1 <= len(commands) <= MAX_COMMANDS:
        raise CommandError('INVALID_ARGUMENT', f'Command count must be 1..{MAX_COMMANDS}')
    doc = scene.to_dict()
    for position, command in enumerate(commands):
        try:
            _apply_one(doc, command)
            # Recheck all scene invariants after every edit, not just at the end.
            SceneIR.parse(doc)
        except CommandError:
            raise
        except (ValueError, TypeError, KeyError) as exc:
            raise CommandError('INVALID_ARGUMENT', f'command[{position}]: {exc}') from exc
    return SceneIR.parse(doc)


def _apply_one(doc: dict, command: Any) -> None:
    _require_fields(command, {'op', 'target', 'args'}, {'preconditions'})
    op = command['op']
    if op not in SUPPORTED_OPS:
        raise CommandError('UNSUPPORTED_CAPABILITY', f'Unsupported command: {op!r}')
    args = command['args']
    if not isinstance(args, dict):
        raise CommandError('INVALID_ARGUMENT', 'args must be an object')
    pre = command.get('preconditions', {})
    _require_fields(pre, set(), {'scene_revision', 'old_value'})
    if 'scene_revision' in pre and (type(pre['scene_revision']) is not int or pre['scene_revision'] != doc['revision']):
        raise CommandError('REVISION_CONFLICT', 'Command scene_revision does not match staged revision')
    node_id = _target(command)
    nodes = _node_map(doc['root'])
    if node_id not in nodes:
        raise CommandError('NOT_FOUND', f'Node not found: {node_id}')
    node, parent = nodes[node_id]

    if op == 'node.create':
        _require_fields(args, {'new_id', 'type', 'name'}, {'properties', 'tags', 'index'})
        require_id(args['new_id'], 'node')
        if args['new_id'] in nodes:
            raise CommandError('INVALID_ARGUMENT', 'Duplicate new_id')
        if not isinstance(args['name'], str) or not args['name'].strip():
            raise CommandError('INVALID_ARGUMENT', 'New node name must be nonempty')
        if 'old_value' in pre:
            raise CommandError('INVALID_ARGUMENT', 'old_value precondition not valid for node.create')
        props = validate_properties(args['type'], args.get('properties', {}))
        tags = args.get('tags', [])
        new_node = {'node_id': args['new_id'], 'type': args['type'], 'name': args['name'],
                    'properties': props, 'tags': deepcopy(tags), 'script_ref': None, 'children': []}
        index = _strict_index(args.get('index', len(node['children'])), len(node['children']))
        node['children'].insert(index, new_node)
    elif op == 'node.delete':
        _require_fields(args, set(), {'cascade'})
        if parent is None:
            raise CommandError('INVALID_ARGUMENT', 'Root node cannot be deleted')
        cascade = args.get('cascade', False)
        if type(cascade) is not bool:
            raise CommandError('INVALID_ARGUMENT', 'cascade must be boolean')
        if node['children'] and not cascade:
            raise CommandError('PRECONDITION_FAILED', 'Nonempty node requires cascade=true')
        if 'old_value' in pre:
            raise CommandError('INVALID_ARGUMENT', 'old_value not valid for node.delete')
        parent['children'].remove(node)
    elif op == 'node.reparent':
        _require_fields(args, {'new_parent_id'}, {'index'})
        require_id(args['new_parent_id'], 'node')
        if parent is None:
            raise CommandError('INVALID_ARGUMENT', 'Cannot reparent root')
        if args['new_parent_id'] not in nodes:
            raise CommandError('NOT_FOUND', 'New parent not found')
        ancestor = nodes[args['new_parent_id']][0]
        if ancestor is node or any(child['node_id'] == ancestor['node_id'] for child in _walk_children(node)):
            raise CommandError('INVALID_ARGUMENT', 'Reparent would create a cycle')
        if 'old_value' in pre and pre['old_value'] != parent['node_id']:
            raise CommandError('PRECONDITION_FAILED', 'Previous parent changed')
        target_children = ancestor['children']
        # Same-parent move indexes refer to the final child order after removal.
        maximum = len(target_children) - (1 if ancestor is parent else 0)
        index = _strict_index(args.get('index', maximum), maximum)
        parent['children'].remove(node)
        target_children.insert(index, node)
    elif op == 'node.rename':
        _require_fields(args, {'new_name'})
        if not isinstance(args['new_name'], str) or not args['new_name'].strip():
            raise CommandError('INVALID_ARGUMENT', 'new_name must be nonempty')
        if 'old_value' in pre and pre['old_value'] != node['name']:
            raise CommandError('PRECONDITION_FAILED', 'Previous name changed')
        node['name'] = args['new_name']
    elif op in ('node.tag.add', 'node.tag.remove'):
        _require_fields(args, {'tag'})
        tag = args['tag']
        if not isinstance(tag, str) or not tag:
            raise CommandError('INVALID_ARGUMENT', 'tag must be nonempty')
        present = tag in node['tags']
        if 'old_value' in pre and (type(pre['old_value']) is not bool or pre['old_value'] != present):
            raise CommandError('PRECONDITION_FAILED', 'Tag membership changed')
        if op.endswith('.add') and not present:
            node['tags'].append(tag)
        elif op.endswith('.remove') and present:
            node['tags'].remove(tag)
    elif op == 'property.set':
        _require_fields(args, {'path', 'value'})
        path = args['path']
        if not isinstance(path, str) or not path.startswith('properties.') or path.count('.') != 1:
            raise CommandError('INVALID_ARGUMENT', 'Only direct properties.<field> paths supported')
        field = path.split('.', 1)[1]
        canonical = validate_properties(node['type'], node['properties'])
        if field not in canonical:
            raise CommandError('INVALID_ARGUMENT', f'Unknown property {field}')
        if 'old_value' in pre and pre['old_value'] != canonical[field]:
            raise CommandError('PRECONDITION_FAILED', 'Previous property value changed')
        canonical[field] = deepcopy(args['value'])
        node['properties'] = validate_properties(node['type'], canonical)


def _walk_children(node: dict):
    stack = list(node['children'])
    while stack:
        child = stack.pop()
        yield child
        stack.extend(child['children'])
