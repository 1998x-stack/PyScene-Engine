"""Godot-inspired SceneTree with child-first ready and deferred deletion."""
from __future__ import annotations
from .node import Node


class SceneTree:
    def __init__(self, root: Node, input_map=None) -> None:
        self.root = root
        self.input = input_map  # Injected before _ready; never a global singleton.
        self._pending_free: list[Node] = []
        self._activate(root)

    def _activate(self, root: Node) -> None:
        def enter(node: Node) -> None:
            node.tree = self
            node._inside_tree = True
            node._queued_free = False
            node._enter_tree()
            for child in tuple(node.children):
                enter(child)

        def ready(node: Node) -> None:
            for child in tuple(node.children):
                ready(child)
            if not node._ready_called:
                node._ready_called = True
                node._ready()
                if node.script is not None:
                    node.script._ready()

        enter(root)
        ready(root)

    def _deactivate(self, root: Node) -> None:
        for child in tuple(root.children):
            self._deactivate(child)
        if root.script is not None:
            root.script._exit_tree()
        root._exit_tree()
        root._inside_tree = False
        root._ready_called = False
        root._queued_free = False
        root.tree = None

    def _queue_free(self, node: Node) -> None:
        if node not in self._pending_free:
            self._pending_free.append(node)

    def flush(self) -> None:
        pending = self._pending_free
        self._pending_free = []
        for node in pending:
            if node.tree is self and node.parent is not None:
                node.parent.remove_child(node)

    def nodes(self) -> tuple[Node, ...]:
        return tuple(node for node in self.root.walk() if node._inside_tree and not node._queued_free)

    def group(self, name: str) -> tuple[Node, ...]:
        return tuple(n for n in self.nodes() if name in n.groups)

    def find(self, name: str) -> Node | None:
        return next((n for n in self.nodes() if n.name == name), None)

    def physics_process(self, delta: float) -> None:
        for node in self.nodes():
            if not node._inside_tree or node._queued_free:
                continue
            node._physics_process(delta)
            if node.script is not None:
                node.script._physics_process(delta)
        self.flush()

    def process(self, delta: float) -> None:
        for node in self.nodes():
            if not node._inside_tree or node._queued_free:
                continue
            node._process(delta)
            if node.script is not None:
                node.script._process(delta)
        self.flush()

    def replace_root(self, root: Node) -> None:
        self._deactivate(self.root)
        self._pending_free = []
        self.root = root
        self._activate(root)
