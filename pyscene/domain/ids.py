"""Stable identifiers. Names and paths are not identities."""
from __future__ import annotations
import re
import uuid

_PATTERN = re.compile(r'^(node|scene|project)_[0-9a-f]{32}$')


def new_id(kind: str) -> str:
    if kind not in ('node', 'scene', 'project'):
        raise ValueError(f'Unknown ID kind: {kind}')
    return f'{kind}_{uuid.uuid4().hex}'


def require_id(value: str, kind: str) -> str:
    if not isinstance(value, str) or not _PATTERN.fullmatch(value) or not value.startswith(kind + '_'):
        raise ValueError(f'Invalid {kind} ID: {value!r}')
    return value


def legacy_id(kind: str, namespace: str, path: tuple[int, ...]) -> str:
    """Derive repeatable v1 IDs using a content-derived namespace and child indices."""
    if kind not in ('node', 'scene'):
        raise ValueError('Unsupported legacy ID kind')
    key = f'pyscene-v1:{namespace}:{kind}:{".".join(map(str, path))}'
    return f'{kind}_{uuid.uuid5(uuid.NAMESPACE_URL, key).hex}'
