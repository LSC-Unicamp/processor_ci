"""Pure resolution of one core's inline execution exception for a job.

This is a shadow contract component. It has no tool defaults of its own and
does not execute a frontend. Callers supply versioned defaults and a request.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from .core import ContractError


_METADATA = frozenset({"reason", "evidence_ref", "review_target"})
_FRONTENDS = frozenset({"verilator", "ghdl", "nvc", "iverilog", "slang", "yosys", "vivado", "bsc", "sbt"})


def _copy(value: Any, path: str) -> Any:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ContractError("invalid_json", path, str(exc)) from exc


def _object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ContractError("type", path, "expected an object")
    return value


def _prepare_layer(
    value: Mapping[str, Any], *, origin: str, frontend: str
) -> dict[str, Any]:
    data = _object(_copy(value, f"$.{origin}"), f"$.{origin}")
    if origin == "core":
        for name in _METADATA:
            if not isinstance(data.get(name), str) or not data[name]:
                raise ContractError("required", f"$.core.{name}",
                                    "core exception needs review metadata")
        for name in _METADATA:
            del data[name]
    elif any(name in data for name in _METADATA):
        raise ContractError("reserved", f"$.{origin}",
                            "review metadata belongs only to core exception")
    if "frontends" in data:
        choices = _object(data.pop("frontends"), f"$.{origin}.frontends")
        if any(name not in _FRONTENDS for name in choices):
            raise ContractError("unknown_frontend", f"$.{origin}.frontends",
                                "frontend key is not registered")
        if origin == "request" and any(name != frontend for name in choices):
            raise ContractError("cross_frontend_override", "$.request.frontends",
                                "request may override only its selected frontend")
        selected = choices.get(frontend, {})
        data["frontend"] = _object(selected, f"$.{origin}.frontends.{frontend}")
    return data


def _clear_origins(origins: dict[str, str], path: str) -> None:
    for key in list(origins):
        if key == path or key.startswith(path + "."):
            del origins[key]


def _mark_origins(origins: dict[str, str], path: str, value: Any, origin: str) -> None:
    if isinstance(value, dict):
        if not value:
            origins[path] = origin
        for key, child in value.items():
            _mark_origins(origins, f"{path}.{key}", child, origin)
    else:
        origins[path] = origin


def _replace_or_merge(
    old: Any, new: Any, *, path: str, origin: str,
    origins: dict[str, str],
) -> Any:
    if isinstance(new, dict) and "$op" in new:
        operation = new["$op"]
        if operation in {"append", "remove"}:
            if set(new) != {"$op", "items"} or not isinstance(new["items"], list):
                raise ContractError("invalid_operation", path, "list operation needs items")
            if not isinstance(old, list):
                raise ContractError("type_conflict", path, "list operation needs existing list")
            items = new["items"]
            if operation == "append":
                result = [*old, *items]
            else:
                result = list(old)
                for item in items:
                    if item not in result:
                        raise ContractError("unknown_removal", path, repr(item))
                    result.remove(item)
            _clear_origins(origins, path)
            _mark_origins(origins, path, result, origin)
            return result
        if operation == "remove_key":
            if (set(new) != {"$op", "path", "evidence_ref"}
                    or not isinstance(new["path"], str) or not new["path"]
                    or not isinstance(new["evidence_ref"], str) or not new["evidence_ref"]):
                raise ContractError("invalid_operation", path,
                                    "map removal needs a path and evidence_ref")
            if not isinstance(old, dict):
                raise ContractError("type_conflict", path, "map removal needs existing map")
            parts = new["path"].split(".")
            target = _copy(old, path)
            cursor = target
            for part in parts[:-1]:
                if not isinstance(cursor.get(part), dict):
                    raise ContractError("unknown_removal", path, new["path"])
                cursor = cursor[part]
            if parts[-1] not in cursor:
                raise ContractError("unknown_removal", path, new["path"])
            del cursor[parts[-1]]
            removed_path = path + "." + new["path"]
            _clear_origins(origins, removed_path)
            return target
        raise ContractError("invalid_operation", path, str(operation))

    if old is None or new is None:
        _clear_origins(origins, path)
        _mark_origins(origins, path, new, origin)
        return _copy(new, path)
    if isinstance(old, dict) and isinstance(new, dict):
        result = _copy(old, path)
        for key, value in new.items():
            child = f"{path}.{key}"
            if key in result:
                result[key] = _replace_or_merge(result[key], value, path=child,
                                                origin=origin, origins=origins)
            else:
                if isinstance(value, dict) and "$op" in value:
                    raise ContractError("unknown_operation_target", child,
                                        "operation needs an inherited value")
                result[key] = _copy(value, child)
                _mark_origins(origins, child, value, origin)
        return result
    if type(old) is not type(new):
        raise ContractError("type_conflict", path,
                            f"{type(old).__name__} cannot become {type(new).__name__}")
    _clear_origins(origins, path)
    _mark_origins(origins, path, new, origin)
    return _copy(new, path)


def resolve_execution_policy(
    *, defaults: Mapping[str, Any], core_exception: Mapping[str, Any] | None,
    request: Mapping[str, Any], frontend: str,
) -> dict[str, Any]:
    """Resolve defaults < core exception < request without mutating inputs.

    ``frontends`` contains named frontend-specific maps. Only the selected
    frontend enters the effective settings. Request settings for another
    frontend are a conflict. List append/remove and evidenced map key removal
    use explicit ``$op`` records; ordinary lists replace in full.
    """
    if frontend not in _FRONTENDS:
        raise ContractError("unknown_frontend", "$.frontend", frontend)
    layers = [
        ("default", _prepare_layer(defaults, origin="default", frontend=frontend)),
        ("core", _prepare_layer(core_exception, origin="core", frontend=frontend))
        if core_exception is not None else None,
        ("request", _prepare_layer(request, origin="request", frontend=frontend)),
    ]
    settings: dict[str, Any] = {}
    origins: dict[str, str] = {}
    for item in layers:
        if item is None:
            continue
        origin, layer = item
        settings = _replace_or_merge(settings, layer, path="$.settings",
                                     origin=origin, origins=origins)
    return {"settings": settings, "origins": origins}
