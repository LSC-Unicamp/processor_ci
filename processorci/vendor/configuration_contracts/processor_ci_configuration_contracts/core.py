"""Pure CFG-01 primitives for legacy preservation and ordered source sets.

This module deliberately has no production adapter. It is the shadow-contract
foundation; consumer-specific effective jobs remain behind CFG-02 gates.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from importlib.resources import files as resource_files
from pathlib import Path
from typing import Any, Mapping

from jsonschema import Draft202012Validator


_MISSING = object()
_STAGES = frozenset({
    "simulation", "wrapper_validation", "asic", "fpga_metrics",
    "fpga_hardware",
})
_VHDL_SUFFIXES = frozenset({".vhd", ".vhdl"})


class ContractError(ValueError):
    """A stable code and path accompany every neutral contract error."""

    def __init__(self, code: str, path: str, message: str):
        self.code = code
        self.path = path
        super().__init__(f"{code} at {path}: {message}")


def _canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractError("invalid_json", "$", str(exc)) from exc


def canonical_digest(value: Any) -> str:
    """SHA-256 of canonical JSON, retaining all array order."""
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _detached(value: Any) -> Any:
    return json.loads(_canonical_bytes(value))


def _snapshot_json(value: Any) -> str:
    """Freeze values while retaining authored object iteration order."""
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise ContractError("invalid_json", "$", str(exc)) from exc


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ContractError("type", path, "expected an object")
    return value


def _list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        raise ContractError("type", path, "expected an array")
    return value


def _paths(value: Any, path: str, *, allow_duplicates: bool = False) -> list[str]:
    result = _list(value, path)
    if any(not isinstance(item, str) or not item for item in result):
        raise ContractError("type", path, "expected nonempty path strings")
    if not allow_duplicates and len(result) != len(set(result)):
        raise ContractError("duplicate_path", path, "duplicate source path")
    return list(result)


def _source_entries(value: Any, path: str, *, allow_records: bool) -> tuple[list[str], dict[str, str]]:
    """Read ordered RTL entries; the library travels with its VHDL source."""
    paths: list[str] = []
    libraries: dict[str, str] = {}
    for index, entry in enumerate(_list(value, path)):
        if isinstance(entry, str):
            file_path = entry
        elif allow_records and isinstance(entry, dict) and set(entry) <= {"file", "library"}:
            file_path = entry.get("file")
            library = entry.get("library")
            if library is not None:
                if not isinstance(library, str) or not library:
                    raise ContractError("type", f"{path}[{index}].library", "expected library name")
        else:
            raise ContractError("type", f"{path}[{index}]", "expected source path or source record")
        if not isinstance(file_path, str) or not file_path:
            raise ContractError("type", f"{path}[{index}]", "expected nonempty source path")
        if file_path in paths:
            raise ContractError("duplicate_path", path, file_path)
        paths.append(file_path)
        if isinstance(entry, dict) and entry.get("library") is not None:
            libraries[file_path] = entry["library"]
    return paths, libraries


def _legacy_entry_path(entry: Any, path: str) -> str:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        file_path = entry.get("file")
        if isinstance(file_path, str):
            return file_path
    raise ContractError("type", path, "legacy RTL entry needs a file path")


@dataclass(frozen=True)
class LegacyCoreDocument:
    """Immutable JSON snapshot with an RV-Bench-compatible source projection.

    ``raw`` returns a fresh copy. The internal JSON snapshot keeps authored
    object order and cannot be changed through caller-held nested values.
    """

    config_key: str
    adapter_version: str
    _raw_json: str

    @property
    def raw(self) -> dict[str, Any]:
        return json.loads(self._raw_json)

    @property
    def core_digest(self) -> str:
        return canonical_digest(self.raw)

    def field_state(self, name: str) -> str:
        raw = self.raw
        if name not in raw:
            return "omitted"
        if raw[name] is None:
            return "null"
        return "present"

    def field(self, name: str) -> Any:
        raw = self.raw
        return raw[name] if name in raw else _MISSING

    def rtl_paths(self, stage: str = "normal") -> list[str]:
        """Current RV-Bench CoreConfig files/all_files precedence exactly."""
        raw = self.raw
        if stage not in {"normal", "simulation"}:
            raise ContractError("unsupported_stage", "$.stage", stage)
        files = raw.get("files") or []
        entries = (raw.get("sim_files") or files) if stage == "simulation" else files
        return [_legacy_entry_path(entry, f"$.{stage}[{idx}]")
                for idx, entry in enumerate(entries)]

    def authored_source_paths(self) -> list[str]:
        raw = self.raw
        return [str(entry) for entry in (raw.get("source_files") or [])]

    def wrapper_pre_discovery(
        self, *, processor: str | None = None, override_hdl_type: bool = False,
    ) -> dict[str, Any]:
        """Project current Wrapper main.py inputs before discovery/mapping.

        The legacy Wrapper gives truthy ``files`` precedence over
        ``sim_files``. This projection intentionally excludes pre_script,
        dependency discovery, generated wrapper artifacts and final argv.
        Library-tagged object entries are unsupported by the current
        ``detect_hdl_type`` path and are reported, not silently flattened.
        """
        raw = self.raw
        selected = raw.get("files") or raw.get("sim_files") or []
        if not isinstance(selected, list) or any(not isinstance(x, str) for x in selected):
            raise ContractError("unsupported_legacy_entry", "$.files",
                                "Wrapper source selection expects path strings")
        source_is_vhdl = any(path.endswith((".vhd", ".vhdl")) for path in selected)
        is_vhdl = source_is_vhdl and not override_hdl_type
        extra_flags = raw.get("extra_flags", [])
        simulation_flags = raw.get("simulation_extra_flags", [])
        if not isinstance(extra_flags, list) or not isinstance(simulation_flags, list):
            raise ContractError("type", "$.extra_flags", "Wrapper flags must be arrays")
        interface = raw.get("interface")
        if not is_vhdl:
            interface = raw.get("interface_sv", interface)
        return {
            "selected_top": raw.get("top_module", processor or self.config_key),
            "selected_rtl": list(selected),
            "source_files": _detached(raw["source_files"]) if "source_files" in raw else None,
            "include_dirs": _detached(raw.get("include_dirs", [])),
            "source_is_vhdl": source_is_vhdl,
            "is_vhdl": is_vhdl,
            "simulation_flags": list(extra_flags if is_vhdl or not source_is_vhdl else [])
            + list(simulation_flags),
            "work_library_declared": raw.get("work_library"),
            "generic_map": _detached(raw["generic_map"]) if "generic_map" in raw else None,
            "interface": _detached(interface) if interface is not None else None,
            "second_memory_harness": (
                interface.get("memory_interface") == "Dual"
                if isinstance(interface, dict) else None
            ),
            "simulation_use_preprocessed": raw.get("simulation_use_preprocessed"),
        }

    def compatibility_value(self, name: str) -> tuple[Any, str]:
        raw = self.raw
        if name == "march":
            return (raw["march"], "declared") if "march" in raw else (
                "rv32i", "compatibility_default")
        if name == "two_memory":
            return (bool(raw["two_memory"]), "declared") if "two_memory" in raw else (
                False, "compatibility_default")
        raise ContractError("unknown_property", f"$.{name}", name)


def load_legacy(
    document: Mapping[str, Any], *, config_key: str, adapter_version: str
) -> LegacyCoreDocument:
    """Freeze a raw legacy core document without rewriting any field."""
    if not isinstance(document, dict):
        raise ContractError("type", "$", "expected a JSON object")
    if not config_key or not adapter_version:
        raise ContractError("required", "$", "config_key and adapter_version required")
    snapshot = _snapshot_json(document)
    return LegacyCoreDocument(config_key, adapter_version, snapshot)


@dataclass(frozen=True)
class CoreDocument:
    """Validated single-core JSON snapshot for shadow resolution."""

    config_key: str
    _raw_json: str

    @property
    def raw(self) -> dict[str, Any]:
        return json.loads(self._raw_json)

    @property
    def core_digest(self) -> str:
        return canonical_digest(self.raw)

    def sources(self, stage: str, source_root: Path | None = None) -> dict[str, Any]:
        return resolve_core_sources(self.raw, stage=stage, source_root=source_root)


def load_core(
    document: Mapping[str, Any], *, config_key: str | None = None
) -> CoreDocument:
    """Validate and freeze one new-shape authored core document."""
    if not isinstance(document, dict):
        raise ContractError("type", "$", "expected a JSON object")
    snapshot = _snapshot_json(document)
    raw = json.loads(snapshot)
    if config_key is not None and raw.get("config_key") != config_key:
        raise ContractError("config_key_mismatch", "$.config_key",
                            "document key differs from selected key")
    version = raw.get("schema_version")
    if version not in {"1.0.0", "1.1.0", "1.2.0"}:
        raise ContractError("schema", "$.schema_version", "unsupported core-config version")
    schema_name = {"1.0.0": "core-config-v1.json",
                   "1.1.0": "core-config-v1.1.json",
                   "1.2.0": "core-config-v1.2.json"}[version]
    schema = json.loads((resource_files("processor_ci_configuration_contracts")
                         / "schemas" / schema_name).read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    error = next(iter(validator.iter_errors(raw)), None)
    if error is not None:
        path = "$" + "".join(f"[{part!r}]" for part in error.absolute_path)
        raise ContractError("schema", path, error.message)
    return CoreDocument(raw["config_key"], snapshot)


def resolve_core_sources(
    document: Mapping[str, Any], *, stage: str,
    source_root: Path | None = None,
) -> dict[str, Any]:
    """Resolve new-shape RTL sources without reading or changing the core.

    File existence is checked only when a post-preparation source root is
    supplied. A reviewed ordered_override is separate from ordinary deltas.
    """
    if stage not in _STAGES and stage not in {"normal", "validation"}:
        raise ContractError("unsupported_stage", "$.stage", stage)
    raw = _mapping(_detached(dict(document)), "$")
    source_sets = _mapping(raw.get("source_sets"), "$.source_sets")
    new_shape = raw.get("schema_version") in {"1.1.0", "1.2.0"} or any(
        isinstance(item, dict) for item in source_sets.get("files", [])
    )
    base, base_libraries = _source_entries(source_sets.get("files"),
                                          "$.source_sets.files", allow_records=new_shape)
    authored = _paths(source_sets["source_files"], "$.source_sets.source_files",
                      allow_duplicates=True) \
        if "source_files" in source_sets else None
    includes = _paths(source_sets.get("include_dirs", []), "$.source_sets.include_dirs")
    stages = _mapping(source_sets.get("stages", {}), "$.source_sets.stages")
    declared_paths = set(base)
    declared_libraries = dict(base_libraries)
    for stage_name, stage_value in stages.items():
        stage_data = _mapping(stage_value, f"$.source_sets.stages.{stage_name}")
        stage_paths, stage_libraries = _source_entries(
            stage_data.get("include", []), f"$.source_sets.stages.{stage_name}.include",
            allow_records=new_shape)
        declared_paths.update(stage_paths)
        for path, library in stage_libraries.items():
            if path in declared_libraries and declared_libraries[path] != library:
                raise ContractError("conflicting_library", "$.source_sets.stages", path)
            declared_libraries[path] = library
    selected_stage = "simulation" if stage == "validation" else stage
    selection = _mapping(stages.get(selected_stage, {}), f"$.source_sets.stages.{selected_stage}")
    exclude = _paths(selection.get("exclude", []), f"$.source_sets.stages.{stage}.exclude")
    added, _ = _source_entries(selection.get("include", []),
                               f"$.source_sets.stages.{selected_stage}.include",
                               allow_records=new_shape)
    unknown = [path for path in exclude if path not in base]
    if unknown:
        raise ContractError("unknown_exclusion", f"$.source_sets.stages.{stage}.exclude", unknown[0])
    rtl = [path for path in base if path not in exclude]
    if any(path in rtl for path in added):
        raise ContractError("duplicate_path", f"$.source_sets.stages.{stage}.include",
                            "included source already in effective list")
    rtl.extend(added)
    if "ordered_override" in selection:
        override = _mapping(selection["ordered_override"],
                            f"$.source_sets.stages.{stage}.ordered_override")
        for required in ("reason", "evidence_ref", "review_target"):
            if not isinstance(override.get(required), str) or not override[required]:
                raise ContractError("required", f"$.source_sets.stages.{stage}.ordered_override.{required}",
                                    "reviewed override metadata required")
        ordered = _paths(override.get("files"),
                         f"$.source_sets.stages.{stage}.ordered_override.files")
        if set(ordered) != set(rtl):
            raise ContractError("override_membership", f"$.source_sets.stages.{stage}.ordered_override.files",
                                "override may change order only")
        rtl = ordered
    vhdl = _mapping(source_sets.get("vhdl", {}), "$.source_sets.vhdl")
    languages = _mapping(source_sets.get("language_overrides", {}),
                         "$.source_sets.language_overrides")
    if any(path not in declared_paths for path in languages):
        raise ContractError("unknown_language_override", "$.source_sets.language_overrides",
                            "language override requires an effective RTL path")
    if any(language not in {"verilog", "systemverilog", "vhdl"}
           for language in languages.values()):
        raise ContractError("type", "$.source_sets.language_overrides",
                            "unsupported HDL language")

    def is_vhdl(path: str) -> bool:
        return languages.get(path, "vhdl" if Path(path).suffix.lower() in _VHDL_SUFFIXES
                             else "other") == "vhdl"

    default_library = vhdl.get("default_library", "work")
    if not isinstance(default_library, str) or not default_library:
        raise ContractError("type", "$.source_sets.vhdl.default_library", "expected library name")
    overrides = _mapping(vhdl.get("library_overrides", {}),
                         "$.source_sets.vhdl.library_overrides")
    if new_shape and overrides:
        raise ContractError("retired_field", "$.source_sets.vhdl.library_overrides",
                            "put each library on its ordered source entry")
    if any(path not in declared_paths or not is_vhdl(path) for path in overrides):
        raise ContractError("invalid_library_override", "$.source_sets.vhdl.library_overrides",
                            "override requires an effective VHDL path")
    if any(not isinstance(lib, str) or not lib for lib in overrides.values()):
        raise ContractError("type", "$.source_sets.vhdl.library_overrides", "expected library names")
    if any(not is_vhdl(path) for path in declared_libraries):
        raise ContractError("invalid_library", "$.source_sets.files",
                            "library may only be attached to VHDL source")
    if source_root is not None:
        root = source_root.resolve()
        for path in rtl:
            candidate = (root / path).resolve()
            if not candidate.is_relative_to(root):
                raise ContractError("outside_source_root", f"$.source_sets.files", path)
            if not candidate.is_file():
                raise ContractError("missing_source", "$.source_sets.files", path)
        for path in includes:
            candidate = (root / path).resolve()
            if not candidate.is_relative_to(root):
                raise ContractError("outside_source_root", "$.source_sets.include_dirs", path)
            if not candidate.is_dir():
                raise ContractError("missing_include_dir", "$.source_sets.include_dirs", path)
    return {
        "rtl_files": rtl,
        "source_files": authored,
        "include_dirs": includes,
        "vhdl_libraries": {
            path: declared_libraries.get(path, overrides.get(path, default_library)) for path in rtl
            if is_vhdl(path)
        },
    }
