"""Immutable neutral effective inputs for CFG-02 shadow comparisons."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .core import ContractError, CoreDocument, LegacyCoreDocument, canonical_digest
from .execution import resolve_execution_policy
from .parameters import project_selected_values


RESOLVER_VERSION = "neutral-v1"


@dataclass(frozen=True)
class EffectiveJob:
    _json: str

    @property
    def raw(self) -> dict[str, Any]:
        return json.loads(self._json)

    @property
    def digest(self) -> str:
        return canonical_digest(self.raw)


def _required(value: Any, path: str) -> Any:
    if value is None or value == "":
        raise ContractError("unavailable", path, "required effective-job input is unavailable")
    return value


def resolve_job(
    core: CoreDocument | LegacyCoreDocument, *, stage: str,
    source_revision: str, source_root: Path | None,
    catalog: Mapping[str, Any] | None, defaults: Mapping[str, Any],
    request: Mapping[str, Any], consumer: str,
) -> EffectiveJob:
    """Resolve prepared neutral inputs; the consumer captures final argv separately.

    Request needs ``frontend`` and ``frontend_version`` and may contain an
    ``execution`` policy layer. Defaults is the versioned policy layer for this
    stage/frontend. No path, design, or source fact can enter through request.
    """
    if isinstance(core, LegacyCoreDocument):
        raise ContractError("unsupported_legacy_job", "$.core", "use a v1 core for neutral jobs")
    if not isinstance(core, CoreDocument):
        raise ContractError("type", "$.core", "expected a core document")
    _required(source_revision, "$.source_revision")
    _required(consumer, "$.consumer")
    if source_root is None:
        raise ContractError("unavailable", "$.source_root", "prepared source root required")
    if not isinstance(defaults, dict) or not isinstance(request, dict):
        raise ContractError("type", "$.execution", "defaults and request must be objects")
    if set(request) - {"frontend", "frontend_version", "execution"}:
        raise ContractError("reserved", "$.request", "request may only select frontend and execution policy")
    frontend = _required(request.get("frontend"), "$.request.frontend")
    version = _required(request.get("frontend_version"), "$.request.frontend_version")
    if not isinstance(frontend, str) or not isinstance(version, str):
        raise ContractError("type", "$.request.frontend", "frontend and version must be strings")
    raw = core.raw
    sources = core.sources(stage, source_root=source_root)
    revised_contract = raw.get("schema_version") in {"1.1.0", "1.2.0"}
    # RTL validation and simulation share one authored source/options stage.
    # The frontend still identifies the exact compiler or simulator argv.
    options_stage = "simulation" if stage in {"validation", "simulation"} else stage
    stage_options = raw.get("tool_options", {}).get(options_stage, {})
    tool_options = {
        "defines": list(stage_options.get("defines", [])),
        "flags": list(stage_options.get("flags", {}).get(frontend, [])),
    }
    top = _required(raw.get("elaboration", {}).get("top"), "$.elaboration.top")
    design = raw.get("design", {})
    selected = design.get("selected_values", {})
    if selected and catalog is None:
        raise ContractError("unavailable", "$.catalog", "selected values require a catalog")
    if selected:
        parameters = project_selected_values(family=design["family"],
                                             selected_values=selected, catalog=catalog,
                                             original_top=top)
    else:
        parameters = {"family": design.get("family"), "selected_values": {},
                      "selected_names_order": [], "bindings": {},
                      "verilog_params": {}, "vhdl_generics": {},
                      "generator_inputs": {}, "top_module": top}
    exception = raw.get("execution", {}).get(stage)
    policy = resolve_execution_policy(defaults=defaults, core_exception=exception,
                                      request=request.get("execution", {}), frontend=frontend)
    revision_origin = "core" if raw.get("source_revision") == source_revision else "request"
    if "source_revision" in raw and raw["source_revision"] != source_revision:
        raise ContractError("source_revision_mismatch", "$.source_revision",
                            "requested revision differs from authored pin")

    provenance: dict[str, Any] = {}
    def record(path: str, value: Any, origin: str, status: str = "declared",
               evidence_ref: str | None = None) -> None:
        provenance[path] = {"value": value, "origin": origin, "status": status,
                            "evidence_ref": evidence_ref,
                            "source_revision": source_revision,
                            "resolver_version": RESOLVER_VERSION}

    record("config_key", core.config_key, "core.config_key")
    record("core_digest", core.core_digest, "core")
    record("source_revision", source_revision, revision_origin)
    record("stage", stage, "request")
    record("frontend", frontend, "request")
    record("frontend_version", version, "request")
    record("rtl_files", sources["rtl_files"], "core.source_sets")
    if sources["source_files"] is not None:
        record("source_files", sources["source_files"], "core.source_sets")
    record("include_dirs", sources["include_dirs"], "core.source_sets")
    record("vhdl_libraries", sources["vhdl_libraries"], "core.source_sets.vhdl")
    if revised_contract:
        record("tool_options.defines", tool_options["defines"],
               f"core.tool_options.{options_stage}.defines"
               if "defines" in stage_options else "default")
        record("tool_options.flags", tool_options["flags"],
               f"core.tool_options.{options_stage}.flags.{frontend}"
               if frontend in stage_options.get("flags", {}) else "default")
    record("source_list_digest", canonical_digest(sources), "resolver")
    record("top", parameters["top_module"], "catalog" if parameters["top_module"] != top else "core.elaboration")
    for name in parameters["selected_names_order"]:
        record(f"design.selected_values.{name}", selected[name], f"core.design + catalog.{design['family']}.{name}")
        record(f"design.bindings.{name}", parameters["bindings"][name],
               f"catalog.{design['family']}.{name}")
    for field in ("verilog_params", "vhdl_generics", "generator_inputs"):
        record(f"design.{field}", parameters[field], "catalog" if selected else "empty_selection")
    for path, origin in policy["origins"].items():
        keys = path.split(".")[2:]
        value = policy["settings"]
        for key in keys:
            value = value[key]
        record("execution." + ".".join(keys), value, origin,
               evidence_ref=exception.get("evidence_ref") if origin == "core" else None)
    integration = raw.get("integration", {})
    wrapper_generics = integration.get("wrapper", {}).get("vhdl_generics")
    if wrapper_generics is not None:
        core_generic_names = {name.lower() for name in parameters["vhdl_generics"]}
        wrapper_generic_names = [name.lower() for name in wrapper_generics]
        if (len(wrapper_generic_names) != len(set(wrapper_generic_names))
                or core_generic_names.intersection(wrapper_generic_names)):
            raise ContractError("conflicting_generic", "$.integration.wrapper.vhdl_generics",
                                "wrapper and core generic selections overlap")
        record("integration.wrapper.vhdl_generics", wrapper_generics,
               "core.integration.wrapper.vhdl_generics")
    if "bindings" in integration:
        record("integration.bindings", integration["bindings"], "core.integration")
    job = {"kind": "effective-job", "schema_version": "1.0.0",
           "resolver_version": RESOLVER_VERSION, "consumer": consumer,
           "config_key": core.config_key, "core_digest": core.core_digest,
           "source_revision": source_revision, "stage": stage,
           "frontend": frontend, "frontend_version": version,
           "rtl_files": sources["rtl_files"],
           "source_list_digest": canonical_digest(sources),
           "include_dirs": sources["include_dirs"],
           "vhdl_libraries": sources["vhdl_libraries"],
           "top": parameters["top_module"], "design": parameters,
           "execution": policy["settings"],
           "provenance": provenance}
    if sources["source_files"] is not None:
        job["source_files"] = sources["source_files"]
    if revised_contract:
        job["tool_options"] = tool_options
    if "bindings" in integration:
        job["integration_bindings"] = integration["bindings"]
    if wrapper_generics is not None:
        job["integration_wrapper_vhdl_generics"] = wrapper_generics
    return EffectiveJob(json.dumps(job, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
