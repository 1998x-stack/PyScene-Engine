"""Pygame adapter, imported only when a graphics window is actually launched."""
from __future__ import annotations
from pathlib import Path
from .node import ColorRect2D, Sprite2D, Label2D, Node2D


class PygameRenderer:
    def __init__(self, project_dir: Path):
        import pygame
        self.pg = pygame
        self.project_dir = project_dir.resolve()
        self._images: dict[str, object] = {}
        self._fonts: dict[int, object] = {}

    def _load_image(self, asset_path: str):
        if not asset_path:
            return None
        resolved = (self.project_dir / asset_path).resolve()
        if not resolved.is_relative_to(self.project_dir):
            raise ValueError('Asset path escapes project directory')
        key = str(resolved)
        if key not in self._images:
            self._images[key] = self.pg.image.load(key).convert_alpha()
        return self._images[key]

    def draw(self, canvas, tree) -> None:
        pg = self.pg
        canvas.fill((22, 27, 42))
        visible = [n for n in tree.nodes()
                   if isinstance(n, (ColorRect2D, Sprite2D, Label2D)) and n.globally_visible]
        # Python sort is stable, so equal z-index retains scene-tree order.
        visible.sort(key=lambda n: n.z_index)
        for node in visible:
            x, y = node.global_position
            if isinstance(node, ColorRect2D):
                pg.draw.rect(canvas, node.color, pg.Rect(round(x), round(y),
                             round(node.width), round(node.height)), border_radius=5)
            elif isinstance(node, Sprite2D):
                image = self._load_image(node.texture)
                if image is not None:
                    image = pg.transform.smoothscale(image, (max(1, int(node.width)),
                                                              max(1, int(node.height))))
                    canvas.blit(image, (round(x), round(y)))
            elif isinstance(node, Label2D):
                if node.font_size not in self._fonts:
                    self._fonts[node.font_size] = pg.font.SysFont('arial', node.font_size)
                surface = self._fonts[node.font_size].render(node.text, True, node.color)
                canvas.blit(surface, (round(x), round(y)))
