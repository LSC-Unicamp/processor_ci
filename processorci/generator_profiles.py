"""Select administrator-pinned offline generator tools for an exact source revision."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from processorci.repository import canonical_repository_url


_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_SHA1 = re.compile(r"[0-9a-f]{40}\Z")
_TOP = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*\Z")
_TOOLS = {"sbt", "mill", "make", "firtool", "java"}


@dataclass(frozen=True)
class GeneratorProfile:
    manifest_path: Path
    manifest_sha256: str
    catalog_sha256: str
    top_module: str
    max_candidates: int


def _regular_bytes(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"generator input is not a regular file: {path}")
    return path.read_bytes()


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _absolute(value: object, label: str) -> Path:
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError(f"{label} must be an absolute path")
    return Path(value)


def _verify_manifest(path: Path, expected_sha256: str) -> None:
    raw = _regular_bytes(path)
    if _sha(raw) != expected_sha256:
        raise ValueError("generator tool manifest bytes changed")
    try:
        value = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("generator tool manifest is invalid JSON") from exc
    if not isinstance(value, dict) or set(value) - {
        "executables", "java_home", "maven_repository", "sbt_repositories", "sbt_version"
    } or not {"executables", "java_home", "maven_repository", "sbt_repositories"} <= set(value):
        raise ValueError("generator tool manifest has invalid fields")
    executables = value["executables"]
    if not isinstance(executables, dict) or not executables or set(executables) - _TOOLS:
        raise ValueError("generator executable selection is invalid")
    checked: dict[str, Path] = {}
    for name, pin in executables.items():
        if not isinstance(pin, dict) or set(pin) != {"path", "sha256"} or not isinstance(pin["sha256"], str) or not _SHA256.fullmatch(pin["sha256"]):
            raise ValueError(f"generator executable pin is invalid: {name}")
        executable = _absolute(pin["path"], f"{name} executable")
        if _sha(_regular_bytes(executable)) != pin["sha256"]:
            raise ValueError(f"generator executable bytes changed: {name}")
        checked[name] = executable
    java_home = _absolute(value["java_home"], "Java home")
    if "java" not in checked or checked["java"] != java_home / "bin/java":
        raise ValueError("generator Java home differs from executable pin")
    repository = value["maven_repository"]
    if not isinstance(repository, str) or urlsplit(repository).scheme != "file":
        raise ValueError("generator Maven repository must be a file URL")
    mirror = Path(unquote(urlsplit(repository).path))
    if not mirror.is_dir() or mirror.is_symlink():
        raise ValueError("generator Maven repository is unavailable")
    repositories = value["sbt_repositories"]
    if repositories is not None:
        _regular_bytes(_absolute(repositories, "SBT repository file"))


def select_generator_profile(state_root: Path, repository_url: str, source_revision: str) -> GeneratorProfile | None:
    """Read an optional host catalog; reject ambiguous or stale exact selectors."""
    catalog_path = Path(state_root) / "admin" / "generator-profiles.json"
    if not catalog_path.exists() and not catalog_path.is_symlink():
        return None
    raw = _regular_bytes(catalog_path)
    try:
        catalog = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("generator profile catalog is invalid JSON") from exc
    if not isinstance(catalog, dict) or set(catalog) != {"schema_version", "profiles"} or catalog["schema_version"] != 1 or not isinstance(catalog["profiles"], list):
        raise ValueError("generator profile catalog has invalid fields")
    canonical, _ = canonical_repository_url(repository_url)
    if not _SHA1.fullmatch(source_revision):
        raise ValueError("generator profile source revision is invalid")
    selected = []
    for row in catalog["profiles"]:
        if not isinstance(row, dict) or set(row) != {"repository", "source_revision", "manifest", "sha256", "top_module", "max_candidates"}:
            raise ValueError("generator profile entry has invalid fields")
        if not isinstance(row["repository"], str) or not isinstance(row["source_revision"], str) or not _SHA1.fullmatch(row["source_revision"]):
            raise ValueError("generator profile selector is invalid")
        candidate, _ = canonical_repository_url(row["repository"])
        if not isinstance(row["sha256"], str) or not _SHA256.fullmatch(row["sha256"]):
            raise ValueError("generator profile manifest pin is invalid")
        if (not isinstance(row["top_module"], str) or not _TOP.fullmatch(row["top_module"])
                or type(row["max_candidates"]) is not int or not 1 <= row["max_candidates"] <= 16):
            raise ValueError("generator profile top or candidate bound is invalid")
        _absolute(row["manifest"], "generator tool manifest")
        if candidate == canonical and row["source_revision"] == source_revision:
            selected.append(row)
    if len(selected) > 1:
        raise ValueError("generator profile selector is ambiguous")
    if not selected:
        return None
    row = selected[0]
    path = Path(row["manifest"])
    _verify_manifest(path, row["sha256"])
    return GeneratorProfile(path, row["sha256"], _sha(raw), row["top_module"], row["max_candidates"])
