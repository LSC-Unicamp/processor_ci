"""Verify the temporary, portable snapshot of the neutral config contracts."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path


_MANIFEST_SHA256 = "b8d026c0035ee450575f65122fe9f53c8f7ccb8f39d5740d13ddb8dbabe6b9a6"
_UPSTREAM_REVISION = "385b71ef80456d7bf30145f9d616eb41087da255"


@dataclass(frozen=True)
class ContractsSnapshot:
    root: Path
    upstream_revision: str
    manifest_sha256: str


def vendored_contracts() -> ContractsSnapshot:
    """Return the package search root only when every vendored byte matches."""
    root = Path(__file__).resolve().parent / "vendor" / "configuration_contracts"
    package = root / "processor_ci_configuration_contracts"
    manifest_path = root / "manifest.json"
    if root.is_symlink() or package.is_symlink() or manifest_path.is_symlink():
        raise ValueError("vendored configuration contracts contain a symlink")
    if not package.is_dir() or not manifest_path.is_file():
        raise ValueError("vendored configuration contracts are unavailable")
    raw = manifest_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != _MANIFEST_SHA256:
        raise ValueError("vendored configuration contracts manifest changed")
    try:
        manifest = json.loads(raw)
    except ValueError as exc:
        raise ValueError("vendored configuration contracts manifest is invalid") from exc
    expected = manifest.get("files")
    if (manifest.get("schema_version") != 1 or
            manifest.get("upstream_revision") != _UPSTREAM_REVISION or
            not isinstance(expected, dict) or not expected):
        raise ValueError("vendored configuration contracts provenance changed")
    actual = {}
    for path in package.rglob("*"):
        # Jobs use a fresh cache prefix, so local interpreter caches are inert.
        if "__pycache__" in path.relative_to(root).parts:
            if path.is_symlink() or (path.is_file() and path.suffix != ".pyc"):
                raise ValueError("vendored configuration contracts contain an unexpected cache entry")
            continue
        if path.is_dir() and not path.is_symlink():
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError("vendored configuration contracts contain a nonregular file")
        name = path.relative_to(root).as_posix()
        actual[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("vendored configuration contracts bytes changed")
    return ContractsSnapshot(root, _UPSTREAM_REVISION, _MANIFEST_SHA256)
