"""Read-only, config-derived legacy consumer inputs for shadow comparison.

All results are detached JSON. ``states`` records omitted/null/present before
consumer fallbacks. An ``unavailable`` entry names an input that needs prepared
files, tool discovery, or caller context; no final job is implied.
"""

from __future__ import annotations

from typing import Any

from .core import ContractError, LegacyCoreDocument


_FIELDS = (
    "files", "sim_files", "source_files", "prefer_sim_files", "top_module",
    "include_dirs", "extra_flags", "simulation_extra_flags", "generic_map",
    "rvbench_vhdl_generics", "two_memory", "work_library",
)


def _base(doc: LegacyCoreDocument) -> dict[str, Any]:
    return {"states": {name: doc.field_state(name) for name in _FIELDS}}


def _entries(value: Any) -> Any:
    # Legacy inputs are already detached by doc.raw; retain library objects.
    return value


def inspector_inputs(doc: LegacyCoreDocument, *, cpu_name: str | None = None) -> dict[str, Any]:
    """Inspector config.py normalization and simulate.py raw read inputs.

    ``normalized_files`` follows config.py; ``simulate_raw_files`` follows
    simulate.py, which reads the file again. Their distinction is intentional.
    """
    raw = doc.raw
    result = _base(doc)
    selected = raw.get("files", [])
    if raw.get("prefer_sim_files") and raw.get("sim_files"):
        selected = list(raw["sim_files"])
    elif "files" not in raw and "sim_files" in raw:
        selected = (list(raw["sim_files"]) if raw["sim_files"] is not None else None)
    result.update(normalized_files=_entries(selected),
                  simulate_raw_files=_entries(raw.get("files", [])),
                  selected_top=raw.get("top_module", cpu_name or doc.config_key),
                  include_dirs=raw.get("include_dirs", []),
                  extra_flags=raw.get("extra_flags", []),
                  simulation_extra_flags=raw.get("simulation_extra_flags", []),
                  rvbench_vhdl_generics=raw.get("rvbench_vhdl_generics"),
                  unavailable={"prepared_makefile": "requires prepared files and simulator selection",
                               "final_argv": "requires prepared Makefile and runtime tools"})
    if "files" not in raw and "sim_files" in raw and raw["sim_files"] is None:
        result["unavailable"]["normalized_files"] = "native config.py raises on list(null)"
    return result


def ntv_inputs(doc: LegacyCoreDocument) -> dict[str, Any]:
    """NTV wrapper detection selection, distinct from CoreConfig.all_files."""
    raw = doc.raw
    detection = (raw.get("sim_files") if raw.get("prefer_sim_files") else None) or raw.get("files") or []
    all_files = raw.get("sim_files") or raw.get("files") or []
    result = _base(doc)
    result.update(detection_entries=detection, all_files_entries=all_files,
                  all_files_paths=[str(e.get("file", "")) if isinstance(e, dict)
                                   else str(e) for e in all_files],
                  detection_has_vhdl=any(str(e.get("file", "") if isinstance(e, dict) else e)
                                         .lower().endswith((".vhd", ".vhdl")) for e in detection),
                  unavailable={"native_vhdl_wrapper": "requires wrapper directory inspection",
                               "prepared_bundle": "requires prepared work tree and Makefile choice",
                               "frontend_argv": "requires prepared bundle and runtime tools"})
    return result


def perf_inputs(doc: LegacyCoreDocument, *, mode: str, cli_top: str | None,
                use_config: bool, running_from_rvbench: bool = False,
                use_pci_wrapper: bool = False) -> dict[str, Any]:
    """Perf main.py config override branch; caller supplies actual CLI mode/top.

    ``use_config`` states whether the config override is active outside RV-Bench.
    CLI source/include values are unavailable when no config override is active.
    """
    if mode not in {"asic", "fpga"}:
        raise ContractError("unsupported_stage", "$.mode", mode)
    raw = doc.raw
    active = running_from_rvbench or use_config
    top = raw.get("top_module", cli_top or "processorci_top") if active else (cli_top or "processorci_top")
    if use_pci_wrapper:
        top = "fpga_top"
    result = _base(doc)
    result.update(mode=mode, config_override=active, selected_top=top,
                  selected_files=raw.get("files", []) if active else None,
                  include_dirs=raw.get("include_dirs", []) if active else None,
                  generic_map=raw.get("generic_map"),
                  unavailable={"generated_job": "requires prepared files, CLI flow options and runtime tools",
                               "top_params": "Perf reads CLI top_params, which were not supplied",
                               "final_argv": "requires generated flow and runtime tools"})
    if not active:
        result["unavailable"]["selected_files"] = "CLI files were not supplied"
        result["unavailable"]["include_dirs"] = "CLI include directories were not supplied"
    if use_pci_wrapper:
        result["unavailable"]["selected_files"] = "controller files and generated wrapper require caller paths"
    return result


def rvbench_diagnostic_inputs(doc: LegacyCoreDocument) -> dict[str, Any]:
    """Diagnostics wrappers.py config selection before path existence filtering."""
    raw = doc.raw
    entries = raw.get("sim_files") or raw.get("files") or []
    excludes = {str(e.get("file", "") if isinstance(e, dict) else e)
                for e in raw.get("wrapper_exclude_files", [])}
    selected = [e for e in entries if str(e.get("file", "") if isinstance(e, dict) else e)
                not in excludes]
    result = _base(doc)
    result.update(selected_entries=selected, source_entries=entries,
                  include_dirs=raw.get("include_dirs") or [],
                  configured_flags=list(raw.get("extra_flags") or []) +
                  list(raw.get("simulation_extra_flags") or []),
                  generic_map=raw.get("generic_map") or {},
                  work_library=raw.get("work_library") or "work",
                  two_memory=bool(raw.get("two_memory", False)),
                  unavailable={"existing_sources_and_includes": "requires repository filesystem inspection",
                               "normalized_flags": "requires repository path and flag normalization",
                               "frontend_argv": "requires prepared wrapper and runtime tools"})
    return result
