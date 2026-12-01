"""Registered game behaviors keep executable code out of JSON scene files."""
from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .node import Node

BEHAVIOR_TYPES: dict[str, type['Behavior']] = {}


class Behavior:
    def __init__(self, owner: 'Node') -> None:
        self.owner = owner

    def _ready(self) -> None:
        pass

    def _process(self, delta: float) -> None:
        pass

    def _physics_process(self, delta: float) -> None:
        pass

    def _exit_tree(self) -> None:
        pass


def behavior(key: str):
    def decorator(cls: type[Behavior]) -> type[Behavior]:
        if key in BEHAVIOR_TYPES:
            raise ValueError(f"Behavior already registered: {key}")
        if not issubclass(cls, Behavior):
            raise TypeError("Registered behavior must extend Behavior")
        BEHAVIOR_TYPES[key] = cls
        return cls
    return decorator
