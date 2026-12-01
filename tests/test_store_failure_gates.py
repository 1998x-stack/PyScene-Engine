"""P2 follow-up: cross-process CAS race and disk-space failures."""
from __future__ import annotations

import errno
import json
from pathlib import Path
import subprocess
import sys

import pytest

from pyscene.application.changesets import ChangeSet
from pyscene.application.scene_store import SceneStore
from pyscene.domain.ids import new_id

ROOT = Path(__file__).parents[1]


def make_project(tmp_path):
    original = ROOT / "examples/collect_gems/scene.json"
    (tmp_path / "scene.json").write_bytes(original.read_bytes())
    data = {"manifest_version": 1, "project_id": new_id("project"),
            "name": "Fault", "main_scene": "scene.json",
            "scene_schema_version": 2, "engine_backend": "pyscene"}
    manifest = tmp_path / "project.pyscene.json"
    manifest.write_text(json.dumps(data))
    return manifest


def change_rename(store, name):
    base = store.load()
    change = ChangeSet(base=base, actor="trusted")
    change.apply([{"op": "node.rename", "target": {"node_id": base.root["node_id"]},
                   "args": {"new_name": name}}])
    return change


def test_disk_full_before_scene_replace_recovers_cleanly(tmp_path, monkeypatch):
    from pyscene.application import scene_store as module
    manifest = make_project(tmp_path)
    store = SceneStore(manifest, authorize=lambda *_: True)
    base = store.load()
    change = change_rename(store, "FullDisk")
    real_write = module._atomic_write

    def fail_scene_replace(path, data):
        if path == store.path:
            raise OSError(errno.ENOSPC, "disk is full")
        return real_write(path, data)

    monkeypatch.setattr(module, "_atomic_write", fail_scene_replace)
    with pytest.raises(OSError) as exc:
        store.commit(change, "disk-full")
    assert exc.value.errno == errno.ENOSPC
    assert store.load().to_dict() == base.to_dict()
    assert store.journal_path.exists()
    monkeypatch.setattr(module, "_atomic_write", real_write)
    store.recover()
    assert not store.journal_path.exists()
    assert not store.audit_path.exists()
    assert store.load() == base
    committed = store.commit(change, "after-recovery")
    assert committed.revision == base.revision + 1


def test_independent_writer_processes_cannot_both_commit_same_revision(tmp_path):
    manifest = make_project(tmp_path)
    script = r'''
import json, sys
from pyscene.application.scene_store import SceneStore, StoreError
from pyscene.application.changesets import ChangeSet
store = SceneStore(sys.argv[1], authorize=lambda *_: True)
base = store.load()
change = ChangeSet(base, 'trusted')
change.apply([{'op':'node.rename', 'target':{'node_id':base.root['node_id']},
               'args':{'new_name':sys.argv[2]}}])
print('READY', flush=True)
sys.stdin.readline()
try:
    result = store.commit(change, 'process-' + sys.argv[2])
    print('OK', result.revision, flush=True)
except StoreError as exc:
    print('REJECTED', exc.code, flush=True)
'''
    processes = []
    try:
        for n in ("A", "B"):
            proc = subprocess.Popen(
                [sys.executable, "-c", script, str(manifest), n],
                cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True,
            )
            processes.append(proc)
        for p in processes:
            assert p.stdout.readline().strip() == "READY"
        for p in processes:
            p.stdin.write("go\n")
            p.stdin.flush()
        outputs = [p.communicate(timeout=15) for p in processes]
        statuses = [out.strip().splitlines() for out, _ in outputs]
        assert all(p.returncode == 0 for p in processes), outputs
        assert sum("OK 1" in lines for lines in statuses) == 1, outputs
        assert sum(any(s in ("REJECTED REVISION_CONFLICT", "REJECTED LOCK_CONFLICT")
                       for s in lines) for lines in statuses) == 1, outputs
        store = SceneStore(manifest, authorize=lambda *_: True)
        assert store.load().revision == 1
        assert len(store._read_audit()) == 1
    finally:
        for p in processes:
            if p.poll() is None:
                p.kill()
                p.communicate(timeout=5)
