"""Inventory only packages committed in the selected Tests revision."""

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
class PublishedPackage:
    family: str
    case_id: str
    isa: str
    manifest_path: str
    manifest_sha256: str
    required_target_facts: tuple[str, ...]


@dataclass(frozen=True)
class SourceCase:
    family: str
    case_id: str
    isa: str
    source_path: str
    source_sha256: str
    status: str


@dataclass(frozen=True)
class TestSelection:
    status: str
    reason: str
    component_revision: str
    catalog_sha256: str
    march: str | None
    march_provenance: str | None
    march_evidence_sha256: str | None
    cases: tuple[DirectedCase, ...]
    published_packages: tuple[PublishedPackage, ...]
    source_cases: tuple[SourceCase, ...]
    unconfigured_source_groups: tuple[str, ...]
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
         "--", "config.json", "tests", "examples/riscv-dv", "riscv_test_runner", "catalog"],
        capture_output=True, text=True, check=False, timeout=10,
    )
    if result.returncode or result.stdout.strip():
        raise ValueError("Tests catalog or assets differ from selected Git revision")


def _tracked_paths(root: Path) -> set[str]:
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        capture_output=True, check=False, timeout=20,
    )
    if result.returncode:
        raise ValueError("Tests tracked asset inventory is unavailable")
    return {path.decode("utf-8") for path in result.stdout.split(b"\0") if path}


def _hash_regular(root: Path, relative: Path, tracked: set[str]) -> str:
    path = root / relative
    if (relative.is_absolute() or ".." in relative.parts
            or relative.as_posix() not in tracked or path.is_symlink() or not path.is_file()):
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
    if "B" in tokens:
        tokens.update(("Zba", "Zbb", "Zbs"))
    if "V" in tokens:
        tokens.update(("Zve64d", "Zvl128b"))
    if "D" in tokens:
        tokens.add("F")
    if "F" in tokens:
        tokens.add("Zicsr")
    return xlen, tokens


