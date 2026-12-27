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
    "work_library",
})


def _source_path(entry: Any) -> str:
    if isinstance(entry, str) and entry:
        return entry
    if isinstance(entry, dict) and set(entry) <= {"file", "library"}:
        path = entry.get("file")
        if isinstance(path, str) and path:
            return path
    raise ValueError("files contains an invalid source entry")


def migrate_entry(entry: CatalogEntry) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Return a schema checked draft and an explicit per-entry disposition."""
    source_bytes = entry.config_path.read_bytes()
    if hashlib.sha256(source_bytes).hexdigest() != entry.config_sha256:
        raise ValueError(f"catalog source changed: {entry.config_key}")
    flat = json.loads(source_bytes)
    if not isinstance(flat, dict):
        raise ValueError(f"catalog source is not an object: {entry.config_key}")
    blockers: list[str] = []
    files = flat.get("files")
    if not isinstance(files, list) or not files:
        blockers.append("files is absent or empty")
    else:
        try:
            paths = [_source_path(item) for item in files]
            if len(paths) != len(set(paths)):
                blockers.append("files contains duplicate source paths")
        except ValueError as exc:
            blockers.append(str(exc))
    # A different sim_files selection requires an evidenced stage projection.
    # Guessing one here would change the inputs used by at least one consumer.
    simulation = flat.get("sim_files")
    if simulation and simulation != files:
        blockers.append("sim_files differs from files; stage selection needs review")
    disposition: dict[str, Any] = {
        "config_key": entry.config_key,
        "source_path": f"configs/{entry.catalog_id}/cores/{entry.config_key}.json",
        "source_sha256": entry.config_sha256,
        "source_revision": entry.source_revision,
        "status": "blocked" if blockers else "draft",
        "blockers": blockers,
        "unmapped_fields": sorted(set(flat) - _MAPPED),
        "patch_review_required": entry.patch_required or bool(flat.get("patch")),
        "qualification": "not_run",
    }
    if blockers:
        return None, disposition

    source_sets: dict[str, Any] = {"files": files}
    for key in ("include_dirs", "source_files"):
        if key in flat:
            source_sets[key] = flat[key]
    if flat.get("work_library"):
        source_sets["vhdl"] = {"default_library": flat["work_library"]}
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
    contract.sources("simulation")
    return draft, disposition


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
