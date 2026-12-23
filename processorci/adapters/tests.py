"""Source-pinned Tests inventory; execution belongs to a checked target."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


TARGET_FACTS = (
    "reset_pc", "reset_sequence", "memory_map", "image_loading",
    "cycle_limit", "wall_timeout", "completion_observer",
)
MISSING_PACKAGES = ("act4", "riscv_dv")


@dataclass(frozen=True)
class DirectedCase:
    case_id: str
    memory_path: str
    memory_sha256: str
    reference_path: str
    reference_sha256: str
    source_path: str
    source_sha256: str
    breakpoint: int


@dataclass(frozen=True)
class TestSelection:
    status: str
    reason: str
    component_revision: str
    catalog_sha256: str
    march: str | None
    cases: tuple[DirectedCase, ...]
    missing_packages: tuple[str, ...]
    missing_target_facts: tuple[str, ...]

    def as_dict(self) -> dict:
        return asdict(self)


def _revision(root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True, check=False, timeout=10,
    )
    revision = result.stdout.strip()
    if result.returncode or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Tests component has no exact Git revision")
    return revision


def _require_clean_catalog(root: Path) -> None:
    result = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all",
         "--", "config.json", "tests"],
        capture_output=True, text=True, check=False, timeout=10,
    )
    if result.returncode or result.stdout.strip():
        raise ValueError("Tests catalog or assets differ from selected Git revision")


def _hash_regular(root: Path, relative: Path) -> str:
    path = root / relative
    if relative.is_absolute() or ".." in relative.parts or path.is_symlink() or not path.is_file():
        raise ValueError(f"Tests asset is missing or unsafe: {relative}")
    if not path.resolve(strict=True).is_relative_to(root):
        raise ValueError(f"Tests asset escapes component: {relative}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _isa_tokens(march: str) -> tuple[int, set[str]]:
    match = re.fullmatch(r"rv(32|64)([a-z]+)((?:_[A-Za-z][A-Za-z0-9]*)*)", march)
    if not match:
        raise ValueError("ISA march is not a canonical rv32/rv64 string")
    xlen = int(match.group(1))
    base = match.group(2)
    if base[0] not in "ieg" or len(set(base)) != len(base):
        raise ValueError("ISA march has an invalid base extension set")
    tokens = set(base.upper())
    if "G" in tokens:
        tokens.remove("G")
        tokens.update(("I", "M", "A", "F", "D", "Zicsr", "Zifencei"))
    extras = match.group(3).split("_")[1:] if match.group(3) else []
    tokens.update(token[0].upper() + token[1:].lower() for token in extras)
    return xlen, tokens


def select_tests(
    *, component_root: Path, march: str | None,
    expected_component_revision: str | None = None,
    target_facts: dict[str, bool] | None = None,
) -> TestSelection:
    """Inventory every matching legacy basic case and expose the catalog gap.

    This pinned Tests revision has no ACT4/riscv-dv catalog or simulator target
    API. Its serial runner executes only ``basic``. Thus even a complete basic
    inventory is a partial selection, never a claim of a completed test run.
    """
    root = Path(component_root).resolve(strict=True)
    revision = _revision(root)
    if expected_component_revision is not None and revision != expected_component_revision:
        raise ValueError("Tests checkout differs from selected component pin")
    _require_clean_catalog(root)
    catalog = Path("config.json")
    catalog_sha = _hash_regular(root, catalog)
    config = json.loads((root / catalog).read_text(encoding="utf-8"))
    directories = config.get("test_directories") if isinstance(config, dict) else None
    if not isinstance(directories, list) or not directories:
        raise ValueError("Tests directory catalog is absent")
    names: dict[str, int] = {}
    for entry in directories:
        if (not isinstance(entry, dict) or not isinstance(entry.get("name"), str)
                or not re.fullmatch(r"RV(?:32|64)(?:[A-Z]|Z[A-Za-z0-9]+)", entry["name"])
                or type(entry.get("basic_breakpoint")) is not int
                or entry["basic_breakpoint"] <= 0 or entry["name"] in names):
            raise ValueError("Tests directory catalog is malformed")
        names[entry["name"]] = entry["basic_breakpoint"]
    missing_facts = tuple(
        fact for fact in TARGET_FACTS if target_facts is None or target_facts.get(fact) is not True
    )
    if march is None:
        return TestSelection(
            "blocked", "checked ISA is unavailable", revision, catalog_sha, None,
            (), MISSING_PACKAGES, missing_facts,
        )
    xlen, extensions = _isa_tokens(march)
    cases: list[DirectedCase] = []
    for name, breakpoint in sorted(names.items()):
        if int(name[2:4]) != xlen or name[4:] not in extensions:
            continue
        directory = Path("tests") / name / "basic"
        memory_dir = root / directory / "memory"
        reference_dir = root / directory / "reference"
        source_dir = root / directory / "src"
        if any(not path.is_dir() or path.is_symlink() for path in
               (memory_dir, reference_dir, source_dir)):
            raise ValueError(f"Tests basic directory is missing or unsafe: {name}")
        memory = sorted(path.name for path in memory_dir.iterdir() if path.is_file())
        reference = sorted(path.name for path in reference_dir.iterdir() if path.is_file())
        source = sorted(path.name for path in source_dir.iterdir() if path.is_file())
        if not memory or memory != reference or [Path(item).stem for item in memory] != [Path(item).stem for item in source]:
            raise ValueError(f"Tests basic assets are not paired: {name}")
        for image, assembly in zip(memory, source):
            if not image.endswith(".hex") or not assembly.endswith(".s"):
                raise ValueError(f"Tests basic asset has an unexpected suffix: {name}")
            memory_path = directory / "memory" / image
            reference_path = directory / "reference" / image
            source_path = directory / "src" / assembly
            cases.append(DirectedCase(
                f"{name}/basic/{Path(image).stem}",
                memory_path.as_posix(), _hash_regular(root, memory_path),
                reference_path.as_posix(), _hash_regular(root, reference_path),
                source_path.as_posix(), _hash_regular(root, source_path), breakpoint,
            ))
    return TestSelection(
        "partial" if cases else "blocked",
        "legacy basic inventory only; ACT4/riscv-dv catalogs and execution target are unavailable"
        if cases else "no ISA-matching basic cases in pinned Tests catalog",
        revision, catalog_sha, march, tuple(cases), MISSING_PACKAGES, missing_facts,
    )
