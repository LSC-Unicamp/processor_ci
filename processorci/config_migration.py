"""Conservative migration of sealed flat catalog configs to neutral drafts.

The drafts are structural projections, not Discover validation receipts or
qualified jobs. The original flat files remain the authority for unmapped
fields, which are listed in the migration report.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from processorci.catalog import CatalogEntry
from processorci.contracts import contract_api


_MAPPED = frozenset({
    "name", "folder", "repository", "top_module", "files", "include_dirs",
    "source_files", "march", "description", "license", "notes", "pre_script",
    "work_library", "sim_files",
})


def _source_path(entry: Any) -> str:
    if isinstance(entry, str) and entry:
        return entry
    if isinstance(entry, dict) and set(entry) <= {"file", "library"}:
        path = entry.get("file")
        if isinstance(path, str) and path:
            return path
    raise ValueError("files contains an invalid source entry")


def _unique_sources(entries: list[Any]) -> tuple[list[Any], list[dict[str, Any]]]:
    """Collapse only byte-identical repeated entries, recording their positions."""
    unique: list[Any] = []
    first: dict[str, tuple[int, Any]] = {}
    normalizations: list[dict[str, Any]] = []
    for index, item in enumerate(entries):
        path = _source_path(item)
        if path in first:
            first_index, original = first[path]
            if item != original:
                raise ValueError(f"conflicting source records for {path}")
            normalizations.append({"kind": "duplicate_source_occurrence_removed",
                                   "path": path, "first_index": first_index,
                                   "removed_index": index})
        else:
            first[path] = index, item
            unique.append(item)
    return unique, normalizations


def _simulation_stage(base: list[Any], simulation: list[Any],
                      evidence_ref: str) -> dict[str, Any]:
    base_paths = [_source_path(item) for item in base]
    sim_paths = [_source_path(item) for item in simulation]
    if len(sim_paths) != len(set(sim_paths)):
        raise ValueError("sim_files contains duplicate source paths")
    base_by_path = dict(zip(base_paths, base))
    sim_by_path = dict(zip(sim_paths, simulation))
    for path in set(base_paths) & set(sim_paths):
        if base_by_path[path] != sim_by_path[path]:
            raise ValueError(f"sim_files changes the source record for {path}")
    base_set, sim_set = set(base_paths), set(sim_paths)
    excluded = [path for path in base_paths if path not in sim_set]
    included = [item for item in simulation if _source_path(item) not in base_set]
    stage: dict[str, Any] = {}
    if excluded:
        stage["exclude"] = excluded
    if included:
        stage["include"] = included
    resolved_order = [path for path in base_paths if path in sim_set]
    resolved_order.extend(_source_path(item) for item in included)
    if resolved_order != sim_paths:
        stage["ordered_override"] = {
            "files": sim_paths,
            "reason": "Preserve the sealed flat sim_files compilation order",
            "evidence_ref": evidence_ref,
            "review_target": "simulation",
        }
    return stage


def migrate_entry(entry: CatalogEntry) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Return a schema checked draft and an explicit per-entry disposition."""
    source_bytes = entry.config_path.read_bytes()
    if hashlib.sha256(source_bytes).hexdigest() != entry.config_sha256:
        raise ValueError(f"catalog source changed: {entry.config_key}")
    flat = json.loads(source_bytes)
    if not isinstance(flat, dict):
        raise ValueError(f"catalog source is not an object: {entry.config_key}")
    files = flat.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError(f"files is absent or empty: {entry.config_key}")
    files, normalizations = _unique_sources(files)
    simulation = flat.get("sim_files")
    if simulation is not None and not isinstance(simulation, list):
        raise ValueError(f"sim_files is not a list: {entry.config_key}")
    evidence_ref = (f"configs/{entry.catalog_id}/cores/{entry.config_key}.json"
                    f"#sha256={entry.config_sha256};field=sim_files")
    stage = _simulation_stage(files, simulation, evidence_ref) if simulation else {}
    disposition: dict[str, Any] = {
        "config_key": entry.config_key,
        "source_path": f"configs/{entry.catalog_id}/cores/{entry.config_key}.json",
        "source_sha256": entry.config_sha256,
        "source_revision": entry.source_revision,
        "status": "draft",
        "blockers": [],
        "source_normalizations": normalizations,
        "simulation_stage_projected": bool(stage),
        "unmapped_fields": sorted(set(flat) - _MAPPED),
        "patch_review_required": entry.patch_required or bool(flat.get("patch")),
        "qualification": "not_run",
    }
    source_sets: dict[str, Any] = {"files": files}
    for key in ("include_dirs", "source_files"):
        if key in flat:
            source_sets[key] = flat[key]
    if flat.get("work_library"):
        source_sets["vhdl"] = {"default_library": flat["work_library"]}
    if stage:
        source_sets["stages"] = {"simulation": stage}
    draft: dict[str, Any] = {
        "kind": "core-config",
        "schema_version": "1.2.0",
        "config_key": entry.config_key,
        "name": flat["name"],
        "folder": flat["folder"],
        "repository": flat["repository"],
        "source_revision": entry.source_revision,
        "source_sets": source_sets,
        "elaboration": {"top": flat["top_module"]},
    }
    for key in ("description", "license", "notes"):
        if key in flat:
            draft[key] = flat[key]
    if flat.get("march"):
        draft["isa"] = {"claim": flat["march"], "status": "declared"}
    if flat.get("pre_script"):
        draft["preparation"] = {"generator": {"command": flat["pre_script"]}}

    # Use the pinned Infrastructure contract, including its source resolver.
    contract = contract_api().load_core(draft, config_key=entry.config_key)
    normal = contract.sources("normal")["rtl_files"]
    selected = contract.sources("simulation")["rtl_files"]
    if normal != [_source_path(item) for item in files]:
        raise ValueError(f"normal source projection differs: {entry.config_key}")
    expected_sim = [_source_path(item) for item in (simulation or files)]
    if selected != expected_sim:
        raise ValueError(f"simulation source projection differs: {entry.config_key}")
    return draft, disposition


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
