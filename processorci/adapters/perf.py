"""Preflight the pinned Perf handoff without inventing a synthesis target."""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Mapping


_AUDITED_MAIN = "ea32516311f9b8905d0432eaaaab95b3cd3a4084"


@dataclass(frozen=True)
class PerfReadiness:
    status: str
    reason: str
    component_revision: str
    config_sha256: str
    selected_profile: str | None
    required_facts: tuple[str, ...]

    def as_dict(self) -> dict:
        return asdict(self)


def _revision(component_root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(component_root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True, timeout=10, check=False,
    )
    value = result.stdout.strip()
    if result.returncode or len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Perf component has no exact Git revision")
    return value


def inspect_perf_readiness(
    *, config_path: Path, component_root: Path,
    expected_config_sha256: str, expected_component_revision: str,
    selected_profile: Mapping[str, str] | None = None,
) -> PerfReadiness:
    """Require a reviewed target job before launching Perf's FPGA/ASIC tools.

    A neutral core config describes the core, but does not choose a device,
    PDK, constraints, or stage. These are job inputs owned by Perf and the
    orchestrator; the public URL command must report missing ones explicitly.
    """
    config = Path(config_path)
    if config.is_symlink() or not config.is_file():
        raise ValueError("selected config is not a regular file")
    config_sha = hashlib.sha256(config.read_bytes()).hexdigest()
    if config_sha != expected_config_sha256:
        raise ValueError("selected config changed before Perf")
    root = Path(component_root).resolve(strict=True)
    component_revision = _revision(root)
    if component_revision != expected_component_revision:
        raise ValueError("Perf checkout differs from its gitlink")
    required = ("flow", "technology", "target", "constraints", "stage_sources")
    if selected_profile is None:
        return PerfReadiness(
            status="blocked", reason="no reviewed FPGA or ASIC stage profile is selected",
            component_revision=component_revision, config_sha256=config_sha,
            selected_profile=None, required_facts=required,
        )
    if any(not isinstance(selected_profile.get(key), str) or not selected_profile[key]
           for key in required):
        return PerfReadiness(
            status="blocked", reason="selected Perf stage profile is incomplete",
            component_revision=component_revision, config_sha256=config_sha,
            selected_profile=selected_profile.get("name"), required_facts=required,
        )
    return PerfReadiness(
        status="unsupported",
        reason=("pinned Perf main has no neutral selected-job receipt interface"
                if component_revision == _AUDITED_MAIN else
                "selected Perf component revision needs adapter requalification"),
        component_revision=component_revision, config_sha256=config_sha,
        selected_profile=selected_profile.get("name"), required_facts=(),
    )
