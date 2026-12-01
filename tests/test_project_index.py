import json
from pathlib import Path
import pytest
from pyscene.application import ProjectIndex
from pyscene.cli import migrate, main
from pyscene.scene import load_scene_ir
from pyscene.domain.schema import describe_type

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / 'examples/collect_gems/project.pyscene.json'
LEGACY = ROOT / 'tests/fixtures/legacy_simple.json'


def test_project_index_matches_example_no_imports():
    index = ProjectIndex(PROJECT)
    assert index.project_info()['node_count'] == 11
    gems = index.query(tag='gems', limit=3)
    assert gems['total'] == 5
    assert len(gems['nodes']) == 3
    assert gems['nodes'][0]['node_id'].startswith('node_')


def test_project_index_lookup_by_stable_id():
    index = ProjectIndex(PROJECT)
    player = index.query(node_type='ColorRect2D')['nodes'][0]
    assert index.node(player['node_id']) == player
    assert index.node('node_' + '0'*32) is None


def test_index_results_are_read_only_copies():
    index = ProjectIndex(PROJECT)
    row = index.query()['nodes'][0]
    row['properties']['x'] = 999
    row['tags'].append('poison')
    assert index.query()['nodes'][0]['properties']['x'] != 999
    assert 'poison' not in index.query()['nodes'][0]['tags']


def test_index_filters_and_pagination():
    index = ProjectIndex(PROJECT)
    first = index.query(offset=0, limit=2)
    second = index.query(offset=2, limit=2)
    assert len(first['nodes']) == len(second['nodes']) == 2
    assert first['nodes'][0]['node_id'] != second['nodes'][0]['node_id']
    assert index.query(path='/no/match')['total'] == 0
    assert index.query(tag='none')['nodes'] == []


@pytest.mark.parametrize('offset,limit', [(-1,10), (0,0), (0,201), (True,5), (0,False)])
def test_index_rejects_invalid_pagination(offset, limit):
    with pytest.raises(ValueError):
        ProjectIndex(PROJECT).query(offset=offset, limit=limit)


def test_manifest_rejects_parent_traversal(tmp_path):
    project = tmp_path / 'project'
    project.mkdir()
    outside = tmp_path / 'secret.json'
    outside.write_text('{}')
    source = json.loads(PROJECT.read_text())
    source['main_scene'] = '../secret.json'
    manifest = project / 'project.pyscene.json'
    manifest.write_text(json.dumps(source))
    with pytest.raises(ValueError, match='inside the project'):
        ProjectIndex(manifest)


def test_cli_migration_dry_run_then_write_backup(tmp_path):
    path = tmp_path / 'old.json'
    path.write_text(LEGACY.read_text())
    dry = migrate(path, write=False)
    assert dry['status'] == 'migration_needed' and not dry['written']
    assert not path.with_name(path.name + '.v1.bak').exists()
    written = migrate(path, write=True)
    assert written['status'] == 'migrated'
    assert path.with_name(path.name + '.v1.bak').read_text() == LEGACY.read_text()
    assert load_scene_ir(path).scene_id == dry['scene_id']
    assert migrate(path, write=True)['status'] == 'already_v2'


def test_migration_never_overwrites_backup(tmp_path):
    path = tmp_path / 'old.json'
    path.write_text(LEGACY.read_text())
    path.with_name(path.name + '.v1.bak').write_text('do-not-replace')
    with pytest.raises(FileExistsError):
        migrate(path, write=True)
    assert json.loads(path.read_text())['version'] == 1


def test_cli_json_output(capsys):
    assert main(['inspect', str(PROJECT), '--tag', 'gems', '--limit', '2']) == 0
    output = json.loads(capsys.readouterr().out)
    assert output['results']['total'] == 5
    assert len(output['results']['nodes']) == 2
    assert main(['schema', 'ColorRect2D']) == 0
    assert json.loads(capsys.readouterr().out)['properties']['width']['minimum'] > 0


def test_cli_returns_error_for_unsupported_schema(capsys):
    assert main(['schema', 'NotANode']) == 2
    assert 'error' in json.loads(capsys.readouterr().err)
