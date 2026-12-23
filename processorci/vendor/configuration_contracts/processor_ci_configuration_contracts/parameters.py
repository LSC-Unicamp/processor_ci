"""Pure projection of selected family values into build bindings."""

from __future__ import annotations

import json
from typing import Any, Mapping

from .core import ContractError


_KINDS = frozenset({"verilog_top_param", "vhdl_generic", "top_module", "private_recipe"})


def project_selected_values(
    *, family: str, selected_values: Mapping[str, Any],
    catalog: Mapping[str, Any], original_top: str,
) -> dict[str, Any]:
    """Validate and project chosen values; defaults are not chosen values.

    The return object is detached from the caller's catalog and selection.
    Build bindings do not assert ISA or observed bus topology.
    """
    if not isinstance(family, str) or not family or "/" in family or ".." in family:
        raise ContractError("invalid_family", "$.design.family", "invalid catalog family")
    if not isinstance(selected_values, dict):
        raise ContractError("type", "$.design.selected_values", "expected an object")
    if not isinstance(catalog, dict) or not isinstance(catalog.get("parameters"), list):
        raise ContractError("type", "$.catalog.parameters", "expected an array")
    declared = {item.get("name"): item for item in catalog["parameters"]
                if isinstance(item, dict)}
    if len(declared) != len(catalog["parameters"]) or None in declared:
        raise ContractError("invalid_catalog", "$.catalog.parameters", "duplicate or unnamed declaration")
    chosen = json.loads(json.dumps(selected_values, ensure_ascii=False, allow_nan=False))
    bindings: dict[str, dict[str, Any]] = {}
    verilog_params: dict[str, str] = {}
    vhdl_generics: dict[str, str] = {}
    generator_inputs: dict[str, Any] = {}
    selected_top: str | None = None
    for name, value in chosen.items():
        path = f"$.design.selected_values.{name}"
        if name not in declared:
            raise ContractError("unknown_parameter", path, name)
        spec = declared[name]
        typ = spec.get("type")
        if typ == "bool":
            valid = type(value) is bool
        elif typ in {"int", "range"}:
            valid = type(value) is int
            if valid and "min" in spec:
                valid = value >= spec["min"]
            if valid and "max" in spec:
                valid = value <= spec["max"]
            if valid and "step" in spec:
                valid = (value - spec.get("min", 0)) % spec["step"] == 0
        elif typ == "enum":
            valid = any(type(value) is type(option) and value == option
                        for option in spec.get("values", []))
        else:
            raise ContractError("unsupported_parameter_type", path, str(typ))
        if not valid:
            raise ContractError("invalid_value", path, repr(value))
        application = spec.get("application")
        if not isinstance(application, dict) or application.get("kind") not in _KINDS:
            raise ContractError("missing_binding", path, "catalog application required")
        kind = application["kind"]
        if kind in {"verilog_top_param", "vhdl_generic"} and not application.get("target"):
            raise ContractError("missing_binding", path, "frontend target required")
        if kind == "private_recipe" and application.get("recipe") != family:
            raise ContractError("unsupported_recipe", path, "private recipe differs from family")
        encoding = application.get("encoding")
        if encoding and value not in encoding:
            raise ContractError("missing_encoding", path, repr(value))
        binding = json.loads(json.dumps(application, ensure_ascii=False, allow_nan=False))
        bindings[name] = binding
        if kind == "verilog_top_param":
            encoded = (encoding or {}).get(value, value)
            verilog_params[binding["target"]] = (
                "1" if encoded else "0") if type(encoded) is bool else str(encoded)
        elif kind == "vhdl_generic":
            vhdl_generics[binding["target"]] = (
                "true" if value else "false") if type(value) is bool else str(value)
        elif kind == "private_recipe":
            generator_inputs[name] = value
        else:
            if selected_top is not None:
                raise ContractError("multiple_top_selectors", path, "only one top selector supported")
            selected_top = str(value)
    return {
        "family": family,
        "selected_values": chosen,
        "selected_names_order": list(chosen),
        "bindings": bindings,
        "verilog_params": verilog_params,
        "vhdl_generics": vhdl_generics,
        "generator_inputs": generator_inputs,
        "top_module": selected_top if selected_top is not None else original_top,
    }
