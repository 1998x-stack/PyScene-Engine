"""Single-scene CAS persistence, idempotency and crash recovery.

The lock protocol protects cooperating PyScene writers only; direct file edits
bypass it and are caught when the scene content/revision changes.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path
import tempfile
from typing import Callable
from uuid import uuid4

from .changesets import ChangeSet
from .project_index import ProjectManifest
from ..domain.scene_ir import SceneIR
from ..scene import load_scene_ir


class StoreError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _wire(document: dict) -> bytes:
    return (json.dumps(document, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def _hash(document: dict) -> str:
    return hashlib.sha256(_wire(document)).hexdigest()


def _fsync_dir(path: Path) -> None:
    if os.name != 'posix':
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        _fsync_dir(path.parent)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


@dataclass(frozen=True)
class CommitResult:
    change_id: str
    revision: int
    replayed: bool = False


class SceneStore:
    """Files remain project-confined via a validated project manifest.

    Permission policy is injected from trusted host code. No agent JSON can
    provide the callable. Without a policy, commits are denied by default.
    """

    def __init__(self, manifest_path: str | Path,
                 authorize: Callable[[str, str], bool] | None = None) -> None:
        self.manifest_path = Path(manifest_path).resolve()
        self.manifest = ProjectManifest.read(self.manifest_path)
        self.path = (self.manifest_path.parent / self.manifest.main_scene).resolve()
        self.authorize = authorize
        stem = '.' + self.path.name + '.pyscene'
        self.lock_path = self.path.with_name(stem + '.lock.sqlite3')
        self.journal_path = self.path.with_name(stem + '.journal')
        self.audit_path = self.path.with_name(stem + '.audit.jsonl')
        self.history_dir = self.path.parent / (stem + '.history')

    @contextmanager
    def _lock(self):
        # SQLite's OS-managed lock is released when a process dies. A plain
        # O_EXCL lockfile would strand the project after an interrupted write.
        connection = sqlite3.connect(self.lock_path, timeout=0, isolation_level=None)
        try:
            try:
                connection.execute('BEGIN IMMEDIATE')
            except sqlite3.OperationalError as exc:
                raise StoreError('LOCK_CONFLICT', 'Another writer holds the scene lock') from exc
            try:
                yield
            finally:
                connection.rollback()
        finally:
            connection.close()

    def _require_permission(self, actor: str, action: str) -> None:
        if not callable(self.authorize) or not self.authorize(actor, action):
            raise StoreError('PERMISSION_DENIED', f'Not authorized to {action}')

    def _read_audit(self) -> list[dict]:
        if not self.audit_path.exists():
            return []
        try:
            return [json.loads(line) for line in self.audit_path.read_text('utf-8').splitlines() if line]
        except (ValueError, OSError) as exc:
            raise StoreError('RECOVERY_REQUIRED', 'Unreadable audit ledger') from exc

    def _append_audit_once(self, record: dict) -> None:
        if any(entry['change_id'] == record['change_id'] for entry in self._read_audit()):
            return
        with self.audit_path.open('ab') as stream:
            stream.write(_wire(record))
            stream.flush()
            os.fsync(stream.fileno())
        _fsync_dir(self.audit_path.parent)

    def _recover_locked(self) -> None:
        if not self.journal_path.exists():
            return
        try:
            journal = json.loads(self.journal_path.read_text('utf-8'))
            before_hash = journal['before_hash']
            after_hash = journal['after_hash']
            record = journal['audit']
            current_hash = _hash(load_scene_ir(self.path).to_dict())
            if current_hash == after_hash:
                self._append_audit_once(record)
            elif current_hash == before_hash:
                # The scene replacement never became visible. Remove the
                # abandoned before-image so the same staged ChangeSet can
                # be safely retried after ENOSPC/process failure. Never
                # interpret an untrusted journal value as a filesystem path.
                change_id = record.get('change_id') if isinstance(record, dict) else None
                if isinstance(change_id, str) and re.fullmatch(r'change_[0-9a-f]{32}', change_id):
                    history = self.history_dir / (change_id + '.json')
                    if history.exists():
                        saved = SceneIR.parse(json.loads(history.read_text('utf-8')))
                        if _hash(saved.to_dict()) != before_hash:
                            raise StoreError('RECOVERY_REQUIRED', 'Aborted history checksum mismatch')
                        history.unlink()
                        _fsync_dir(history.parent)
            else:
                raise StoreError('RECOVERY_REQUIRED', 'Journal hash does not match scene')
            self.journal_path.unlink()
            _fsync_dir(self.journal_path.parent)
        except (OSError, ValueError, KeyError) as exc:
            raise StoreError('RECOVERY_REQUIRED', 'Invalid/incomplete transaction journal') from exc

    def recover(self) -> None:
        """Reconcile interrupted commit before another writer starts."""
        with self._lock():
            self._recover_locked()

    def load(self) -> SceneIR:
        # Safe for inspection; unresolved journals must block writes, not reads.
        return load_scene_ir(self.path)

    def _persist(self, current: SceneIR, next_scene: SceneIR, record: dict) -> None:
        before, after = current.to_dict(), next_scene.to_dict()
        # Store the before-image before making the current scene visible.
        history_file = self.history_dir / (record['change_id'] + '.json')
        if history_file.exists():
            raise StoreError('RECOVERY_REQUIRED', 'Duplicate change history ID')
        _atomic_write(history_file, _wire(before))
        journal = {'before_hash': _hash(before), 'after_hash': _hash(after), 'audit': record}
        _atomic_write(self.journal_path, _wire(journal))
        _atomic_write(self.path, _wire(after))
        self._append_audit_once(record)
        self.journal_path.unlink()
        _fsync_dir(self.journal_path.parent)

    def commit(self, change: ChangeSet, idempotency_key: str,
               *, approval_receipt: dict | None = None) -> CommitResult:
        self._require_permission(change.actor, 'scene:commit')
        if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 128:
            raise StoreError('INVALID_ARGUMENT', 'idempotency_key must be 1..128 characters')
        staged = change.validate()
        if not change.diff():
            raise StoreError('INVALID_ARGUMENT', 'No-op ChangeSet cannot commit')
        # An approval receipt is optional for existing trusted direct callers.
        # When provided by the host review bridge, bind it to the exact
        # base/commands/diff before it can enter the durable audit ledger.
        if approval_receipt is not None:
            if (not isinstance(approval_receipt, dict)
                    or set(approval_receipt) != {'reviewer', 'proposal_id', 'diff_digest'}
                    or approval_receipt.get('reviewer') != change.actor
                    or not isinstance(approval_receipt.get('proposal_id'), str)
                    or not approval_receipt['proposal_id'].startswith('proposal_')):
                raise StoreError('INVALID_APPROVAL', 'Malformed trusted approval receipt')
            def canonical_digest(doc: dict) -> str:
                return hashlib.sha256(json.dumps(
                    doc, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                    allow_nan=False).encode('utf-8')).hexdigest()
            expected = canonical_digest({
                'scene_digest': canonical_digest(change.base.to_dict()),
                'commands': change.commands,
                'diff': change.diff(),
            })
            if approval_receipt.get('diff_digest') != expected:
                raise StoreError('INVALID_APPROVAL', 'Approval digest does not match ChangeSet')
        fingerprint = _hash({'scene_id': change.base.scene_id,
                             'base_revision': change.base.revision,
                             'commands': change.commands})
        with self._lock():
            self._recover_locked()
            for entry in self._read_audit():
                if entry['idempotency_key'] == idempotency_key:
                    if entry['fingerprint'] != fingerprint or entry['actor'] != change.actor:
                        raise StoreError('IDEMPOTENCY_CONFLICT', 'Key reused with a different request')
                    return CommitResult(entry['change_id'], entry['new_revision'], True)
            current = self.load()
            if (current.scene_id != change.base.scene_id or
                    current.revision != change.base.revision or
                    _hash(current.to_dict()) != _hash(change.base.to_dict())):
                raise StoreError('REVISION_CONFLICT', 'Current scene differs from ChangeSet base')
            next_doc = staged.to_dict()
            next_doc['revision'] = current.revision + 1
            next_scene = SceneIR.parse(next_doc)
            record = {'change_id': change.change_id, 'kind': 'commit',
                      'actor': change.actor, 'idempotency_key': idempotency_key,
                      'fingerprint': fingerprint, 'old_revision': current.revision,
                      'new_revision': next_scene.revision, 'before_hash': _hash(current.to_dict()),
                      'after_hash': _hash(next_doc), 'diff': change.diff()}
            if approval_receipt is not None:
                record['approval'] = dict(approval_receipt)
            self._persist(current, next_scene, record)
            return CommitResult(change.change_id, next_scene.revision)

    def rollback(self, change_id: str, expected_revision: int, actor: str,
                 idempotency_key: str) -> CommitResult:
        """Restore a commit's before-image as a NEW revision (never decrement)."""
        self._require_permission(actor, 'scene:rollback')
        if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 128:
            raise StoreError('INVALID_ARGUMENT', 'Invalid idempotency_key')
        if type(expected_revision) is not int or expected_revision < 0:
            raise StoreError('INVALID_ARGUMENT', 'Invalid expected_revision')
        fingerprint = _hash({'rollback': change_id, 'expected_revision': expected_revision})
        with self._lock():
            self._recover_locked()
            records = self._read_audit()
            for entry in records:
                if entry['idempotency_key'] == idempotency_key:
                    if entry['actor'] != actor or entry['fingerprint'] != fingerprint:
                        raise StoreError('IDEMPOTENCY_CONFLICT', 'Key reused with different request')
                    return CommitResult(entry['change_id'], entry['new_revision'], True)
            matches = [x for x in records if x['change_id'] == change_id and x['kind'] == 'commit']
            if not matches:
                raise StoreError('NOT_FOUND', 'Cannot find committed change')
            original = matches[0]
            current = self.load()
            if current.revision != expected_revision or current.revision != original['new_revision']:
                raise StoreError('REVISION_CONFLICT', 'Rollback requires unmodified committed revision')
            if _hash(current.to_dict()) != original['after_hash']:
                raise StoreError('REVISION_CONFLICT', 'Scene changed outside transaction manager')
            history_file = self.history_dir / (change_id + '.json')
            if not history_file.is_file():
                raise StoreError('RECOVERY_REQUIRED', 'Missing before-image')
            try:
                before = SceneIR.parse(json.loads(history_file.read_text('utf-8')))
            except (ValueError, OSError) as exc:
                raise StoreError('RECOVERY_REQUIRED', 'Invalid before-image') from exc
            if _hash(before.to_dict()) != original['before_hash']:
                raise StoreError('RECOVERY_REQUIRED', 'Before-image checksum mismatch')
            restored = before.to_dict()
            restored['revision'] = current.revision + 1
            next_scene = SceneIR.parse(restored)
            rollback_id = 'change_' + uuid4().hex
            record = {'change_id': rollback_id, 'kind': 'rollback',
                      'undoes': change_id, 'actor': actor, 'idempotency_key': idempotency_key,
                      'fingerprint': fingerprint, 'old_revision': current.revision,
                      'new_revision': next_scene.revision, 'before_hash': _hash(current.to_dict()),
                      'after_hash': _hash(restored), 'diff': []}
            self._persist(current, next_scene, record)
            return CommitResult(rollback_id, next_scene.revision)
