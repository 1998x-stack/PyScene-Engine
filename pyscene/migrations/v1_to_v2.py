"""Pure v1 -> v2 migration with deterministic, index-derived identifiers."""
from __future__ import annotations
import hashlib
import json
from typing import Any
from ..domain.ids import legacy_id
from ..domain.schema import validate_properties
from ..domain.scene_ir import SceneIR, MAX_DEPTH, MAX_NODES


def migrate_v1(document: dict[str, Any]) -> SceneIR:
    if not isinstance(document, dict) or set(document) != {'version', 'root'} or type(document['version']) is not int or document['version'] != 1:
        raise ValueError('Expected legacy scene document with version=1 and root')
    # A stable namespace for equivalent v1 content; no random IDs or filesystem dependence.
    raw = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    fingerprint = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    seen_count = 0

    def convert(source: dict[str, Any], path: tuple[int, ...], depth: int) -> dict[str, Any]:
        nonlocal seen_count
        seen_count += 1
        if seen_count > MAX_NODES or depth > MAX_DEPTH:
            raise ValueError('Scene size/depth limit exceeded')
        if not isinstance(source, dict):
            raise ValueError('Legacy node must be an object')
        kind = source.get('type')
        if not isinstance(kind, str):
            raise ValueError('Unknown node type')
        # Allowed fields derive from registered schema, not arbitrary constructor kwargs.
        from ..domain.schema import describe_type
        allowed_properties = describe_type(kind)['properties']
        allowed = {'type', 'name', 'groups', 'script', 'children', *allowed_properties.keys()}
        if source.keys() - allowed:
            raise ValueError(f'Unknown node fields (legacy): {sorted(source.keys() - allowed)}')
        name = source.get('name', kind)
        if not isinstance(name, str) or not name.strip():
            raise ValueError('Legacy node name must be nonempty')
        tags = source.get('groups', [])
        if not isinstance(tags, list) or any(not isinstance(x, str) or not x for x in tags) or len(set(tags)) != len(tags):
            raise ValueError('Invalid legacy groups')
        script = source.get('script')
        if script is not None and (not isinstance(script, str) or not script):
            raise ValueError('Invalid legacy script')
        children = source.get('children', [])
        if not isinstance(children, list):
            raise ValueError('Legacy children must be an array')
        properties = validate_properties(kind, {key: source[key] for key in allowed_properties if key in source})
        return {
            'node_id': legacy_id('node', fingerprint, path), 'type': kind, 'name': name,
            'properties': properties, 'tags': list(tags), 'script_ref': script,
            'children': [convert(child, path + (i,), depth + 1) for i, child in enumerate(children)],
        }
    root = convert(document['root'], (), 0)
    record = {'schema_version': 2, 'scene_id': legacy_id('scene', fingerprint, ()),
              'revision': 0, 'root': root}
    return SceneIR.parse(record)
