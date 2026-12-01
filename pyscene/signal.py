"""A tiny, synchronous signal system (local to a node/behavior)."""
from __future__ import annotations
from collections.abc import Callable


class Signal:
    def __init__(self) -> None:
        self._callbacks: list[Callable] = []

    def connect(self, callback: Callable) -> None:
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def disconnect(self, callback: Callable) -> None:
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def emit(self, *args, **kwargs) -> None:
        # Snapshot allows safe subscribe/unsubscribe while broadcasting.
        for callback in tuple(self._callbacks):
            callback(*args, **kwargs)
