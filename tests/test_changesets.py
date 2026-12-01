"""P2 transactional change validation, CAS, retries and recovery."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import random

import pytest

from pyscene.application.changesets import ChangeSet, structural_diff
from pyscene.application.scene_store import SceneStore, StoreError, _hash, _wire, _atomic_write
from pyscene.domain.commands import CommandError, apply_commands
from pyscene.domain.ids import new_id
from pyscene.domain.scene_ir import SceneIR
from pyscene.scene import load_scene_ir


ROOT = Path(__file__).parents[1]


def example() -> SceneIR:
    return load_scene_ir(ROOT / 'examples/collect_gems/scene.json')


def command(op, node_id, args, pre=None):
    result = {'op': op, 'target': {'node_id': node_id}, 'args': args}
    if pre is not None:
        result['preconditions'] = pre
    return result


def create_store(tmp_path, permission=lambda actor, action: True):
    scene = example()
    scene_path = tmp_path / 'scene.json'
    scene_path.write_text(json.dumps(scene.to_dict()))
    manifest = {'manifest_version': 1, 'project_id': new_id('project'), 'name': 'test',
                'main_scene': 'scene.json', 'scene_schema_version': 2, 'engine_backend': 'pyscene'}
    manifest_path = tmp_path / 'project.pyscene.json'
    manifest_path.write_text(json.dumps(manifest))
    return SceneStore(manifest_path, authorize=permission)


def test_mutations_never_change_input():
    scene = example()
    before = scene.to_dict()
    change = ChangeSet(scene, 'alice')
    root_id = scene.root['node_id']
    child = scene.root['children'][0]
    change.apply([command('node.rename', child['node_id'], {'new_name': 'Header'}),
                  command('property.set', child['node_id'], {'path': 'properties.x', 'value': 42},
                          {'old_value': child['properties']['x'], 'scene_revision': 0}),
                  command('node.tag.add', root_id, {'tag': 'modified'})])
    assert scene.to_dict() == before
    assert change.staged.root['children'][0]['name'] == 'Header'
    assert change.staged.root['children'][0]['properties']['x'] == 42
    assert change.staged.revision == scene.revision
    assert len(change.diff()) == 2


def test_bulk_failure_is_all_or_nothing():
    scene = example()
    change = ChangeSet(scene, 'alice')
    child_id = scene.root['children'][0]['node_id']
    with pytest.raises(CommandError):
        change.apply([command('node.rename', child_id, {'new_name': 'Okay'}),
                      command('property.set', child_id, {'path': 'properties.__dict__', 'value': 5})])
    assert change.staged.to_dict() == scene.to_dict()
    assert change.commands == []


def test_create_delete_reparent_and_cycle_checks():
    scene = example()
    root_id = scene.root['node_id']
    existing = scene.root['children'][0]['node_id']
    new_a, new_b = new_id('node'), new_id('node')
    change = ChangeSet(scene, 'agent')
    change.apply([command('node.create', root_id, {'new_id': new_a, 'type': 'Node2D', 'name': 'A'}),
                  command('node.create', new_a, {'new_id': new_b, 'type': 'Node', 'name': 'B'}),
                  command('node.reparent', existing, {'new_parent_id': new_a, 'index': 0}),
                  command('node.delete', new_b, {})])
    assert len(change.diff()) >= 2
    with pytest.raises(CommandError):
        change.apply([command('node.reparent', new_a, {'new_parent_id': existing})])
    with pytest.raises(CommandError):
        change.apply([command('node.delete', new_a, {})])
    change.apply([command('node.delete', new_a, {'cascade': True})])
    assert new_a not in str(change.staged.to_dict())


def test_all_unimplemented_commands_explicitly_rejected():
    scene = example()
    for op in ('signal.connect', 'asset.assign', 'script.execute', '__class__'):
        with pytest.raises(CommandError) as exc:
            apply_commands(scene, [command(op, scene.root['node_id'], {})])
        assert exc.value.code == 'UNSUPPORTED_CAPABILITY'


def test_precondition_rejections_and_strict_shapes():
    scene = example()
    node = scene.root['children'][0]
    node_id = node['node_id']
    for bad in [
        command('node.rename', node_id, {'new_name': 'X'}, {'old_value': 'not current'}),
        command('node.rename', node_id, {'new_name': 'X'}, {'scene_revision': True}),
        command('node.rename', node_id, {'new_name': ''}),
        command('property.set', node_id, {'path': 'properties.x', 'value': True}),
        command('property.set', node_id, {'path': 'properties.x', 'value': float('inf')}),
        command('property.set', node_id, {'path': 'name', 'value': 'escape'}),
        command('node.create', scene.root['node_id'], {'new_id': new_id('node'), 'name': 'X', 'type': 'Hacker'}),
    ]:
        with pytest.raises(CommandError):
            apply_commands(scene, [bad])


def test_commit_and_replay_and_revision(tmp_path):
    store = create_store(tmp_path)
    before = store.load()
    change = ChangeSet(before, 'agent')
    change.apply([command('node.rename', before.root['children'][0]['node_id'], {'new_name': 'Title2'})])
    result = store.commit(change, 'agent-run-1')
    assert result.revision == before.revision + 1
    assert store.load().root['children'][0]['name'] == 'Title2'
    assert store.commit(change, 'agent-run-1').replayed
    assert store.load().revision == result.revision
    assert not store.journal_path.exists()
    assert store.audit_path.exists()
    assert len(store.audit_path.read_text().splitlines()) == 1


def test_stale_cas_rejected(tmp_path):
    store = create_store(tmp_path)
    old = store.load()
    changes = [ChangeSet(old, 'agent') for _ in range(2)]
    for i, change in enumerate(changes):
        change.apply([command('node.rename', old.root['node_id'], {'new_name': f'Level{i}'})])
    store.commit(changes[0], 'once')
    with pytest.raises(StoreError) as exc:
        store.commit(changes[1], 'twice')
    assert exc.value.code == 'REVISION_CONFLICT'
    assert store.load().root['name'] == 'Level0'


def test_tampered_disk_with_same_revision_rejected(tmp_path):
    store = create_store(tmp_path)
    base = store.load()
    change = ChangeSet(base, 'agent')
    change.apply([command('node.rename', base.root['node_id'], {'new_name': 'changed'})])
    data = base.to_dict()
    data['root']['name'] = 'tampered'
    store.path.write_text(json.dumps(data))
    with pytest.raises(StoreError) as exc:
        store.commit(change, 'key')
    assert exc.value.code == 'REVISION_CONFLICT'


def test_idempotency_key_reuse_conflict(tmp_path):
    store = create_store(tmp_path)
    base = store.load()
    a = ChangeSet(base, 'agent')
    b = ChangeSet(base, 'agent')
    a.apply([command('node.rename', base.root['node_id'], {'new_name': 'A'})])
    b.apply([command('node.rename', base.root['node_id'], {'new_name': 'B'})])
    store.commit(a, 'key')
    with pytest.raises(StoreError) as exc:
        store.commit(b, 'key')
    assert exc.value.code == 'IDEMPOTENCY_CONFLICT'


def test_rollback_increments_revision_and_replay(tmp_path):
    store = create_store(tmp_path)
    base = store.load()
    change = ChangeSet(base, 'alice')
    change.apply([command('node.delete', base.root['children'][0]['node_id'], {'cascade': True})])
    committed = store.commit(change, 'key1')
    undo = store.rollback(committed.change_id, committed.revision, 'alice', 'undo1')
    assert undo.revision == base.revision + 2
    assert store.load().root == base.root
    assert store.rollback(committed.change_id, committed.revision, 'alice', 'undo1').replayed
    with pytest.raises(StoreError) as exc:
        store.rollback(committed.change_id, undo.revision, 'alice', 'undo2')
    assert exc.value.code == 'REVISION_CONFLICT'


def test_permission_default_deny_and_reject_custom(tmp_path):
    deny = create_store(tmp_path, permission=None)
    base = deny.load()
    change = ChangeSet(base, 'untrusted')
    change.apply([command('node.rename', base.root['node_id'], {'new_name': 'Denied'})])
    with pytest.raises(StoreError) as exc:
        deny.commit(change, 'deny')
    assert exc.value.code == 'PERMISSION_DENIED'
    assert deny.load() == base


def test_interrupted_after_scene_replace_recovered(tmp_path):
    store = create_store(tmp_path)
    base = store.load()
    change = ChangeSet(base, 'actor')
    change.apply([command('node.rename', base.root['node_id'], {'new_name': 'Updated'})])
    after_doc = change.staged.to_dict()
    after_doc['revision'] = 1
    audit = {'change_id': change.change_id, 'kind': 'commit', 'actor': 'actor',
             'idempotency_key': 'crash-key', 'fingerprint': 'example',
             'old_revision': 0, 'new_revision': 1, 'before_hash': _hash(base.to_dict()),
             'after_hash': _hash(after_doc), 'diff': change.diff()}
    _atomic_write(store.journal_path, _wire({'before_hash': _hash(base.to_dict()),
                                              'after_hash': _hash(after_doc), 'audit': audit}))
    _atomic_write(store.path, _wire(after_doc))
    store.recover()
    assert not store.journal_path.exists()
    assert len(store.audit_path.read_text().splitlines()) == 1
    store.recover()
    assert len(store.audit_path.read_text().splitlines()) == 1


def test_aborted_pre_replace_journal_does_not_log_commit(tmp_path):
    store = create_store(tmp_path)
    base = store.load()
    after = base.to_dict()
    after['revision'] += 1
    _atomic_write(store.journal_path, _wire({'before_hash': _hash(base.to_dict()),
                                              'after_hash': _hash(after), 'audit': {'change_id': 'lost'}}))
    store.recover()
    assert not store.audit_path.exists()
    assert store.load() == base


def test_unexpected_journal_hash_halts_writes(tmp_path):
    store = create_store(tmp_path)
    _atomic_write(store.journal_path, b'{"before_hash":"x","after_hash":"y","audit":{}}')
    with pytest.raises(StoreError) as exc:
        store.recover()
    assert exc.value.code == 'RECOVERY_REQUIRED'


def test_second_writer_lock_conflict(tmp_path):
    store = create_store(tmp_path)
    with store._lock():
        with pytest.raises(StoreError) as exc:
            store.recover()
        assert exc.value.code == 'LOCK_CONFLICT'


def test_before_image_corruption_prevents_rollback(tmp_path):
    store = create_store(tmp_path)
    base = store.load()
    change = ChangeSet(base, 'agent')
    change.apply([command('node.rename', base.root['node_id'], {'new_name': 'New'})])
    result = store.commit(change, 'change')
    (store.history_dir / (result.change_id + '.json')).write_text('invalid')
    with pytest.raises(StoreError) as exc:
        store.rollback(result.change_id, 1, 'agent', 'undo')
    assert exc.value.code == 'RECOVERY_REQUIRED'
    assert store.load().root['name'] == 'New'


@pytest.mark.parametrize('seed', range(100))
def test_generated_command_sequences_preserve_scene_integrity(seed):
    rng = random.Random(seed)
    base = example()
    change = ChangeSet(base, 'agent')
    expected_names = {}
    children = base.root['children']
    for i in range(rng.randint(1, 12)):
        child = rng.choice(children)
        nid = child['node_id']
        new_name = 'renamed-' + str(seed) + '-' + str(i)
        change.apply([command('node.rename', nid, {'new_name': new_name})])
        expected_names[nid] = new_name
    staged = change.validate()
    SceneIR.parse(staged.to_dict())
    assert base.to_dict() == example().to_dict()
    for node, _ in staged.walk():
        if node['node_id'] in expected_names:
            assert node['name'] == expected_names[node['node_id']]


def test_process_kill_after_scene_replace_is_recoverable(tmp_path):
    """Real child process exit releases SQLite lock and finalizes journal."""
    import subprocess
    import sys
    import textwrap

    store = create_store(tmp_path)
    child = textwrap.dedent('''
        import os
        import sys
        from pyscene.application.scene_store import SceneStore
        import pyscene.application.scene_store as persistence
        from pyscene.application.changesets import ChangeSet

        store = SceneStore(sys.argv[1], authorize=lambda actor, action: True)
        base = store.load()
        change = ChangeSet(base, 'crash-agent')
        change.apply([{'op': 'node.rename', 'target': {'node_id': base.root['node_id']},
                       'args': {'new_name': 'RecoveredFromCrash'}}])
        original = persistence._atomic_write
        def interrupted(path, payload):
            original(path, payload)
            if path == store.path:
                os._exit(37)
        persistence._atomic_write = interrupted
        store.commit(change, 'kill-test-1')
    ''')
    result = subprocess.run([sys.executable, '-c', child, str(store.manifest_path)],
                            cwd=ROOT, timeout=15, capture_output=True, text=True, check=False)
    assert result.returncode == 37, result.stderr
    assert store.journal_path.exists()
    # A crashed process must not strand the lock: recovery is a separate process
    # from the writer and should reconcile the audit exactly once.
    store = SceneStore(store.manifest_path, authorize=lambda actor, action: True)
    store.recover()
    assert store.load().root['name'] == 'RecoveredFromCrash'
    assert store.load().revision == 1
    assert len(store.audit_path.read_text().splitlines()) == 1
    store.recover()
    assert len(store.audit_path.read_text().splitlines()) == 1


def test_direct_staged_mutation_cannot_bypass_command_whitelist(tmp_path):
    store = create_store(tmp_path)
    base = store.load()
    change = ChangeSet(base, 'agent')
    change.apply([command('node.rename', base.root['node_id'], {'new_name': 'New'})])
    # This field is intentionally NOT writable through the P2 command API.
    change.staged.root['script_ref'] = 'arbitrary_import_name'
    with pytest.raises(CommandError) as exc:
        store.commit(change, 'malicious-mutation')
    assert exc.value.code == 'PRECONDITION_FAILED'
    assert store.load() == base
    assert not store.audit_path.exists()


def test_command_log_mutation_invalidates_staged_changeset():
    base = example()
    change = ChangeSet(base, 'agent')
    change.apply([command('node.rename', base.root['node_id'], {'new_name': 'New'})])
    change.commands[0]['args']['new_name'] = 'Tampered'
    with pytest.raises(CommandError) as exc:
        change.validate()
    assert exc.value.code == 'PRECONDITION_FAILED'
