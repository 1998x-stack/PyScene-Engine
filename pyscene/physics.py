"""MVP overlap queries only. No rigidbody or collision resolution promised."""
from __future__ import annotations
from .node import ColorRect2D, Sprite2D


def overlaps(a: ColorRect2D | Sprite2D, b: ColorRect2D | Sprite2D) -> bool:
    ax, ay, aw, ah = a.global_rect
    bx, by, bw, bh = b.global_rect
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by
