from pathlib import Path
from pyscene import Engine
from pyscene.scene import load_scene, save_scene
from examples.collect_gems import scripts  # register behaviors


SCENE_PATH = Path(__file__).resolve().parents[1] / 'examples/collect_gems/scene.json'


def test_game_scene_bootstraps_and_moves(tmp_path):
    scene_file = tmp_path / 'scene.json'
    save_scene(scene_file, load_scene(SCENE_PATH))
    engine = Engine(scene_file)
    player = engine.tree.find('Player')
    hud = engine.tree.find('ScoreLabel')
    assert '0/5' in hud.text
    x0 = player.x
    engine.input.press('right')
    assert engine.advance(1.0 / 60.0) == 1
    assert player.x > x0
    engine.input.release('right')
    engine.reload()
    assert engine.tree.find('Player').x == x0


def test_gem_collision_updates_hud_and_removes_node(tmp_path):
    scene_file = tmp_path / 'scene.json'
    save_scene(scene_file, load_scene(SCENE_PATH))
    engine = Engine(scene_file)
    player = engine.tree.find('Player')
    gem = engine.tree.find('Gem1')
    player.x, player.y = gem.x, gem.y
    engine.advance(1.0 / 60)
    assert engine.tree.find('Gem1') is None
    assert '1/5' in engine.tree.find('ScoreLabel').text


def test_fixed_step_catchup_cap(tmp_path):
    scene_file = tmp_path / 'scene.json'
    save_scene(scene_file, load_scene(SCENE_PATH))
    engine = Engine(scene_file, max_substeps=5)
    assert engine.advance(0.5) == 5
    assert engine.accumulator <= engine.fixed_delta