def select_tests(
    *, component_root: Path, march: str | None,
    march_provenance: str | None = None,
    march_evidence_sha256: str | None = None,
    expected_component_revision: str | None = None,
    target_facts: dict[str, bool] | None = None,
) -> TestSelection:
    """Inventory selected committed basics and saved riscv-dv packages.

    The branch has ACT4 and riscv-dv builders, but their generated ``build/``
    packages are ignored by Git. Only checked-in assets are admitted here.
    An explicit ISA assumption has to carry independently checked evidence.
    The selected cases are an inventory; no target execution is claimed.
    """
    root = Path(component_root).resolve(strict=True)
    revision = _revision(root)
    if expected_component_revision is not None and revision != expected_component_revision:
        raise ValueError("Tests checkout differs from selected component pin")
    _require_clean_catalog(root)
    tracked = _tracked_paths(root)
    finite_catalog = Path("catalog/v1/catalog.json")
    catalog_entries = None
    if finite_catalog.as_posix() in tracked:
        catalog_digest = _hash_regular(root, finite_catalog, tracked)
        finite = json.loads((root / finite_catalog).read_text(encoding="utf-8"))
        if (not isinstance(finite, dict) or finite.get("schema_version") != 1
                or finite.get("catalog_id") != "processorci-tests-finite-v1"
                or not isinstance(finite.get("packages"), list)):
            raise ValueError("Tests finite package catalog is malformed")
        catalog_entries = finite["packages"]
        if len(catalog_entries) != 49:
            raise ValueError("Tests finite package catalog is incomplete")
    else:
        catalog_digest = None
    catalog = Path("config.json")
    catalog_sha = _hash_regular(root, catalog, tracked)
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
        if march_provenance is not None or march_evidence_sha256 is not None:
            raise ValueError("ISA evidence has no selected march")
        return TestSelection(
            "blocked", "ISA selection is unavailable", revision, catalog_sha,
            None, None, None, (), (), (), (),
            () if catalog_entries is not None else MISSING_PACKAGES, missing_facts,
        )
    if (march_provenance not in {"source_backed_assumption", "checked_inspector"}
            or not isinstance(march_evidence_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", march_evidence_sha256)):
        raise ValueError("selected march needs checked provenance and evidence digest")
    xlen, extensions = _isa_tokens(march)
    present_groups = {
        match.group(1) for name in tracked
        if (match := re.match(r"tests/(RV(?:32|64)[A-Za-z][A-Za-z0-9]*)/", name))
    }
    unconfigured = []
    for name in sorted(present_groups - names.keys()):
        match = re.fullmatch(r"RV(32|64)([A-Za-z][A-Za-z0-9]*)", name)
        if match and int(match.group(1)) == xlen and match.group(2) in extensions:
            unconfigured.append(name)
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
                memory_path.as_posix(), _hash_regular(root, memory_path, tracked),
                reference_path.as_posix(), _hash_regular(root, reference_path, tracked),
                source_path.as_posix(), _hash_regular(root, source_path, tracked), breakpoint,
            ))
    published: list[PublishedPackage] = []
    source_cases: list[SourceCase] = []
    for name in sorted(tracked):
        if re.fullmatch(r"tests/RV(?:32|64)I/advanced/src/scenarios/[^/]+\.S", name):
            relative = Path(name)
            digest = _hash_regular(root, relative, tracked)
            header = (root / relative).open(encoding="utf-8").readline().strip()
            source_isa = re.search(r"(?:^|; )ISA: (rv(?:32|64)[a-z0-9_]+)(?:;|$)", header)
            if source_isa is None:
                raise ValueError(f"Tests advanced source has no ISA header: {name}")
            required_xlen, required_extensions = _isa_tokens(source_isa.group(1))
            if required_xlen == xlen and required_extensions <= extensions:
                source_cases.append(SourceCase(
                    "directed_advanced", relative.stem, source_isa.group(1),
                    name, digest, "requires_build",
                ))
        if not re.fullmatch(r"examples/riscv-dv/[^/]+/manifest\.json", name):
            continue
        relative = Path(name)
        digest = _hash_regular(root, relative, tracked)
        manifest = json.loads((root / relative).read_text(encoding="utf-8"))
        if (not isinstance(manifest, dict)
                or manifest.get("test_source") != "riscv-dv"
                or not isinstance(manifest.get("test_id"), str)
                or not isinstance(manifest.get("isa"), str)
                or not isinstance(manifest.get("core_requirements"), dict)):
            raise ValueError(f"Tests published package is malformed: {name}")
        required_xlen, required_extensions = _isa_tokens(manifest["isa"])
        if required_xlen != xlen or not required_extensions <= extensions:
            continue
        requirements = manifest["core_requirements"]
        facts = tuple(sorted(key for key, value in requirements.items() if value is True
                             or key == "reset_pc" and type(value) is int))
        published.append(PublishedPackage(
            "riscv_dv", manifest["test_id"], manifest["isa"],
            name, digest, facts,
        ))
    if catalog_entries is not None:
        published = []
        seen_ids: set[str] = set()
        for entry in catalog_entries:
            if not isinstance(entry, dict) or entry.get("source") not in {"ACT4", "riscv-dv"}:
                raise ValueError("Tests finite package entry is malformed")
            name, digest, case_id, isa = (entry.get(key) for key in
                                          ("path", "sha256", "id", "isa"))
            if (not all(isinstance(value, str) for value in (name, digest, case_id, isa))
                    or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or case_id in seen_ids):
                raise ValueError("Tests finite package identity is malformed")
            seen_ids.add(case_id)
            relative = Path(name)
            if _hash_regular(root, relative, tracked) != digest:
                raise ValueError("Tests finite package digest changed")
            package = json.loads((root / relative).read_text(encoding="utf-8"))
            family = "act4" if entry["source"] == "ACT4" else "riscv_dv"
            prefix = "act4/" if family == "act4" else "riscv-dv/"
            if (not isinstance(package, dict) or package.get("isa") != isa
                    or case_id != prefix + package.get("test_id", "")
                    or package.get("test_source") != entry["source"]
                    or entry.get("hardware_execution") != "pending"
                    or not isinstance(entry.get("target"), dict)):
                raise ValueError("Tests finite package metadata differs from package")
            required_xlen, required_extensions = _isa_tokens(isa)
            if required_xlen != xlen or not required_extensions <= extensions:
                continue
            facts = tuple(sorted(entry["target"]))
            published.append(PublishedPackage(family, case_id, isa, name, digest, facts))
        if len(seen_ids) != 49:
            raise ValueError("Tests finite package catalog has duplicate entries")
    missing_packages = () if catalog_entries is not None else MISSING_PACKAGES
    reason = ("committed directed and finite ACT4/riscv-dv packages inventoried; execution target remains unavailable"
              if catalog_entries is not None else
              "committed directed and saved riscv-dv packages inventoried; ACT4 and full riscv-dv catalogs and execution target remain unavailable")
    return TestSelection(
        "partial" if cases or published or source_cases else "blocked",
        reason if cases or published or source_cases else "no ISA-matching committed package in pinned Tests catalog",
        revision, catalog_digest or catalog_sha, march, march_provenance, march_evidence_sha256,
        tuple(cases), tuple(published), tuple(source_cases), tuple(unconfigured), missing_packages,
        missing_facts,
    )
