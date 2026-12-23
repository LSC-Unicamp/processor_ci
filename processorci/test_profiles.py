"""Select an explicitly reviewed ISA assumption for an exact URL job.

This is an optional pilot input while Inspector has no checked ISA handoff.
The selected source bytes and neutral config must match the review record.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re

from processorci.repository import canonical_repository_url


_SHA1 = re.compile(r"[0-9a-f]{40}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_MARCH = re.compile(r"rv(?:32|64)[a-z][a-z0-9_]*\Z")


@dataclass(frozen=True)
class TestISAProfile:
    march: str
    provenance: str
    catalog_sha256: str
    evidence_path: str
    evidence_sha256: str
    basis: str

    def as_dict(self) -> dict:
        return asdict(self)


def select_test_isa_profile(
    state_root: Path, repository_url: str, source_revision: str,
    config_sha256: str, source_root: Path,
) -> TestISAProfile | None:
    """Read an optional host catalog; reject stale or ambiguous ISA evidence."""
    path = Path(state_root) / "admin" / "test-isa-profiles.json"
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError("test ISA profile catalog is not a regular file")
    raw = path.read_bytes()
    catalog_sha = hashlib.sha256(raw).hexdigest()
    try:
        catalog = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("test ISA profile catalog is invalid JSON") from exc
    if (not isinstance(catalog, dict) or set(catalog) != {"schema_version", "profiles"}
            or catalog["schema_version"] != 1 or not isinstance(catalog["profiles"], list)):
        raise ValueError("test ISA profile catalog has invalid fields")
    canonical, _ = canonical_repository_url(repository_url)
    if not _SHA1.fullmatch(source_revision) or not _SHA256.fullmatch(config_sha256):
        raise ValueError("test ISA selection has invalid source or config digest")
    matches = []
    for row in catalog["profiles"]:
        if (not isinstance(row, dict) or set(row) != {
            "repository", "source_revision", "config_sha256", "march",
            "evidence_path", "evidence_sha256", "basis",
        }):
            raise ValueError("test ISA profile entry has invalid fields")
        if (not isinstance(row["repository"], str)
                or not isinstance(row["source_revision"], str)
                or not _SHA1.fullmatch(row["source_revision"])
                or not isinstance(row["config_sha256"], str)
                or not _SHA256.fullmatch(row["config_sha256"])
                or not isinstance(row["march"], str) or not _MARCH.fullmatch(row["march"])
                or not isinstance(row["evidence_sha256"], str)
                or not _SHA256.fullmatch(row["evidence_sha256"])
                or not isinstance(row["basis"], str) or not row["basis"].strip()):
            raise ValueError("test ISA profile pin or basis is invalid")
        candidate, _ = canonical_repository_url(row["repository"])
        if candidate == canonical and row["source_revision"] == source_revision:
            matches.append(row)
    if len(matches) > 1:
        raise ValueError("test ISA profile selector is ambiguous")
    if not matches:
        return None
    row = matches[0]
    if row["config_sha256"] != config_sha256:
        raise ValueError("test ISA profile is stale for the admitted config")
    relative = Path(row["evidence_path"])
    if (relative.is_absolute() or not relative.parts or ".." in relative.parts
            or relative.as_posix() != row["evidence_path"]):
        raise ValueError("test ISA evidence path is unsafe")
    root = Path(source_root).resolve(strict=True)
    evidence = root / relative
    if (evidence.is_symlink() or not evidence.is_file()
            or not evidence.resolve(strict=True).is_relative_to(root)):
        raise ValueError("test ISA evidence is unavailable or unsafe")
    if hashlib.sha256(evidence.read_bytes()).hexdigest() != row["evidence_sha256"]:
        raise ValueError("test ISA evidence bytes changed")
    return TestISAProfile(
        march=row["march"], provenance="source_backed_assumption",
        catalog_sha256=catalog_sha, evidence_path=row["evidence_path"],
        evidence_sha256=row["evidence_sha256"], basis=row["basis"],
    )
