"""Intentionally small scene editor: select, drag, add, delete, inspect, save/play."""
from __future__ import annotations
from .node import Node, Node2D, ColorRect2D, Sprite2D


class SceneEditor:
    def __init__(self, engine):
        self.engine = engine
        self.selected: Node2D | None = None
        self.dragging = False
        self.drag_offset = (0.0, 0.0)
        self.status = 'Edit scene · press F5 to run'
        self._palette = [(89, 177, 231), (248, 190, 72), (113, 221, 165), (228, 112, 151)]

    def _rows(self):
        rows = []
        def visit(node, depth):
            rows.append((node, min(depth, 6)))
            for child in node.children:
                visit(child, depth + 1)
        visit(self.engine.tree.root, 0)
        return rows

    def _pick(self, x, y):
        nodes = [n for n in self.engine.tree.nodes()
                 if isinstance(n, (ColorRect2D, Sprite2D)) and n.globally_visible]
        # Last-drawn (z-order + stable original order) is topmost.
        nodes.sort(key=lambda node: node.z_index)
        for node in reversed(nodes):
            gx, gy, width, height = node.global_rect
            if gx <= x < gx + width and gy <= y < gy + height:
                return node
        return None

    def _add_box(self):
        names = {node.name for node in self.engine.tree.nodes()}
        index = 1
        while f'Rect_{index}' in names:
            index += 1
        node = ColorRect2D(name=f'Rect_{index}', x=360, y=240,
                           width=64, height=52, color=(89, 177, 231))
        self.engine.tree.root.add_child(node)
        self.selected = node
        self.status = f'Added {node.name} · Ctrl+S to save'

    def _local_from_global(self, node, global_x, global_y):
        if isinstance(node.parent, Node2D):
            px, py = node.parent.global_position
            return global_x - px, global_y - py
        return global_x, global_y

    def handle_event(self, event):
        import pygame as pg
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            x, y = event.pos
            if x < self.engine.width:
                self.selected = self._pick(x, y)
                if self.selected is not None:
                    gx, gy = self.selected.global_position
                    self.drag_offset = (x - gx, y - gy)
                    self.dragging = True
            else:
                panel_x = x - self.engine.width
                if 0 <= panel_x < 300 and 110 <= y < 290:
                    idx = (y - 110) // 18
                    rows = self._rows()
                    if idx < len(rows):
                        candidate = rows[idx][0]
                        self.selected = candidate if isinstance(candidate, Node2D) else None
        elif event.type == pg.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
        elif event.type == pg.MOUSEMOTION and self.dragging and self.selected:
            x, y = event.pos
            if x < self.engine.width:
                x, y = self._local_from_global(self.selected, x - self.drag_offset[0],
                                               y - self.drag_offset[1])
                self.selected.x = round(x)
                self.selected.y = round(y)
        elif event.type == pg.KEYDOWN:
            if event.key == pg.K_s and (event.mod & pg.KMOD_CTRL):
                self.engine.save()
                self.status = 'Saved scene.json'
                return
            if event.key == pg.K_n:
                self._add_box()
                return
            if event.key in (pg.K_DELETE, pg.K_BACKSPACE):
                if self.selected and self.selected.parent:
                    name = self.selected.name
                    self.selected.parent.remove_child(self.selected)
                    self.selected = None
                    self.status = f'Deleted {name} · Ctrl+S to save'
                return
            if event.key == pg.K_ESCAPE:
                self.selected = None
                return
            if self.selected is not None:
                move = 10 if event.mod & pg.KMOD_SHIFT else 1
                if event.key == pg.K_LEFT:
                    self.selected.x -= move
                elif event.key == pg.K_RIGHT:
                    self.selected.x += move
                elif event.key == pg.K_UP:
                    self.selected.y -= move
                elif event.key == pg.K_DOWN:
                    self.selected.y += move
                elif event.key == pg.K_c and isinstance(self.selected, ColorRect2D):
                    try:
                        idx = self._palette.index(self.selected.color)
                    except ValueError:
                        idx = -1
                    self.selected.color = self._palette[(idx + 1) % len(self._palette)]

    def draw(self, screen, playing):
        import pygame as pg
        w, h = self.engine.width, self.engine.height
        panel = pg.Rect(w, 0, 300, h)
        pg.draw.rect(screen, (29, 36, 54), panel)
        pg.draw.line(screen, (76, 86, 111), (w, 0), (w, h), 2)
        font = pg.font.SysFont('arial', 15)
        bold = pg.font.SysFont('arial', 18, bold=True)
        small = pg.font.SysFont('arial', 13)

        def text(label, x, y, color=(220, 228, 240), face=None):
            screen.blit((face or font).render(str(label), True, color), (x, y))

        text('PyScene Engine 0.1', w + 16, 16, (105, 195, 255), bold)
        text('PLAY' if playing else 'EDIT', w + 16, 46,
             (112, 234, 169) if playing else (254, 202, 96), bold)
        text('F5: stop' if playing else 'F5: save and play', w + 90, 49)
        pg.draw.line(screen, (70, 78, 102), (w + 12, 84), (w + 288, 84))
        text('SCENE TREE', w + 16, 91, (153, 170, 199), small)
        for idx, (node, depth) in enumerate(self._rows()[:10]):
            y = 110 + idx * 18
            if node is self.selected and not playing:
                pg.draw.rect(screen, (57, 81, 120), (w + 8, y - 1, 285, 17), border_radius=3)
            label = ('  ' * depth) + node.name
            text(label[:31], w + 14, y, (239, 243, 250) if node is self.selected else (187, 202, 218), small)
        pg.draw.line(screen, (70, 78, 102), (w + 12, 307), (w + 288, 307))
        text('INSPECTOR', w + 16, 316, (153, 170, 199), small)
        if self.selected is not None and not playing:
            n = self.selected
            text(f'Type: {type(n).__name__}', w + 16, 340, face=small)
            text(f'Name: {n.name}', w + 16, 360, face=small)
            text(f'Position: ({n.x:.0f}, {n.y:.0f})', w + 16, 380, face=small)
            if isinstance(n, (ColorRect2D, Sprite2D)):
                text(f'Size: {n.width:.0f} x {n.height:.0f}', w + 16, 400, face=small)
            if n.script_name:
                text(f'Script: {n.script_name}', w + 16, 420, face=small)
        else:
            text('Click a rectangle to select', w + 16, 343, face=small)
        pg.draw.line(screen, (70, 78, 102), (w + 12, h - 108), (w + 288, h - 108))
        text('N add  |  Del remove  |  C color', w + 16, h - 98, face=small)
        text('Drag move  |  Arrows nudge', w + 16, h - 78, face=small)
        text('Ctrl+S save  |  Shift+Arrow 10px', w + 16, h - 58, face=small)
        text(self.status[:42], w + 16, h - 31, (139, 221, 167), small)

        if not playing:
            for x in range(0, w, 40):
                pg.draw.line(screen, (34, 43, 60), (x, 0), (x, h))
            for y in range(0, h, 40):
                pg.draw.line(screen, (34, 43, 60), (0, y), (w, y))
            if isinstance(self.selected, (ColorRect2D, Sprite2D)):
                x, y, rw, rh = self.selected.global_rect
                pg.draw.rect(screen, (255, 215, 112),
                             pg.Rect(round(x) - 2, round(y) - 2, round(rw) + 4,
                                     round(rh) + 4), width=2, border_radius=4)
