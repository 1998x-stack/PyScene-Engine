"""Engine: one authoritative SceneTree, fixed physics ticks, editor/runtime switch."""
from __future__ import annotations
from pathlib import Path
from .scene import load_scene, save_scene
from .tree import SceneTree
from .input import InputMap


class Engine:
    def __init__(self, scene_path: str | Path, width: int = 800, height: int = 540,
                 physics_fps: int = 60, max_substeps: int = 5):
        self.scene_path = Path(scene_path).resolve()
        self.project_dir = self.scene_path.parent
        self.width, self.height = width, height
        self.fixed_delta = 1.0 / physics_fps
        self.max_substeps = max_substeps
        self.accumulator = 0.0
        self.input = InputMap()
        self.tree = SceneTree(load_scene(self.scene_path), input_map=self.input)

    def reload(self) -> None:
        # Input is already initialized, so _ready() hooks can safely access it.
        self.tree.replace_root(load_scene(self.scene_path))
        self.accumulator = 0.0
        self.input.clear()

    def save(self) -> None:
        save_scene(self.scene_path, self.tree.root)

    def advance(self, delta: float) -> int:
        """One render frame worth of simulation; returns number of fixed ticks."""
        self.accumulator += min(max(0.0, delta), 0.25)
        steps = 0
        while self.accumulator >= self.fixed_delta and steps < self.max_substeps:
            self.tree.physics_process(self.fixed_delta)
            self.accumulator -= self.fixed_delta
            steps += 1
        if steps == self.max_substeps:
            # Drop excess backlog to avoid spiral of death after stalls.
            self.accumulator = min(self.accumulator, self.fixed_delta)
        self.tree.process(min(max(0.0, delta), 0.25))
        return steps

    def run(self, editor: bool = True) -> None:
        try:
            import pygame
        except ImportError as exc:
            raise RuntimeError('Install pygame-ce first: pip install -e .') from exc
        from .render import PygameRenderer
        from .editor import SceneEditor

        pygame.init()
        try:
            panel_w = 300 if editor else 0
            screen = pygame.display.set_mode((self.width + panel_w, self.height))
            pygame.display.set_caption('PyScene Engine · F5 Play/Stop · Ctrl+S Save')
            clock = pygame.time.Clock()
            renderer = PygameRenderer(self.project_dir)
            scene_editor = SceneEditor(self) if editor else None
            playing = not editor
            running = True
            while running:
                self.input.begin_frame()
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                        continue
                    if scene_editor and event.type == pygame.KEYDOWN and event.key == pygame.K_F5:
                        if not playing:
                            self.save()  # Play uses the just-edited scene.
                        self.reload()
                        playing = not playing
                        scene_editor.selected = None
                        continue
                    if scene_editor and not playing:
                        scene_editor.handle_event(event)
                    elif playing:
                        if event.type == pygame.KEYDOWN:
                            self.input.press(pygame.key.name(event.key))
                        elif event.type == pygame.KEYUP:
                            self.input.release(pygame.key.name(event.key))
                delta = clock.tick(60) / 1000.0
                if playing:
                    self.advance(delta)
                canvas = screen.subsurface(pygame.Rect(0, 0, self.width, self.height))
                renderer.draw(canvas, self.tree)
                if scene_editor:
                    scene_editor.draw(screen, playing)
                pygame.display.flip()
        finally:
            pygame.quit()
