"""Pinned user workload packages using the Tests sparse-package contract."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import re

from processorci.adapters.tests import PublishedPackage, TestSelection, _isa_tokens
from processorci.input_intake import _publish, _read_regular
from processorci.test_filters import FilteredTests


_LIMIT = 16 * 1024 * 1024
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")


@dataclass(frozen=True)
class CustomWorkload:
    case_id: str
    isa: str
    path: Path
    sha256: str
    document: dict


def _check_document(value: object) -> tuple[str, str]:
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise ValueError("custom workload has an unsupported schema")
    case = value.get("test_id")
    isa = value.get("isa")
    if (value.get("test_source") not in {"basic", "advanced"} or not isinstance(case, str)
            or not _ID.fullmatch(case) or not isinstance(isa, str)):
        raise ValueError("custom workload needs a test ID and ISA")
    _isa_tokens(isa)
    if value.get("core_requirements", {}) != {}:
        raise ValueError("custom workload has unsupported core requirements")
    segments = value.get("segments")
    if not isinstance(segments, list) or not segments or len(segments) > 32:
        raise ValueError("custom workload needs bounded LOAD segments")
    ranges = []
    total = 0
    loaded = 0
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError("custom workload segment is malformed")
        address, file_size, memory_size, data = (
            segment.get(key) for key in ("address", "file_size", "memory_size", "hex"))
        if (type(address) is not int or type(file_size) is not int
                or type(memory_size) is not int or address < 0 or file_size < 0
                or memory_size < file_size or memory_size <= 0
                or address + memory_size > 1 << 64 or not isinstance(data, str)
                or len(data) != 2 * file_size or not re.fullmatch(r"[0-9a-fA-F]*", data)):
            raise ValueError("custom workload segment bounds or bytes are invalid")
        total += memory_size
        loaded += file_size
        ranges.append((address, address + memory_size))
    if loaded == 0 or total > _LIMIT or any(a[0] < b[1] and b[0] < a[1]
                             for index, a in enumerate(ranges)
                             for b in ranges[index + 1:]):
        raise ValueError("custom workload segments exceed limit or overlap")
    entry = value.get("entry")
    if type(entry) is not int or not any(
            segment["address"] <= entry < segment["address"] + segment["file_size"]
            for segment in segments):
        raise ValueError("custom workload entry is outside its image")
    oracle = value.get("oracle")
    completion = value.get("completion")
    if (not isinstance(oracle, dict) or oracle.get("type") != "selfcheck_tohost"
            or type(oracle.get("address")) is not int
            or type(oracle.get("pass_value")) is not int
            or oracle["pass_value"] != 1
            or oracle.get("failure_rule") != "odd value greater than 1"
            or not isinstance(completion, dict)
            or completion.get("type") != "tohost_write"
            or type(completion.get("max_cycles")) is not int
            or not 0 < completion["max_cycles"] <= 10_000_000):
        raise ValueError("custom workload needs a bounded tohost completion and oracle")
    status = oracle["address"]
    if not any(start <= status and status + 8 <= end for start, end in ranges):
        raise ValueError("custom workload tohost word is unmapped")
    for segment in segments:
        start = segment["address"]
        data = bytes.fromhex(segment["hex"])
        for address in range(max(start, status), min(start + len(data), status + 8)):
            if data[address - start] != 0:
                raise ValueError("custom workload tohost word is not initially zero")
    return "custom/" + case, isa


def snapshot_custom_workload(path: Path, state_root: Path) -> CustomWorkload:
    """Copy one complete package before fetching or running a core."""
    data = _read_regular(Path(path), _LIMIT)
    def reject_constant(_value: str):
        raise ValueError("custom workload contains a nonfinite number")
    try:
        document = json.loads(data, parse_constant=reject_constant)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("custom workload is not JSON") from exc
    case_id, isa = _check_document(document)
    digest = hashlib.sha256(data).hexdigest()
    target = Path(state_root).resolve() / "custom-workloads" / digest / "package.json"
    _publish(target, data)
    return CustomWorkload(case_id, isa, target, digest, document)


def select_custom_workload(selection: TestSelection,
                           workload: CustomWorkload) -> FilteredTests:
    """Select exactly this package only when the checked ISA includes its ISA."""
    if selection.march is None:
        raise ValueError("custom workload needs a checked ISA selection")
    available_xlen, available_extensions = _isa_tokens(selection.march)
    needed_xlen, needed_extensions = _isa_tokens(workload.isa)
    if needed_xlen != available_xlen or not needed_extensions <= available_extensions:
        raise ValueError("custom workload ISA is outside the selected core ISA")
    package = PublishedPackage(
        "custom", workload.case_id, workload.isa,
        f"custom/{workload.sha256}/package.json", workload.sha256,
        ("reset_pc", "load_ranges", "image_loading", "tohost_address",
         "tohost_pass_value", "completion", "max_cycles"),
    )
    selected = replace(selection, status="partial", reason="pinned user package selected",
                       cases=(), published_packages=(package,), source_cases=())
    identity = {"component_revision": selection.component_revision,
                "catalog_sha256": selection.catalog_sha256,
                "march": selection.march, "custom_package_sha256": workload.sha256,
                "case_id": workload.case_id}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    return FilteredTests(selected, digest, "custom", (workload.case_id,),
                         (workload.case_id,), ())
