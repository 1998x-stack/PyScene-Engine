"""Read-only metadata index. Never executes a game script or loads textures."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any
from ..domain.ids import require_id
from ..domain.scene_ir import SceneIR
from ..scene import load_scene_ir


@dataclass(frozen=True)
class ProjectManifest:
    project_id: str
    name: str
    main_scene: str
    scene_schema_version: int
    engine_backend: str

    @classmethod
    def read(cls, manifest_path: str | Path) -> 'ProjectManifest':
        data = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
        if not isinstance(data, dict) or type(data.get('manifest_version')) is not int or data['manifest_version'] != 1:
            raise ValueError('Expected manifest_version=1')
        require_id(data.get('project_id'), 'project')
        if not isinstance(data.get('name'), str) or not data['name'].strip():
            raise ValueError('Project name must be nonempty')
        if data.get('engine_backend') != 'pyscene':
            raise ValueError('Unsupported engine_backend')
        if type(data.get('scene_schema_version')) is not int or data['scene_schema_version'] != 2:
            raise ValueError('Expected scene_schema_version=2')
        scene_path = data.get('main_scene')
        if not isinstance(scene_path, str) or not scene_path or '\\' in scene_path:
            raise ValueError('Invalid main_scene path')
        root = Path(manifest_path).resolve().parent
        scene = (root / scene_path).resolve()
        if not scene.is_relative_to(root) or not scene.is_file():
            raise ValueError('main_scene must resolve to an existing file inside the project')
        return cls(data['project_id'], data['name'], scene_path, 2, 'pyscene')


class ProjectIndex:
    def __init__(self, manifest_path: str | Path) -> None:
        self.manifest_path = Path(manifest_path).resolve()
        self.manifest = ProjectManifest.read(self.manifest_path)
        self.scene_path = (self.manifest_path.parent / self.manifest.main_scene).resolve()
        self.scene: SceneIR = load_scene_ir(self.scene_path)
        self._records: tuple[dict[str, Any], ...] = self._flatten()
        self._by_id = {record['node_id']: record for record in self._records}

    def _flatten(self) -> tuple[dict[str, Any], ...]:
        entries = []
        def visit(node: dict, path: str, parent_id: str | None) -> None:
            entries.append({'node_id': node['node_id'], 'parent_id': parent_id,
                            'type': node['type'], 'name': node['name'],
                            'path': path, 'tags': list(node['tags']),
                            'script_ref': node['script_ref'],
                            'properties': dict(node['properties'])})
            for child in node['children']:
                visit(child, f'{path}/{child["name"]}', node['node_id'])
        visit(self.scene.root, '/' + self.scene.root['name'], None)
        return tuple(entries)

    def project_info(self) -> dict[str, Any]:
        return {'project_id': self.manifest.project_id, 'name': self.manifest.name,
                'scene_id': self.scene.scene_id, 'scene_revision': self.scene.revision,
                'node_count': len(self._records), 'backend': 'pyscene',
                'main_scene': self.manifest.main_scene}

    def node(self, node_id: str) -> dict[str, Any] | None:
        require_id(node_id, 'node')
        entry = self._by_id.get(node_id)
        return json.loads(json.dumps(entry)) if entry is not None else None

    def query(self, *, node_type: str | None = None, tag: str | None = None,
              path: str | None = None, offset: int = 0, limit: int = 50) -> dict[str, Any]:
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError('offset >= 0 and 1 <= limit <= 200 required')
        matches = [record for record in self._records
                   if (node_type is None or record['type'] == node_type)
                   and (tag is None or tag in record['tags'])
                   and (path is None or record['path'] == path)]
        # Deep-copy results so callers cannot mutate the cached index.
        return {'scene_revision': self.scene.revision, 'total': len(matches),
                'offset': offset, 'limit': limit,
                'nodes': json.loads(json.dumps(matches[offset:offset + limit]))}
