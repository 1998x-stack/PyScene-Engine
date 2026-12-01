"""Optional local, off-screen PNG capture through the existing pygame renderer."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..tree import SceneTree


def capture_png(tree: "SceneTree", *, project_dir: str | Path,
                destination: str | Path, width: int = 800, height: int = 540) -> None:
    """Capture a frame without opening a visible window where SDL supports it."""
    if type(width) is not int or type(height) is not int or not 1 <= width <= 4096 or not 1 <= height <= 4096:
        raise ValueError("Capture size must be an integer between 1 and 4096 per axis")
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    try:
        import pygame
    except ImportError as exc:
        raise RuntimeError("PNG capture needs pygame-ce; core replay does not") from exc
    from ..render import PygameRenderer
    pygame.init()
    try:
        pygame.display.set_mode((1, 1), pygame.HIDDEN)
        surface = pygame.Surface((width, height))
        PygameRenderer(Path(project_dir)).draw(surface, tree)
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(surface, str(target))
    finally:
        pygame.quit()
