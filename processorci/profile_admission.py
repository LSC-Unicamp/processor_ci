"""Admit independently validated config and Wrapper receipts as one profile."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Callable

from processorci.contracts import contract_api
from processorci.input_intake import verify_input_snapshot
from processorci.registry import CoreRegistry
from processorci.repository import RepositoryRevision, canonical_repository_url, fetch_repository
from processorci.workflow import component_pins


_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_SHA64 = re.compile(r"[0-9a-f]{64}\Z")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _receipt(path: Path, state: Path) -> tuple[Path, bytes, dict]:
    selected = Path(path)
    if selected.is_symlink() or not selected.is_file():
        raise ValueError("validation receipt is unavailable")
    selected = selected.resolve(strict=True)
    if (selected.name != "receipt.json" or
            selected.parent.parent != state / "validation-runs"):
        raise ValueError("validation receipt is outside this state root")
    raw = selected.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise ValueError("validation receipt is malformed")
    return selected, raw, value


def _profile_evidence(wrapper_receipt: Path, state: Path, pins: dict[str, str]) -> dict:
    wrapper_path, wrapper_raw, selected = _receipt(wrapper_receipt, state)
    wrapper = selected.get("wrapper")
    if (selected.get("mode") != "wrapper-validation" or selected.get("status") != "passed"
            or selected.get("component_pins") != pins or not isinstance(wrapper, dict)
            or wrapper.get("status") != "qualified"
            or wrapper.get("qualification") != "fully_qualified"):
        raise ValueError("Wrapper validation is not current and fully qualified")
    if not isinstance(selected.get("config_validation_receipt"), str):
        raise ValueError("config validation receipt path is malformed")
    config_path, config_raw, config_receipt = _receipt(
        Path(selected["config_validation_receipt"]), state)
    lint = config_receipt.get("lint")
    if (selected.get("config_validation_sha256") != _sha(config_raw)
            or config_receipt.get("mode") != "config-validation"
            or config_receipt.get("status") != "passed"
            or config_receipt.get("component_pins") != pins
            or not isinstance(lint, dict) or lint.get("status") != "validated"):
        raise ValueError("config validation is not current and passing")
    source_sha = config_receipt.get("source_revision")
    branch = selected.get("branch")
    config_sha = config_receipt.get("config_sha256")
    frontend = config_receipt.get("frontend")
    candidate_sha = wrapper.get("candidate_sha256")
    bundle_sha = wrapper.get("imported_bundle_sha256")
    bundle_id = selected.get("wrapper_input_snapshot_id")
    if (not isinstance(source_sha, str) or not _SHA40.fullmatch(source_sha)
            or not isinstance(branch, str) or not branch
            or not isinstance(config_sha, str) or not _SHA64.fullmatch(config_sha)
            or not isinstance(candidate_sha, str) or not _SHA64.fullmatch(candidate_sha)
            or not isinstance(bundle_sha, str) or not _SHA64.fullmatch(bundle_sha)
            or not isinstance(bundle_id, str) or not _SHA64.fullmatch(bundle_id)
            or frontend not in {"verilator", "ghdl"}
            or any(selected.get(key) != value for key, value in (
                ("source_revision", source_sha), ("config_sha256", config_sha),
                ("frontend", frontend), ("branch", branch)))
            or any(wrapper.get(key) != value for key, value in (
                ("source_revision", source_sha), ("config_sha256", config_sha),
                ("frontend", frontend), ("component_revision", pins["wrapper"])))
            or lint.get("source_revision") != source_sha
            or lint.get("config_sha256") != config_sha
            or lint.get("frontend") != frontend
            or config_receipt.get("branch") not in (None, branch)):
        raise ValueError("config and Wrapper validation identities differ")
    if (not isinstance(config_receipt.get("config_snapshot"), str)
            or not isinstance(config_receipt.get("input_manifest_path"), str)
            or not isinstance(wrapper.get("candidate_artifact"), str)):
        raise ValueError("validated artifact paths are malformed")
    config = Path(config_receipt["config_snapshot"])
    manifest = Path(config_receipt["input_manifest_path"])
    lint_receipt = config_path.parent / "discover" / "lint" / "receipt.json"
    if (config != manifest.parent / "config.json"
            or manifest.is_symlink() or not manifest.is_file()
            or not manifest.resolve(strict=True).is_relative_to(state)
            or config.is_symlink() or not config.is_file()
            or not config.resolve(strict=True).is_relative_to(state)
            or _sha(config.read_bytes()) != config_sha
            or lint.get("receipt_path") != str(lint_receipt)
            or lint_receipt.is_symlink() or not lint_receipt.is_file()):
        raise ValueError("validated config or lint artifact changed")
    input_row = verify_input_snapshot(manifest)
    lint_row = json.loads(lint_receipt.read_bytes())
    if (not isinstance(lint_row, dict)
            or not isinstance(input_row.get("config"), dict)
            or input_row.get("snapshot_id") != config_receipt.get("input_snapshot_id")
            or input_row["config"].get("sha256") != config_sha
            or lint_row.get("status") != "validated"
            or lint_row.get("source_unchanged") is not True
            or any(lint_row.get(key) != value for key, value in (
                ("source_revision", source_sha), ("config_sha256", config_sha),
                ("frontend", frontend)))):
        raise ValueError("validated config or lint identity changed")
    bundle_manifest = state / "input-snapshots" / bundle_id / "manifest.json"
    bundle_row = verify_input_snapshot(bundle_manifest)
    if (bundle_row.get("snapshot_id") != selected.get("wrapper_input_snapshot_id")
            or bundle_row.get("repository") != input_row.get("repository")
            or bundle_row.get("source_revision") != source_sha
            or not bundle_row.get("wrapper_bundle")):
        raise ValueError("validated Wrapper bundle identity changed")
    candidate = Path(wrapper["candidate_artifact"])
    if (candidate.is_symlink() or not candidate.is_file()
            or not candidate.resolve(strict=True).is_relative_to(state)
            or _sha(candidate.read_bytes()) != candidate_sha):
        raise ValueError("validated Wrapper candidate changed")
    required = wrapper.get("required_suite")
    if (not isinstance(required, list) or not required
            or required != wrapper.get("completed_suite")
            or wrapper.get("missing_suite") != []):
        raise ValueError("Wrapper required suite is incomplete")
    config_doc = contract_api().load_core(json.loads(config.read_bytes())).raw
    canonical, core_key = canonical_repository_url(config_doc["repository"])
    if (canonical != input_row.get("repository")
            or canonical != config_receipt.get("repository")
            or canonical != selected.get("repository")
            or config_doc.get("source_revision") not in (None, source_sha)):
        raise ValueError("validated core source identity differs")
    identity = {"repository": canonical, "core_key": core_key,
                "branch": branch,
                "source_revision": source_sha,
                "config_sha256": config_sha,
                "wrapper_candidate_sha256": candidate_sha,
                "wrapper_bundle_sha256": bundle_sha,
                "config_receipt_sha256": _sha(config_raw),
                "wrapper_receipt_sha256": _sha(wrapper_raw),
                "component_pins": pins}
    profile_id = _sha(json.dumps(identity, sort_keys=True,
                                 separators=(",", ":")).encode())
    return {"profile_id": profile_id, **identity,
            "top_module": config_doc["elaboration"]["top"],
            "frontend": frontend,
            "config_path": str(config.relative_to(state)),
            "wrapper_bundle_path": str(bundle_manifest.parent.relative_to(state) / "wrapper"),
            "config_validation_receipt": str(config_path.relative_to(state)),
            "wrapper_validation_receipt": str(wrapper_path.relative_to(state))}


def admit_profile(*, wrapper_validation_receipt: Path, state_root: Path,
                  repository_root: Path,
                  fetcher: Callable[..., RepositoryRevision] = fetch_repository,
                  pins: dict[str, str] | None = None) -> dict:
    """Register a numbered immutable profile after rechecking both receipts."""
    state = Path(state_root).resolve()
    selected_pins = dict(pins) if pins is not None else component_pins(repository_root)
    profile = _profile_evidence(wrapper_validation_receipt, state, selected_pins)
    revision = fetcher(profile["repository"], state / "repositories",
                       selected_sha=profile["source_revision"],
                       branch=profile["branch"])
    if (revision.url != profile["repository"] or revision.core_key != profile["core_key"]
            or revision.sha != profile["source_revision"]
            or revision.branch != profile["branch"] or not revision.assets.complete):
        raise ValueError("admitted source revision is unavailable or differs")
    registry = CoreRegistry(state / "registry.json")
    existing = registry.get(revision.core_key)
    if existing and (existing["url"] != revision.url or existing["branch"] != revision.branch):
        raise ValueError("admitted profile conflicts with tracked core branch")
    if existing is None:
        registry.upsert_observed(revision)
    elif revision.sha not in existing.get("observed_history", []):
        tip = fetcher(profile["repository"], state / "repositories",
                      branch=profile["branch"])
        if tip.sha != revision.sha:
            raise ValueError("new profile source revision is not the tracked branch tip")
        registry.upsert_observed(revision)
    admitted = registry.admit_profile(revision.core_key, profile)
    return {"status": "admitted", "core_key": revision.core_key,
            "profile_id": admitted["profile_id"], "version": admitted["version"],
            "source_revision": revision.sha,
            "config_sha256": admitted["config_sha256"],
            "wrapper_candidate_sha256": admitted["wrapper_candidate_sha256"]}


def load_admitted_profile(*, core_key: str, profile_id: str, state_root: Path,
                          repository_root: Path,
                          pins: dict[str, str] | None = None) -> dict:
    """Recheck an admitted profile before it is selected for a run."""
    state = Path(state_root).resolve()
    selected_pins = dict(pins) if pins is not None else component_pins(repository_root)
    entry = CoreRegistry(state / "registry.json").get(core_key)
    if entry is None or profile_id not in entry.get("profiles", {}):
        raise ValueError("admitted core profile is unavailable")
    saved = entry["profiles"][profile_id]
    selected = _profile_evidence(state / saved["wrapper_validation_receipt"],
                                 state, selected_pins)
    if saved != {**selected, "version": saved.get("version")}:
        raise ValueError("admitted profile evidence changed")
    return saved
