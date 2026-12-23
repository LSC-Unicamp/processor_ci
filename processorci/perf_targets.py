"""Select every reviewed host Perf target for a core without guessing hardware."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re


STAGES = ("fpga_metrics", "asic", "fpga_hardware")
REQUIRED_STAGES = ("fpga_metrics", "asic")
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_CORE = re.compile(r"[a-z0-9_.-]+/[a-z0-9_.-]+\Z")
_TARGET = re.compile(r"[A-Za-z0-9_.-]+\Z")


@dataclass(frozen=True)
class PerfTarget:
    stage: str
    target_id: str
    selection_path: Path
    selection_sha256: str


@dataclass(frozen=True)
class PerfTargetSet:
    catalog_path: Path | None
    catalog_sha256: str | None
    targets: tuple[PerfTarget, ...]


def select_perf_targets(state_root: Path, core_key: str) -> PerfTargetSet:
    """Read a host inventory; missing stage entries stay visibly unselected."""
    if not _CORE.fullmatch(core_key):
        raise ValueError("Perf core key is invalid")
    state = Path(state_root).resolve(strict=True)
    catalog_path = state / "admin" / "perf-targets.json"
    if not catalog_path.exists() and not catalog_path.is_symlink():
        return PerfTargetSet(None, None, ())
    if catalog_path.is_symlink() or not catalog_path.is_file():
        raise ValueError("Perf target inventory is not a regular file")
    raw = catalog_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        value = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("Perf target inventory is invalid JSON") from exc
    if (not isinstance(value, dict) or set(value) != {"schema_version", "targets"}
            or value["schema_version"] != 1 or not isinstance(value["targets"], list)):
        raise ValueError("Perf target inventory has invalid fields")
    selected = []
    seen = set()
    for row in value["targets"]:
        if (not isinstance(row, dict) or set(row) != {
            "core_key", "stage", "target_id", "selection_path", "selection_sha256",
        } or not isinstance(row["core_key"], str) or not _CORE.fullmatch(row["core_key"])
                or row["stage"] not in STAGES
                or not isinstance(row["target_id"], str)
                or not _TARGET.fullmatch(row["target_id"])
                or not isinstance(row["selection_path"], str)
                or not isinstance(row["selection_sha256"], str)
                or not _HEX.fullmatch(row["selection_sha256"])):
            raise ValueError("Perf target inventory entry is invalid")
        identity = (row["core_key"], row["stage"], row["target_id"])
        if identity in seen:
            raise ValueError("Perf target inventory has duplicate stage target")
        seen.add(identity)
        if row["core_key"] != core_key:
            continue
        relative = Path(row["selection_path"])
        if (relative.is_absolute() or not relative.parts or ".." in relative.parts
                or relative.as_posix() != row["selection_path"]):
            raise ValueError("Perf selection path is unsafe")
        selection = state / "admin" / "perf-selections" / relative
        if selection.is_symlink() or not selection.is_file():
            raise ValueError("Perf selected target record is unavailable")
        if not selection.resolve(strict=True).is_relative_to(state / "admin" / "perf-selections"):
            raise ValueError("Perf selected target record escapes state")
        if hashlib.sha256(selection.read_bytes()).hexdigest() != row["selection_sha256"]:
            raise ValueError("Perf selected target record changed")
        selected.append(PerfTarget(row["stage"], row["target_id"], selection,
                                   row["selection_sha256"]))
    selected.sort(key=lambda item: (STAGES.index(item.stage), item.target_id))
    return PerfTargetSet(catalog_path, digest, tuple(selected))
