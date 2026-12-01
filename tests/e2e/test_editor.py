"""SDL dummy smoke, runs on CI with pygame-ce installed.

This does NOT replace desktop/manual UI and rendering verification.
"""
import json
import pytest
from pathlib import Path
from pyscene import Engine
from pyscene.scene import save_scene, load_scene
from examples.collect_gems import scripts  # registers trusted demo behaviors

ORIGIN = Path(__file__).resolve().parents[2] / 'examples/collect_gems/scene.json'


def test_editor_f5_play_stop_saves_and_quits(tmp_path, monkeypatch):
    pg = pytest.importorskip('pygame', reason='pygame-ce not present in local environment')
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    destination = tmp_path / 'scene.json'
    save_scene(destination, load_scene(ORIGIN))
    revision = json.loads(destination.read_text())['revision']
    game = Engine(destination, width=800, height=540)
    f5 = pg.event.Event(pg.KEYDOWN, key=pg.K_F5, mod=0)
    quit_event = pg.event.Event(pg.QUIT)
    frames = [[f5], [f5], [quit_event]]
    monkeypatch.setattr(pg.event, 'get', lambda: frames.pop(0) if frames else [quit_event])
    game.run(editor=True)
    assert json.loads(destination.read_text())['revision'] > revision
    assert game.tree.root.name == 'Game'
