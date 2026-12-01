"""Demo gameplay: movement, overlap detection, events and game HUD."""
from __future__ import annotations
from math import hypot, sin
from pyscene import Behavior, Signal, behavior, overlaps


@behavior('player_controller')
class PlayerController(Behavior):
    def __init__(self, owner):
        super().__init__(owner)
        self.speed = 220.0
        self.collected = Signal()

    def _physics_process(self, delta):
        keys = self.owner.get_tree().input
        dx = int(keys.is_action_down('right')) - int(keys.is_action_down('left'))
        dy = int(keys.is_action_down('down')) - int(keys.is_action_down('up'))
        distance = hypot(dx, dy)
        if distance > 0:
            self.owner.x += dx / distance * self.speed * delta
            self.owner.y += dy / distance * self.speed * delta
        self.owner.x = max(0, min(800 - self.owner.width, self.owner.x))
        self.owner.y = max(0, min(540 - self.owner.height, self.owner.y))
        for gem in self.owner.get_tree().group('gems'):
            if overlaps(self.owner, gem):
                gem.queue_free()
                self.collected.emit(gem.name)


@behavior('game_manager')
class GameManager(Behavior):
    def __init__(self, owner):
        super().__init__(owner)
        self.count = 0
        self.total = 0
        self.label = None

    def _ready(self):
        tree = self.owner.get_tree()
        player = tree.find('Player')
        self.label = tree.find('ScoreLabel')
        self.total = len(tree.group('gems'))
        if player is None or player.script is None or self.label is None:
            raise RuntimeError('Demo requires Player and ScoreLabel nodes')
        player.script.collected.connect(self._on_collected)
        self._update_label()

    def _on_collected(self, gem_name):
        self.count += 1
        self._update_label()

    def _update_label(self):
        if self.count == self.total:
            self.label.text = f'All {self.total} gems collected!  F5 to edit'
        else:
            self.label.text = f'Gems: {self.count}/{self.total}   |   WASD / arrows to move'


@behavior('gem_float')
class GemFloat(Behavior):
    def __init__(self, owner):
        super().__init__(owner)
        self.phase = sum(ord(c) for c in owner.name) / 20.0
        self.base_y = owner.y
        self.elapsed = 0.0

    def _process(self, delta):
        self.elapsed += delta
        self.owner.y = self.base_y + 3.5 * sin(self.elapsed * 3.0 + self.phase)
