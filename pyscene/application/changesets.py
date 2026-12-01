"""Staged, reviewable SceneIR changesets without disk side effects."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from ..domain.commands import CommandError, apply_commands, MAX_COMMANDS
from ..domain.scene_ir import SceneIR


def structural_diff(before: SceneIR, after: SceneIR) -> list[dict[str, Any]]:
    """Return a deterministic, JSON-serializable diff keyed by stable node ID."""
    def rows(scene: SceneIR):
        records = {}
        queue = [(scene.root, None, 0)]
        while queue:
            node, parent, index = queue.pop()
            records[node['node_id']] = {
                'parent_id': parent, 'index': index, 'name': node['name'],
                'type': node['type'], 'tags': deepcopy(node['tags']),
                'properties': deepcopy(node['properties']), 'script_ref': node['script_ref'],
            }
            queue.extend((x, node['node_id'], i) for i, x in reversed(list(enumerate(node['children']))))
        return records

    old, new = rows(before), rows(after)
    out = []
    for node_id in sorted(old.keys() | new.keys()):
        a, b = old.get(node_id), new.get(node_id)
        if a != b:
            out.append({'node_id': node_id, 'before': a, 'after': b})
    return out


@dataclass
class ChangeSet:
    """In-memory transaction; the base scene is never mutated."""

    base: SceneIR
    actor: str
    change_id: str = field(default_factory=lambda: 'change_' + uuid4().hex)
    staged: SceneIR = field(init=False)
    commands: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.actor, str) or not self.actor.strip():
            raise ValueError('actor must be nonempty')
        self.base = SceneIR.parse(self.base.to_dict())
        self.staged = SceneIR.parse(self.base.to_dict())

    def apply(self, commands: list[dict[str, Any]]) -> None:
        """Stage a full command batch, rolling it back in memory on failure."""
        if len(self.commands) + len(commands) > MAX_COMMANDS:
            raise CommandError('INVALID_ARGUMENT', 'ChangeSet command limit exceeded')
        updated = apply_commands(self.staged, commands)
        self.staged = updated
        self.commands.extend(deepcopy(commands))

    def validate(self) -> SceneIR:
        if not self.commands:
            raise CommandError('INVALID_ARGUMENT', 'Empty ChangeSet cannot commit')
        # A Python caller may mutate staged.root or the public commands list.
        # Replaying the complete whitelist is required at the persistence gate;
        # a merely schema-valid SceneIR is not evidence of authorized edits.
        replayed = apply_commands(self.base, self.commands)
        staged = SceneIR.parse(self.staged.to_dict())
        if replayed.to_dict() != staged.to_dict():
            raise CommandError('PRECONDITION_FAILED',
                               'Staged scene differs from validated command replay')
        return replayed

    def diff(self) -> list[dict[str, Any]]:
        return structural_diff(self.base, self.staged)
