"""Separate submitted-config lint and supplied-Wrapper qualification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Callable
from uuid import uuid4

from processorci.adapters.discover import ConfigValidationResult, validate_submitted_config
from processorci.adapters.wrapper import WrapperHandoff, run_wrapper_workflow
from processorci.contracts import contract_api, infrastructure_contracts
from processorci.input_intake import prepare_inputs, verify_input_snapshot
from processorci.repository import RepositoryRevision, canonical_repository_url, fetch_repository
from processorci.scheduler.storage import atomic_json
from processorci.workflow import component_pins


def _frontend(files: list[str]) -> str | None:
    if not isinstance(files, list) or not files or not all(isinstance(name, str) for name in files):
        return None
    suffixes = {Path(name).suffix.lower() for name in files}
    if suffixes <= {".v", ".sv"}:
        return "verilator"
    if suffixes <= {".vhd", ".vhdl"}:
        return "ghdl"
    return None


def _repository_from_config(config_path: Path) -> str:
    submitted = Path(config_path)
    if (submitted.is_symlink() or not submitted.is_file()
            or submitted.stat().st_size > 4 * 1024 * 1024):
        raise ValueError("submitted config is unavailable or too large")
    contents = json.loads(submitted.read_bytes())
    if not isinstance(contents, dict) or not isinstance(contents.get("repository"), str):
        raise ValueError("submitted config has no repository URL")
    return contents["repository"]


def validate_config_workflow(
    *, url: str | None, config_path: Path, state_root: Path, repository_root: Path,
    source_revision: str | None = None, top_module: str | None = None,
    branch: str | None = None,
    fetcher: Callable[..., RepositoryRevision] = fetch_repository,
    lint_runner: Callable[..., ConfigValidationResult] = validate_submitted_config,
    pins: dict[str, str] | None = None,
) -> dict:
    """Validate only schema, selected source closure and frontend lint."""
    state = Path(state_root).resolve()
    root = Path(repository_root).resolve(strict=True)
    if url is None:
        url = _repository_from_config(config_path)
    selected_pins = dict(pins) if pins is not None else component_pins(root)
    snapshot = prepare_inputs(url=url, state_root=state, config_path=config_path,
                              source_revision=source_revision, top_module=top_module)
    selected = verify_input_snapshot(Path(snapshot["manifest_path"]))
    config = Path(snapshot["config_path"])
    if not config.is_file():
        raise ValueError("submitted config snapshot is unavailable")
    config_sha = selected["config"]["sha256"]
    if hashlib.sha256(config.read_bytes()).hexdigest() != config_sha:
        raise ValueError("submitted config snapshot changed")
    selected_doc = contract_api().load_core(json.loads(config.read_bytes()))
    document = selected_doc.raw
    canonical, _ = canonical_repository_url(url)
    if canonical_repository_url(document["repository"])[0] != canonical:
        raise ValueError("submitted config repository differs from selected URL")
    if top_module is not None and document["elaboration"]["top"] != top_module:
        raise ValueError("submitted config top differs from requested top")
    pin = source_revision or document.get("source_revision")
    revision = fetcher(url, state / "repositories",
                       **({"selected_sha": pin} if pin else {}),
                       **({"branch": branch} if branch else {}))
    if revision.url != canonical or (pin is not None and revision.sha != pin):
        raise ValueError("fetched source differs from submitted config identity")
    run_root = state / "validation-runs" / uuid4().hex
    run_root.mkdir(parents=True, mode=0o700, exist_ok=False)
    receipt_path = run_root / "receipt.json"
    base = {"schema_version": 1, "mode": "config-validation",
            "repository": canonical, "source_revision": revision.sha,
            "branch": revision.branch,
            "source_root": str(revision.checkout), "config_sha256": config_sha,
            "config_snapshot": str(config), "input_snapshot_id": selected["snapshot_id"],
            "input_manifest_path": snapshot["manifest_path"],
            "source_assets": revision.assets.as_dict(), "component_pins": selected_pins}

    def finish(status: str, reason: str, *, lint: ConfigValidationResult | None = None) -> dict:
        record = {**base, "status": status, "reason": reason,
                  "lint": lint.as_dict() if lint else None}
        atomic_json(receipt_path, record)
        return {"status": status, "reason": reason,
                "config_sha256": config_sha, "source_revision": revision.sha,
                "lint_status": lint.status if lint else "not_run",
                "receipt_path": str(receipt_path)}

    if not revision.assets.complete:
        return finish("blocked", f"source assets incomplete: {revision.assets.block_code}")
    try:
        files = selected_doc.sources("validation", source_root=revision.checkout)["rtl_files"]
    except (OSError, ValueError) as exc:
        return finish("failed", f"selected config source set is invalid: {exc}")
    frontend = _frontend(files)
    if frontend is None:
        return finish("unsupported", "selected config has no single Verilog or VHDL frontend")
    contracts = infrastructure_contracts()
    try:
        lint = lint_runner(config_path=config, source_root=revision.checkout,
                           output_root=run_root / "discover",
                           component_root=root / "components/discover",
                           frontend=frontend, extra_python_paths=(contracts.root,))
    except (OSError, RuntimeError, ValueError) as exc:
        return finish("failed", f"selected source lint could not run: {exc}")
    if (lint.status != "validated" or lint.config_sha256 != config_sha
            or lint.source_revision != revision.sha or lint.frontend != frontend):
        return finish("failed", f"selected source lint failed: {lint.reason}", lint=lint)
    try:
        verify_input_snapshot(Path(snapshot["manifest_path"]))
    except (OSError, ValueError) as exc:
        return finish("failed", f"submitted config changed during lint: {exc}", lint=lint)
    base["frontend"] = frontend
    return finish("passed", "submitted config and selected frontend lint passed", lint=lint)


def validate_wrapper_workflow(
    *, config_validation_receipt: Path, wrapper_bundle: Path,
    state_root: Path, repository_root: Path,
    fetcher: Callable[..., RepositoryRevision] = fetch_repository,
    wrapper_runner: Callable[..., WrapperHandoff] = run_wrapper_workflow,
    pins: dict[str, str] | None = None,
) -> dict:
    """Qualify one supplied bundle against a prior passing config receipt."""
    state = Path(state_root).resolve()
    root = Path(repository_root).resolve(strict=True)
    selected_pins = dict(pins) if pins is not None else component_pins(root)
    receipt_path = Path(config_validation_receipt)
    if receipt_path.is_symlink() or not receipt_path.is_file():
        raise ValueError("config validation receipt is unavailable")
    receipt_path = receipt_path.resolve(strict=True)
    if (receipt_path.name != "receipt.json" or
            receipt_path.parent.parent != state / "validation-runs"):
        raise ValueError("config validation receipt is outside this state root")
    raw_receipt = receipt_path.read_bytes()
    prior = json.loads(raw_receipt)
    if (not isinstance(prior, dict) or prior.get("schema_version") != 1
            or prior.get("mode") != "config-validation" or prior.get("status") != "passed"
            or not isinstance(prior.get("lint"), dict)
            or prior["lint"].get("status") != "validated"
            or prior.get("component_pins") != selected_pins):
        raise ValueError("config validation receipt is not current and passing")
    canonical, _ = canonical_repository_url(prior["repository"])
    revision_pin = prior["source_revision"]
    config = Path(prior["config_snapshot"])
    manifest = Path(prior["input_manifest_path"])
    if (manifest.is_symlink() or not manifest.is_file() or
            not manifest.resolve(strict=True).is_relative_to(state) or
            config != manifest.parent / "config.json"):
        raise ValueError("validated config manifest path differs")
    if (config.is_symlink() or not config.is_file() or
            not config.resolve(strict=True).is_relative_to(state) or
            hashlib.sha256(config.read_bytes()).hexdigest() != prior["config_sha256"]):
        raise ValueError("validated config snapshot changed")
    saved_input = verify_input_snapshot(manifest)
    if (saved_input["snapshot_id"] != prior["input_snapshot_id"] or
            saved_input["config"]["sha256"] != prior["config_sha256"] or
            saved_input["repository"] != canonical):
        raise ValueError("validated config input identity changed")
    frontend = prior["frontend"]
    if frontend not in {"verilator", "ghdl"} or prior["lint"].get("frontend") != frontend:
        raise ValueError("config validation frontend differs")
    lint_receipt = receipt_path.parent / "discover" / "lint" / "receipt.json"
    if (prior["lint"].get("receipt_path") != str(lint_receipt)
            or lint_receipt.is_symlink() or not lint_receipt.is_file()):
        raise ValueError("validated source lint receipt is unavailable")
    lint_record = json.loads(lint_receipt.read_bytes())
    if (lint_record.get("status") != "validated" or
            lint_record.get("source_unchanged") is not True or
            lint_record.get("config_sha256") != prior["config_sha256"] or
            lint_record.get("source_revision") != revision_pin or
            lint_record.get("frontend") != frontend):
        raise ValueError("validated source lint receipt differs")
    branch = prior.get("branch")
    if branch is not None and (not isinstance(branch, str) or not branch):
        raise ValueError("config validation branch is malformed")
    revision = fetcher(canonical, state / "repositories", selected_sha=revision_pin,
                       **({"branch": branch} if branch else {}))
    if (revision.url != canonical or revision.sha != revision_pin
            or (branch is not None and revision.branch != branch)):
        raise ValueError("source revision differs from config validation")
    bundle = prepare_inputs(url=canonical, state_root=state,
                            wrapper_bundle=wrapper_bundle, source_revision=revision_pin)
    selected_bundle = verify_input_snapshot(Path(bundle["manifest_path"]))
    if not selected_bundle["wrapper_bundle"]:
        raise ValueError("supplied wrapper bundle is empty")
    run_root = state / "validation-runs" / uuid4().hex
    run_root.mkdir(parents=True, mode=0o700, exist_ok=False)
    result_path = run_root / "receipt.json"
    base = {"schema_version": 1, "mode": "wrapper-validation",
            "repository": canonical, "source_revision": revision.sha,
            "branch": revision.branch,
            "config_sha256": prior["config_sha256"], "frontend": frontend,
            "config_validation_receipt": str(receipt_path),
            "config_validation_sha256": hashlib.sha256(raw_receipt).hexdigest(),
            "wrapper_input_snapshot_id": selected_bundle["snapshot_id"],
            "component_pins": selected_pins}

    def finish(status: str, reason: str, wrapper: WrapperHandoff | None = None) -> dict:
        atomic_json(result_path, {**base, "status": status, "reason": reason,
                                  "wrapper": wrapper.as_dict() if wrapper else None})
        return {"status": status, "reason": reason,
                "config_sha256": prior["config_sha256"],
                "source_revision": revision.sha,
                "wrapper_status": wrapper.status if wrapper else "not_run",
                "receipt_path": str(result_path)}

    if not revision.assets.complete:
        return finish("blocked", f"source assets incomplete: {revision.assets.block_code}")
    contracts = infrastructure_contracts()
    try:
        wrapper = wrapper_runner(
            config_path=config, source_root=revision.checkout,
            component_root=root / "components/wrapper", output_root=run_root / "wrapper",
            frontend=frontend, expected_source_revision=revision.sha,
            expected_config_sha256=prior["config_sha256"],
            extra_python_paths=(contracts.root,),
            import_bundle_path=Path(bundle["wrapper_bundle_path"]),
        )
    except (OSError, RuntimeError, ValueError) as exc:
        return finish("failed", f"Wrapper validation could not run: {exc}")
    if (wrapper.source_revision != revision.sha
            or wrapper.config_sha256 != prior["config_sha256"]
            or wrapper.frontend != frontend
            or wrapper.component_revision != selected_pins["wrapper"]):
        return finish("failed", "Wrapper validation identity differs from config job", wrapper)
    if wrapper.status == "qualified":
        return finish("passed", "supplied Wrapper passed applicable workloads", wrapper)
    if wrapper.status in {"behavior_only", "unsupported"}:
        return finish("incomplete", "supplied Wrapper qualification is incomplete", wrapper)
    return finish("failed", f"Wrapper validation failed: {wrapper.reason}", wrapper)
