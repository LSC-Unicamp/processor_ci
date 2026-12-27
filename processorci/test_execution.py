"""Preflight selected Tests assets against one checked execution target.

This module decides whether a package can be submitted to a target. It does
not infer DUT behavior from a package's ISA or host reference result, and it
does not turn a package preflight into an RTL execution result.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import io
from typing import Any, Mapping

from processorci.adapters.tests import TestSelection
from processorci.input_intake import _read_regular


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def _facts(receipt: Any) -> dict[str, Any]:
    value = receipt.as_dict() if hasattr(receipt, "as_dict") else receipt
    if not isinstance(value, Mapping) or not isinstance(value.get("facts"), Mapping):
        raise ValueError("target fact receipt has no facts")
    if value.get("schema_version") != 1:
        raise ValueError("target fact receipt version is unsupported")
    pinned = value.get("digest")
    if pinned is not None and (not isinstance(pinned, str)
                               or pinned != _digest({k: v for k, v in value.items() if k != "digest"})):
        raise ValueError("target fact receipt digest changed")
    return dict(value)


def _verified(facts: Mapping[str, Any], name: str, reasons: list[str]) -> Any:
    item = facts.get(name)
    status = item.get("status") if isinstance(item, Mapping) else None
    if status != "verified":
        reasons.append(f"{name}:{status if status in ('assumed', 'unknown', 'conflict') else 'missing'}")
        return None
    value = item.get("value")
    valid = {
        "reset_pc": lambda x: type(x) is int and x >= 0,
        "reset_sequence": lambda x: isinstance(x, Mapping) and bool(x),
        "memory_map": lambda x: isinstance(x, list) and bool(x) and all(
            isinstance(row, Mapping) and type(row.get("start")) is int
            and type(row.get("end")) is int and 0 <= row["start"] < row["end"]
            for row in x),
        "image_loading": lambda x: isinstance(x, str) and bool(x) or
                                  isinstance(x, list) and bool(x) and all(
                                      isinstance(item, str) and item for item in x) or
                                  isinstance(x, Mapping) and x.get("type") == "flat_word_image"
                                  and (isinstance(x.get("relocations"), list)
                                       or isinstance(x.get("cases"), list)),
        "clocks": lambda x: isinstance(x, Mapping) and bool(x),
        "cycle_limit": lambda x: type(x) is int and x > 0,
        "wall_timeout": lambda x: type(x) in (int, float) and x > 0,
        "completion_observer": lambda x: isinstance(x, Mapping) and
                                         isinstance(x.get("type"), str),
        "host_transport": lambda x: isinstance(x, str) and bool(x) or
                                    isinstance(x, Mapping) and
                                    isinstance(x.get("type"), str) and bool(x["type"]) and
                                    type(x.get("communication_used")) is bool,
    }.get(name, lambda x: x is not None)(value)
    if not valid:
        reasons.append(f"{name}:malformed")
        return None
    return value


def _contains(ranges: Any, start: int, end: int) -> bool:
    return isinstance(ranges, list) and any(
        isinstance(row, Mapping) and type(row.get("start")) is int
        and type(row.get("end")) is int and row["start"] <= start
        and end <= row["end"] for row in ranges
    )


def _supports(available: Any, needed: str) -> bool:
    return available == needed or isinstance(available, list) and needed in available


def _asset(root: Path, relative_name: str, expected_sha256: str) -> bytes:
    relative = Path(relative_name)
    if (relative.is_absolute() or not relative.parts or ".." in relative.parts
            or relative.as_posix() != relative_name):
        raise ValueError(f"unsafe Tests asset path: {relative_name}")
    path = root / relative
    if path.is_symlink() or not path.is_file() or not path.resolve(strict=True).is_relative_to(root):
        raise ValueError(f"Tests asset unavailable: {relative_name}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError(f"Tests asset changed: {relative_name}")
    return data


def _selected_asset(root: Path, relative_name: str, expected_sha256: str,
                    external_assets: Mapping[str, Path] | None) -> bytes:
    if not external_assets or relative_name not in external_assets:
        return _asset(root, relative_name, expected_sha256)
    relative = Path(relative_name)
    path = Path(external_assets[relative_name])
    if (relative.is_absolute() or not relative.parts or ".." in relative.parts
            or relative.as_posix() != relative_name or not path.is_absolute()):
        raise ValueError(f"external Tests asset is unsafe: {relative_name}")
    data = _read_regular(path, 16 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError(f"Tests asset changed: {relative_name}")
    return data


def _current_revision(root: Path) -> str:
    process = subprocess.run(
        ("git", "-C", str(root), "rev-parse", "--verify", "HEAD"),
        capture_output=True, text=True, check=False, timeout=10,
    )
    if process.returncode or not re.fullmatch(r"[0-9a-f]{40}", process.stdout.strip()):
        raise ValueError("Tests component revision is unavailable")
    return process.stdout.strip()


@dataclass(frozen=True)
class CasePreflight:
    family: str
    case_id: str
    status: str
    reasons: tuple[str, ...]
    asset_sha256: dict[str, str]
    seed: int | None
    oracle_sha256: str | None
    requirements_sha256: str | None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TestPreflight:
    schema_version: int
    component_revision: str
    catalog_sha256: str
    target_facts_sha256: str
    cases: tuple[CasePreflight, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def archive_selected_assets(*, preflight: TestPreflight, component_root: Path,
                            output_path: Path,
                            external_assets: Mapping[str, Path] | None = None) -> str:
    """Retain the exact bytes preflight considered, including blocked cases.

    The archive uses stable paths and metadata so its digest identifies a
    selected Tests input set. Every entry is rehashed before it is written.
    """
    root = Path(component_root).resolve(strict=True)
    if _current_revision(root) != preflight.component_revision:
        raise ValueError("Tests checkout differs from preflight revision")
    selected: dict[str, str] = {}
    for case in preflight.cases:
        for name, digest in case.asset_sha256.items():
            previous = selected.setdefault(name, digest)
            if previous != digest:
                raise ValueError(f"Tests asset has conflicting pins: {name}")
    payloads = {name: _selected_asset(root, name, selected[name], external_assets)
                for name in sorted(selected)}
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream, tarfile.open(fileobj=stream, mode="w") as archive:
        for name, data in payloads.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            info.mtime = 0
            archive.addfile(info, io.BytesIO(data))
    return hashlib.sha256(output.read_bytes()).hexdigest()


def preflight_tests(
    *, selection: TestSelection, component_root: Path, target_facts: Any,
    external_assets: Mapping[str, Path] | None = None,
) -> TestPreflight:
    """List every selected case with a runnable or precise blocked decision.

    The caller must first use ``select_tests`` on the pinned Tests revision.
    Published package bytes and basic assets are rehashed immediately before
    submission. Only verified target facts can admit a package.
    """
    root = Path(component_root).resolve(strict=True)
    if _current_revision(root) != selection.component_revision:
        raise ValueError("Tests checkout differs from selected component revision")
    receipt = _facts(target_facts)
    facts = receipt["facts"]
    result: list[CasePreflight] = []
    common = ("reset_sequence", "clocks", "wall_timeout", "host_transport")

    for case in selection.cases:
        assets = {case.memory_path: case.memory_sha256,
                  case.reference_path: case.reference_sha256,
                  case.source_path: case.source_sha256}
        loaded = {name: _asset(root, name, digest) for name, digest in assets.items()}
        reasons: list[str] = []
        try:
            image_words = loaded[case.memory_path].decode("ascii").splitlines()
            reference_words = loaded[case.reference_path].decode("ascii").splitlines()
        except UnicodeDecodeError:
            image_words, reference_words = [], []
        if not image_words or any(not re.fullmatch(r"[0-9a-fA-F]{8}", word)
                                      for word in image_words):
            reasons.append("image:empty_or_malformed")
        if not reference_words or any(not re.fullmatch(r"[0-9a-fA-F]{8}", word)
                                          for word in reference_words):
            reasons.append("reference:empty_or_malformed")
        for name in common:
            _verified(facts, name, reasons)
        reset_pc = _verified(facts, "reset_pc", reasons)
        memory_map = _verified(facts, "memory_map", reasons)
        image_loading = _verified(facts, "image_loading", reasons)
        _verified(facts, "cycle_limit", reasons)
        observer = _verified(facts, "completion_observer", reasons)
        # The selected legacy basic runner writes its flat image from address
        # zero and sets the breakpoint to an absolute Controller address.
        relocation = None
        if isinstance(image_loading, Mapping):
            matches = [row for row in image_loading.get("relocations", ())
                       if isinstance(row, Mapping) and row.get("case_id") == case.case_id
                       and row.get("memory_sha256") == case.memory_sha256
                       and row.get("catalog_origin") == 0
                       and row.get("load_base") == reset_pc]
            if len(matches) == 1:
                relocation = matches[0]
            direct_cases = [row for row in image_loading.get("cases", ())
                            if isinstance(row, Mapping) and row.get("case_id") == case.case_id
                            and row.get("memory_sha256") == case.memory_sha256]
        else:
            direct_cases = []
        if reset_pc is not None and reset_pc != 0 and relocation is None:
            reasons.append("reset_pc:basic_image_starts_at_zero")
        if memory_map is not None:
            if not _contains(memory_map, 0, case.breakpoint + 4):
                reasons.append("memory_map:basic_result_unmapped")
            image_bytes = len(image_words) * 4
            if reset_pc is not None and not _contains(memory_map, reset_pc, reset_pc + image_bytes):
                reasons.append("memory_map:basic_image_unmapped")
        if image_loading is not None and not (_supports(image_loading, "flat_word_image")
                                              or relocation is not None
                                              or len(direct_cases) == 1):
            reasons.append("image_loading:basic_flat_word_required")
        observer_matches = (isinstance(observer, Mapping)
                            and observer.get("address") == case.breakpoint
                            and observer.get("type") in {"wishbone_write", "controller_until_end",
                                                         "controller_until_end_uart"})
        if observer is not None and not observer_matches:
            reasons.append("completion_observer:basic_write_unavailable")
        if len(reference_words) != 1:
            reasons.append("reference:multiword_readback_unavailable")
        elif (observer_matches and "reference:empty_or_malformed" not in reasons
              and observer.get("expected_value", observer.get("reference"))
                  != int(reference_words[0], 16)):
            reasons.append("completion_observer:reference_mismatch")
        result.append(CasePreflight(
            "directed_basic", case.case_id, "blocked" if reasons else "runnable",
            tuple(reasons), assets, None, case.reference_sha256,
            _digest({"breakpoint": case.breakpoint, "image_loading": "flat_word_image"}),
        ))

    for package in selection.published_packages:
        data = _selected_asset(root, package.manifest_path, package.manifest_sha256,
                               external_assets)
        manifest = json.loads(data)
        if not isinstance(manifest, dict) or not isinstance(manifest.get("segments"), list):
            raise ValueError(f"Tests package is malformed: {package.case_id}")
        generation = manifest.get("generation")
        seed = generation.get("seed") if isinstance(generation, dict) else None
        if seed is not None and (type(seed) is not int or seed < 0):
            raise ValueError(f"Tests package seed is invalid: {package.case_id}")
        oracle = manifest.get("oracle")
        completion = manifest.get("completion")
        if not isinstance(oracle, dict) or not isinstance(completion, dict):
            raise ValueError(f"Tests package lacks oracle or completion: {package.case_id}")
        reasons = []
        supported_requirements = {
            "reset_pc", "load_ranges", "image_loading", "tohost_address",
            "tohost_pass_value", "completion", "max_cycles",
        }
        for key in package.required_target_facts:
            if key not in supported_requirements:
                reasons.append(f"package:unsupported_target_requirement:{key}")
        for name in common:
            _verified(facts, name, reasons)
        reset_pc = _verified(facts, "reset_pc", reasons)
        memory_map = _verified(facts, "memory_map", reasons)
        image_loading = _verified(facts, "image_loading", reasons)
        cycle_limit = _verified(facts, "cycle_limit", reasons)
        observer = _verified(facts, "completion_observer", reasons)
        if reset_pc is not None and reset_pc != manifest.get("entry"):
            reasons.append("reset_pc:entry_mismatch")
        if image_loading is not None and not _supports(image_loading, "sparse_load_segments"):
            reasons.append("image_loading:sparse_segments_required")
        if memory_map is not None:
            for index, segment in enumerate(manifest["segments"]):
                if (not isinstance(segment, dict) or type(segment.get("address")) is not int
                        or type(segment.get("memory_size")) is not int):
                    raise ValueError(f"Tests segment is malformed: {package.case_id}")
                start, size = segment["address"], segment["memory_size"]
                if size <= 0 or not _contains(memory_map, start, start + size):
                    reasons.append(f"memory_map:segment_{index}_unmapped")
            address = oracle.get("address")
            if type(address) is not int or not _contains(memory_map, address, address + 8):
                reasons.append("memory_map:tohost_unmapped")
        maximum = completion.get("max_cycles")
        if cycle_limit is not None and (type(maximum) is not int
                                        or type(cycle_limit) is not int
                                        or cycle_limit < maximum):
            reasons.append("cycle_limit:below_package_maximum")
        programmable_address = (isinstance(observer, Mapping)
                                and observer.get("programmable_address") is True)
        if observer is not None and (not isinstance(observer, Mapping)
                                     or observer.get("type") != completion.get("type")
                                     or not (programmable_address
                                             or observer.get("address") == oracle.get("address"))
                                     or observer.get("pass_value") != oracle.get("pass_value")):
            reasons.append("completion_observer:tohost_mismatch")
        result.append(CasePreflight(
            package.family, package.case_id, "blocked" if reasons else "runnable",
            tuple(reasons), {package.manifest_path: package.manifest_sha256},
            seed, _digest(oracle), _digest({"completion": completion,
                                          "core_requirements": manifest.get("core_requirements"),
                                          "segments": [{"address": s["address"],
                                                        "memory_size": s["memory_size"]}
                                                       for s in manifest["segments"]]}),
        ))

    for source in selection.source_cases:
        _asset(root, source.source_path, source.source_sha256)
        result.append(CasePreflight(
            source.family, source.case_id, "blocked", ("package:requires_build",),
            {source.source_path: source.source_sha256}, None, None, None,
        ))
    return TestPreflight(1, selection.component_revision, selection.catalog_sha256,
                         receipt.get("digest") or _digest(receipt), tuple(result))
