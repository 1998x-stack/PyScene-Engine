"""Action-based input decoupled from keycode integers and pygame internals."""
from __future__ import annotations

DEFAULT_BINDINGS = {
    'left': ('left', 'a'),
    'right': ('right', 'd'),
    'up': ('up', 'w'),
    'down': ('down', 's'),
    'interact': ('space',),
}


class InputMap:
    def __init__(self, bindings: dict[str, tuple[str, ...]] | None = None) -> None:
        self.bindings = dict(bindings or DEFAULT_BINDINGS)
        self._down: set[str] = set()
        self._just_pressed: set[str] = set()

    def begin_frame(self) -> None:
        self._just_pressed.clear()

    def press(self, key: str) -> None:
        key = key.lower()
        if key not in self._down:
            self._just_pressed.add(key)
        self._down.add(key)

    def release(self, key: str) -> None:
        self._down.discard(key.lower())

    def is_action_down(self, action: str) -> bool:
        return any(k in self._down for k in self.bindings.get(action, ()))

    def is_action_just_pressed(self, action: str) -> bool:
        return any(k in self._just_pressed for k in self.bindings.get(action, ()))

    def clear(self) -> None:
        self._down.clear()
        self._just_pressed.clear()
