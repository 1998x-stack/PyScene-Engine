"""Trace provenance for same-environment reproducible playtests.

Fingerprints engine Python source, registered Behavior source and local assets;
this does NOT ensure arbitrary Python determinism or sandbox untrusted code.
"""
from __future__ import annotations

import hashlib
from importlib import metadata
from pathlib import Path
import platform
import sys
from typing import Any

from ..behavior import BEHAVIOR_TYPES
from ..domain.scene_ir import SceneIR

MAX_SOURCE_BYTES = 8 * 1024 * 1024
MAX_ASSET_BYTES = 32 * 1024 * 1024


def _sha_file(path: Path, max_bytes: int, *, canonical_newlines: bool = False) -> str:
    if not path.is_file() or path.stat().st_size > max_bytes:
        raise ValueError("Provenance source missing or exceeds size limit")
    if canonical_newlines:
        value = path.read_bytes().replace(b"\r\n", b"\n")
        return hashlib.sha256(value).hexdigest()
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(256 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_provenance(scene: SceneIR, project_dir: Path) -> dict[str, Any]:
    """Pin observable script/engine/assets and current Python environment.

    Paths are relative identifiers only. Script imports are never performed by
    this function; only classes already registered by the trusted caller are
    inspected. The policy is fail-closed for missing registered source files.
    """
    import pyscene
    package_root = Path(pyscene.__file__).resolve().parent
    engine_files = (
        "app.py", "node.py", "scene.py", "tree.py", "behavior.py", "input.py",
        "playtest/runner.py", "playtest/scenario.py", "playtest/provenance.py",
    )
    engine_digest = hashlib.sha256()
    for relative in engine_files:
        engine_digest.update(relative.encode("utf-8") + b"\0")
        engine_digest.update(_sha_file(package_root / relative, MAX_SOURCE_BYTES,
                                       canonical_newlines=True).encode("ascii"))

    script_refs = sorted({node["script_ref"] for node, _ in scene.walk()
                          if node["script_ref"] is not None})
    scripts: dict[str, Any] = {}
    for key in script_refs:
        cls = BEHAVIOR_TYPES.get(key)
        if cls is None:
            # Runtime materialization will reject the missing registration.
            scripts[key] = {"registered": False}
            continue
        mod = sys.modules.get(cls.__module__)
        file_path = getattr(mod, "__file__", None)
        if not isinstance(file_path, str) or not file_path.endswith(".py"):
            raise ValueError(f"Behavior {key} has no inspectable Python source")
        scripts[key] = {"registered": True, "module": cls.__module__,
                        "sha256": _sha_file(Path(file_path), MAX_SOURCE_BYTES,
                                            canonical_newlines=True)}

    project_root = project_dir.resolve()
    asset_refs = sorted({node["properties"].get("texture")
                         for node, _ in scene.walk()
                         if node["type"] == "Sprite2D" and node["properties"].get("texture")})
    assets = {}
    for relative in asset_refs:
        path = (project_root / relative).resolve()
        if not path.is_relative_to(project_root):
            raise ValueError("Asset path escapes project during provenance collection")
        assets[relative] = (_sha_file(path, MAX_ASSET_BYTES) if path.is_file()
                            else "<missing>")
    try:
        version = metadata.version("pyscene-engine-mvp")
    except metadata.PackageNotFoundError:
        version = "uninstalled-source"
    return {
        "engine_version": version,
        "engine_source_digest": engine_digest.hexdigest(),
        "python": ".".join(str(n) for n in sys.version_info[:3]),
        "python_impl": platform.python_implementation(),
        "platform": platform.system(),
        "machine": platform.machine(),
        "scripts": scripts, "assets": assets,
    }
