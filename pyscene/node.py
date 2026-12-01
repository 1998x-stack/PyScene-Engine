"""Scene graph nodes: structural identity, spatial hierarchy, lifecycle."""
from __future__ import annotations
from collections.abc import Iterator
from typing import TYPE_CHECKING
from .domain.ids import new_id, require_id
if TYPE_CHECKING:
    from .tree import SceneTree
    from .behavior import Behavior

NODE_TYPES: dict[str, type['Node']] = {}


def node_type(cls: type['Node']) -> type['Node']:
    if cls.__name__ in NODE_TYPES:
        raise ValueError(f"Node type already registered: {cls.__name__}")
    NODE_TYPES[cls.__name__] = cls
    return cls


@node_type
class Node:
    SERIAL_FIELDS: tuple[str, ...] = ()

    def __init__(self, name: str = 'Node', groups: list[str] | None = None,
                 node_id: str | None = None) -> None:
        self.node_id = require_id(node_id, 'node') if node_id is not None else new_id('node')
        self.name = str(name)
        self.groups = list(groups or [])
        self.parent: Node | None = None
        self.children: list[Node] = []
        self.tree: SceneTree | None = None
        self.script: Behavior | None = None
        self.script_name: str | None = None
        self._inside_tree = False
        self._ready_called = False
        self._queued_free = False

    def add_child(self, child: 'Node') -> 'Node':
        if not isinstance(child, Node):
            raise TypeError('child must be a Node')
        if child.parent is not None or child.tree is not None:
            raise ValueError('Detach child before reparenting')
        if child is self or self._is_descendant_of(child):
            raise ValueError('Cycle detected in scene graph')
        root = self
        while root.parent is not None:
            root = root.parent
        known = {n.node_id for n in root.walk()}
        subtree = [n.node_id for n in child.walk()]
        if len(subtree) != len(set(subtree)) or known.intersection(subtree):
            raise ValueError('Duplicate node_id in scene graph')
        child.parent = self
        self.children.append(child)
        if self.tree is not None:
            self.tree._activate(child)
        return child

    def _is_descendant_of(self, candidate: 'Node') -> bool:
        cursor = self.parent
        while cursor is not None:
            if cursor is candidate:
                return True
            cursor = cursor.parent
        return False

    def remove_child(self, child: 'Node') -> None:
        if child not in self.children:
            raise ValueError('Node is not a direct child')
        if self.tree is not None:
            self.tree._deactivate(child)
        self.children.remove(child)
        child.parent = None

    def queue_free(self) -> None:
        if self.tree is None:
            if self.parent is not None:
                self.parent.remove_child(self)
            return
        if self is self.tree.root:
            raise ValueError('Cannot free the active root node')
        self._queued_free = True
        self.tree._queue_free(self)

    def get_tree(self) -> 'SceneTree':
        if self.tree is None:
            raise RuntimeError(f'Node {self.name!r} is not inside a scene tree')
        return self.tree

    def walk(self) -> Iterator['Node']:
        yield self
        for child in tuple(self.children):
            yield from child.walk()

    def find(self, name: str) -> 'Node | None':
        return next((node for node in self.walk() if node.name == name), None)

    def _enter_tree(self) -> None:
        pass

    def _ready(self) -> None:
        pass

    def _process(self, delta: float) -> None:
        pass

    def _physics_process(self, delta: float) -> None:
        pass

    def _exit_tree(self) -> None:
        pass


@node_type
class Node2D(Node):
    SERIAL_FIELDS = ('x', 'y', 'visible', 'z_index')

    def __init__(self, name: str = 'Node2D', x: float = 0, y: float = 0,
                 visible: bool = True, z_index: int = 0,
                 groups: list[str] | None = None, node_id: str | None = None) -> None:
        super().__init__(name, groups, node_id=node_id)
        self.x = float(x)
        self.y = float(y)
        self.visible = bool(visible)
        self.z_index = int(z_index)

    @property
    def global_position(self) -> tuple[float, float]:
        if isinstance(self.parent, Node2D):
            px, py = self.parent.global_position
            return self.x + px, self.y + py
        return self.x, self.y

    @property
    def globally_visible(self) -> bool:
        if not self.visible:
            return False
        if isinstance(self.parent, Node2D):
            return self.parent.globally_visible
        return True


@node_type
class ColorRect2D(Node2D):
    SERIAL_FIELDS = Node2D.SERIAL_FIELDS + ('width', 'height', 'color')

    def __init__(self, name: str = 'ColorRect2D', width: float = 32,
                 height: float = 32, color: tuple[int, int, int] | list[int] = (90, 180, 230),
                 **kwargs) -> None:
        super().__init__(name, **kwargs)
        self.width = float(width)
        self.height = float(height)
        self.color = tuple(int(c) for c in color)
        if len(self.color) != 3 or any(c < 0 or c > 255 for c in self.color):
            raise ValueError('color must be three RGB values in 0..255')

    @property
    def global_rect(self) -> tuple[float, float, float, float]:
        x, y = self.global_position
        return x, y, self.width, self.height


@node_type
class Sprite2D(Node2D):
    SERIAL_FIELDS = Node2D.SERIAL_FIELDS + ('width', 'height', 'texture')

    def __init__(self, name: str = 'Sprite2D', width: float = 32, height: float = 32,
                 texture: str = '', **kwargs) -> None:
        super().__init__(name, **kwargs)
        self.width = float(width)
        self.height = float(height)
        self.texture = texture

    @property
    def global_rect(self) -> tuple[float, float, float, float]:
        x, y = self.global_position
        return x, y, self.width, self.height


@node_type
class Label2D(Node2D):
    SERIAL_FIELDS = Node2D.SERIAL_FIELDS + ('text', 'font_size', 'color')

    def __init__(self, name: str = 'Label2D', text: str = '', font_size: int = 24,
                 color: tuple[int, int, int] | list[int] = (240, 240, 245), **kwargs) -> None:
        super().__init__(name, **kwargs)
        self.text = str(text)
        self.font_size = int(font_size)
        self.color = tuple(int(c) for c in color)
        if len(self.color) != 3:
            raise ValueError('Label color must contain three RGB values')
