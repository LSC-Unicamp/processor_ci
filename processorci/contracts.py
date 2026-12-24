"""Verify and load the neutral config API from the pinned Infrastructure tree."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib
import json
from pathlib import Path
import sys


_MANIFEST_SHA256 = "334e3b2239122b213e6c159b7fadf18c198d1c4e1edb1c7daca3a39814cbad63"
_SOURCE_REVISION = "385b71ef80456d7bf30145f9d616eb41087da255"
_PACKAGE = "processor_ci_configuration_contracts"


@dataclass(frozen=True)
class ContractsSnapshot:
    root: Path
    source_revision: str
    manifest_sha256: str


def infrastructure_contracts() -> ContractsSnapshot:
    """Return the Infrastructure package root only when its selected bytes match."""
    component = Path(__file__).resolve().parents[1] / "components" / "infrastructure"
    root = component / "src"
    package = root / _PACKAGE
    manifest_path = component / "configuration_contracts" / "manifest.json"
    if any(path.is_symlink() for path in (component, root, package, manifest_path)):
        raise ValueError("Infrastructure configuration contracts contain a symlink")
    if not package.is_dir() or not manifest_path.is_file():
        raise ValueError("Infrastructure configuration contracts are unavailable")
    raw = manifest_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != _MANIFEST_SHA256:
        raise ValueError("Infrastructure configuration contracts manifest changed")
    try:
        manifest = json.loads(raw)
    except ValueError as exc:
        raise ValueError("Infrastructure configuration contracts manifest is invalid") from exc
    expected = manifest.get("files")
    if (manifest.get("schema_version") != 1 or
            manifest.get("source_repository") != "processor_ci_infrastructure" or
            manifest.get("upstream_revision") != _SOURCE_REVISION or
            not isinstance(expected, dict) or not expected):
        raise ValueError("Infrastructure configuration contracts provenance changed")
    actual = {}
    for path in package.rglob("*"):
        if "__pycache__" in path.relative_to(root).parts:
            if path.is_symlink() or (path.is_file() and path.suffix != ".pyc"):
                raise ValueError("Infrastructure configuration contracts contain an unexpected cache entry")
            continue
        if path.is_dir() and not path.is_symlink():
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError("Infrastructure configuration contracts contain a nonregular file")
        name = path.relative_to(root).as_posix()
        actual[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("Infrastructure configuration contracts bytes changed")
    return ContractsSnapshot(root, _SOURCE_REVISION, _MANIFEST_SHA256)


def contract_api():
    """Import only the byte-checked Infrastructure package, never an installed copy."""
    snapshot = infrastructure_contracts()
    selected = snapshot.root / _PACKAGE / "__init__.py"
    existing = sys.modules.get(_PACKAGE)
    if existing is not None and Path(existing.__file__).resolve() != selected:
        raise ValueError("another configuration contracts package is already imported")
    root = str(snapshot.root)
    if root not in sys.path:
        sys.path.insert(0, root)
    module = importlib.import_module(_PACKAGE)
    if Path(module.__file__).resolve() != selected:
        raise ValueError("configuration contracts import differs from Infrastructure")
    return module
