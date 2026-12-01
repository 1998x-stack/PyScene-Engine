"""Discoverable, strict schemas for serializable builtin nodes.

Only registered properties are instantiated. Unrecognized fields are errors.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
from typing import Any

@dataclass(frozen=True)
class PropertySpec:
    kind: str
    default: Any
    minimum: float | None = None
    maximum: float | None = None

    def describe(self) -> dict[str, Any]:
        result = {'type': self.kind, 'default': self.default}
        if self.minimum is not None:
            result['minimum'] = self.minimum
        if self.maximum is not None:
            result['maximum'] = self.maximum
        return result

    def validate(self, value: Any, path: str) -> None:
        if self.kind == 'number':
            valid = type(value) in (int, float) and math.isfinite(value)
        elif self.kind == 'integer':
            valid = type(value) is int
        elif self.kind == 'boolean':
            valid = type(value) is bool
        elif self.kind == 'string':
            valid = isinstance(value, str)
        elif self.kind == 'rgb':
            valid = (isinstance(value, (tuple, list)) and len(value) == 3
                     and all(type(x) is int and 0 <= x <= 255 for x in value))
        else:
            raise AssertionError(f'Unrecognized schema kind {self.kind}')
        if not valid:
            raise ValueError(f'Invalid {path}: expected {self.kind}, got {value!r}')
        if self.kind in ('number', 'integer'):
            if self.minimum is not None and value < self.minimum:
                raise ValueError(f'Invalid {path}: must be >= {self.minimum}')
            if self.maximum is not None and value > self.maximum:
                raise ValueError(f'Invalid {path}: must be <= {self.maximum}')


_COMMON_2D = {
    'x': PropertySpec('number', 0), 'y': PropertySpec('number', 0),
    'visible': PropertySpec('boolean', True), 'z_index': PropertySpec('integer', 0),
}
_RECT = {'width': PropertySpec('number', 32, minimum=0.01),
         'height': PropertySpec('number', 32, minimum=0.01)}
_RGB_BLUE = PropertySpec('rgb', [90, 180, 230])
_RGB_WHITE = PropertySpec('rgb', [240, 240, 245])
_SCHEMA: dict[str, dict[str, PropertySpec]] = {
    'Node': {},
    'Node2D': dict(_COMMON_2D),
    'ColorRect2D': {**_COMMON_2D, **_RECT, 'color': _RGB_BLUE},
    'Sprite2D': {**_COMMON_2D, **_RECT, 'texture': PropertySpec('string', '')},
    'Label2D': {**_COMMON_2D, 'text': PropertySpec('string', ''),
                'font_size': PropertySpec('integer', 24, minimum=1), 'color': _RGB_WHITE},
}


def describe_type(type_name: str) -> dict[str, Any]:
    if type_name not in _SCHEMA:
        raise ValueError(f'Unknown node type: {type_name!r}')
    return {'type_id': f'pyscene.{type_name}',
            'properties': {key: spec.describe() for key, spec in _SCHEMA[type_name].items()}}


def list_types() -> list[str]:
    return sorted(_SCHEMA)


def validate_properties(type_name: str, properties: dict[str, Any]) -> dict[str, Any]:
    if type_name not in _SCHEMA:
        raise ValueError(f'Unknown node type: {type_name!r}')
    if not isinstance(properties, dict):
        raise ValueError('properties must be an object')
    fields = _SCHEMA[type_name]
    extra = properties.keys() - fields.keys()
    if extra:
        raise ValueError(f'Unknown properties for {type_name}: {sorted(extra)}')
    for field, value in properties.items():
        fields[field].validate(value, f'{type_name}.{field}')
    # Fill known defaults for a canonical, complete SceneIR.
    return {field: list(value) if isinstance(value, tuple) else value
            for field, value in ((k, properties.get(k, spec.default)) for k, spec in fields.items())}
