"""Pinned Inspector ISA boundary for URL onboarding.

The current Inspector main exposes no checked ISA command. Keep that gap
explicit until its public handoff exists; never infer ISA from a config name,
top name, or the legacy ``Undetected`` output field.
"""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class InspectorISAResult:
    status: str
    reason: str
    isa: str | None
    source_revision: str
    config_sha256: str
    wrapper_sha256: str
    component_revision: str

    def as_dict(self) -> dict:
        return asdict(self)


def _git_revision(root: Path) -> str:
    process = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True, check=False, timeout=10,
    )
    value = process.stdout.strip()
    if process.returncode or len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Inspector source or component has no exact Git revision")
    return value


def _regular_file(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    return path.resolve(strict=True)


def inspect_isa(
    *,
    config_path: Path,
    source_root: Path,
    wrapper_path: Path,
    component_root: Path,
    expected_source_revision: str,
    expected_config_sha256: str,
    expected_wrapper_sha256: str,
    expected_component_revision: str,
) -> InspectorISAResult:
    """Return the pinned current capability without inventing an ISA result.

    This is a handoff boundary, not an ISA discovery algorithm. A reviewed
    Inspector public checked-ISA result must replace ``unsupported`` before
    ProcessorCI can select ISA-matching test packages.
    """
    config = _regular_file(Path(config_path), "Inspector config")
    wrapper = _regular_file(Path(wrapper_path), "Inspector wrapper")
    source = Path(source_root).resolve(strict=True)
    component = Path(component_root).resolve(strict=True)
    if not source.is_dir() or not component.is_dir():
        raise ValueError("Inspector source and component must be directories")
    source_revision = _git_revision(source)
    component_revision = _git_revision(component)
    config_sha256 = hashlib.sha256(config.read_bytes()).hexdigest()
    wrapper_sha256 = hashlib.sha256(wrapper.read_bytes()).hexdigest()
    expected = (
        expected_source_revision, expected_config_sha256,
        expected_wrapper_sha256, expected_component_revision,
    )
    actual = (source_revision, config_sha256, wrapper_sha256, component_revision)
    if any(not item for item in expected) or actual != expected:
        raise ValueError("Inspector selected input identity changed")
    return InspectorISAResult(
        status="unsupported", reason="pinned Inspector has no public checked ISA handoff",
        isa=None, source_revision=source_revision, config_sha256=config_sha256,
        wrapper_sha256=wrapper_sha256, component_revision=component_revision,
    )
