"""Data-only CLI for inspecting and migrating scenes (no game script execution)."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from .scene import load_scene_ir
from .application import ProjectIndex
from .domain.schema import describe_type, list_types


def migrate(path: Path, write: bool) -> dict:
    original = json.loads(path.read_text(encoding='utf-8'))
    converted = load_scene_ir(path)
    if 'schema_version' in original:
        return {'status': 'already_v2', 'scene_id': converted.scene_id,
                'written': False}
    result = {'status': 'migration_needed', 'scene_id': converted.scene_id,
              'node_count': sum(1 for _ in converted.walk()), 'written': False}
    if write:
        backup = path.with_name(path.name + '.v1.bak')
        if backup.exists():
            raise FileExistsError(f'Refusing to overwrite existing backup: {backup}')
        shutil.copy2(path, backup)
        payload = json.dumps(converted.to_dict(), ensure_ascii=False, indent=2, allow_nan=False) + '\n'
        fd, temp = tempfile.mkstemp(prefix=f'.{path.name}.', suffix='.tmp', dir=path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        result['written'] = True
        result['backup'] = str(backup)
        result['status'] = 'migrated'
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='pyscene')
    sub = parser.add_subparsers(dest='action', required=True)
    migration = sub.add_parser('migrate', help='Check or migrate a legacy scene')
    migration.add_argument('scene', type=Path)
    migration.add_argument('--write', action='store_true', help='Persist v2 with a .v1.bak backup')
    inspection = sub.add_parser('inspect', help='Read-only project metadata and scene nodes')
    inspection.add_argument('manifest', type=Path)
    inspection.add_argument('--type', dest='node_type')
    inspection.add_argument('--tag')
    inspection.add_argument('--path')
    inspection.add_argument('--offset', type=int, default=0)
    inspection.add_argument('--limit', type=int, default=50)
    types = sub.add_parser('schema', help='Describe builtin node schemas')
    types.add_argument('node_type', nargs='?')
    opts = parser.parse_args(argv)
    try:
        if opts.action == 'migrate':
            result = migrate(opts.scene, opts.write)
        elif opts.action == 'inspect':
            idx = ProjectIndex(opts.manifest)
            result = {'project': idx.project_info(), 'results': idx.query(
                node_type=opts.node_type, tag=opts.tag, path=opts.path,
                offset=opts.offset, limit=opts.limit)}
        else:
            result = describe_type(opts.node_type) if opts.node_type else {'types': list_types()}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({'error': type(exc).__name__, 'message': str(exc)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
