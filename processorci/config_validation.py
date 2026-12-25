"""Validate a supplied config and Wrapper without registering or running a core."""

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


def validate_config_workflow(
    *, url: str | None, config_path: Path, state_root: Path, repository_root: Path,
    wrapper_bundle: Path | None = None, source_revision: str | None = None,
    top_module: str | None = None,
    fetcher: Callable[..., RepositoryRevision] = fetch_repository,
    lint_runner: Callable[..., ConfigValidationResult] = validate_submitted_config,
    wrapper_runner: Callable[..., WrapperHandoff] = run_wrapper_workflow,
    pins: dict[str, str] | None = None,
) -> dict:
    """Run schema, selected-source lint and selected Wrapper workloads in order."""
    state = Path(state_root).resolve()
    root = Path(repository_root).resolve(strict=True)
    if url is None:
        submitted = Path(config_path)
        if submitted.is_symlink() or not submitted.is_file() or submitted.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("submitted config is unavailable or too large")
        contents = json.loads(submitted.read_bytes())
        if not isinstance(contents, dict) or not isinstance(contents.get("repository"), str):
            raise ValueError("submitted config has no repository URL")
        url = contents["repository"]
    selected_pins = dict(pins) if pins is not None else component_pins(root)
    snapshot = prepare_inputs(url=url, state_root=state, config_path=config_path,
                              wrapper_bundle=wrapper_bundle,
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
                       **({"selected_sha": pin} if pin else {}))
    if revision.url != canonical or (pin is not None and revision.sha != pin):
        raise ValueError("fetched source differs from submitted config identity")
    run_root = state / "validation-runs" / uuid4().hex
    run_root.mkdir(parents=True, mode=0o700, exist_ok=False)
    receipt_path = run_root / "receipt.json"
    base = {"schema_version": 1, "mode": "config-and-wrapper-validation",
            "repository": canonical, "source_revision": revision.sha,
            "source_root": str(revision.checkout), "config_sha256": config_sha,
            "config_snapshot": str(config), "input_snapshot_id": selected["snapshot_id"],
            "source_assets": revision.assets.as_dict(), "component_pins": selected_pins}

    def finish(status: str, reason: str, *, lint: ConfigValidationResult | None = None,
               wrapper: WrapperHandoff | None = None) -> dict:
        record = {**base, "status": status, "reason": reason,
                  "lint": lint.as_dict() if lint else None,
                  "wrapper": wrapper.as_dict() if wrapper else None}
        atomic_json(receipt_path, record)
        return {"status": status, "reason": reason,
                "config_sha256": config_sha, "source_revision": revision.sha,
                "lint_status": lint.status if lint else "not_run",
                "wrapper_status": wrapper.status if wrapper else "not_run",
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
        return finish("failed", f"submitted inputs changed before Wrapper: {exc}", lint=lint)
    try:
        wrapper = wrapper_runner(
            config_path=config, source_root=revision.checkout,
            component_root=root / "components/wrapper", output_root=run_root / "wrapper",
            frontend=frontend, expected_source_revision=revision.sha,
            expected_config_sha256=config_sha, extra_python_paths=(contracts.root,),
            **({"import_bundle_path": Path(snapshot["manifest_path"]).parent / "wrapper"}
               if selected["wrapper_bundle"] else {}),
        )
    except (OSError, RuntimeError, ValueError) as exc:
        return finish("failed", f"Wrapper validation could not run: {exc}", lint=lint)
    if (wrapper.source_revision != revision.sha or wrapper.config_sha256 != config_sha
            or wrapper.frontend != frontend):
        return finish("failed", "Wrapper validation identity differs from lint job",
                      lint=lint, wrapper=wrapper)
    if wrapper.status == "qualified":
        return finish("passed", "config lint and applicable Wrapper workloads passed",
                      lint=lint, wrapper=wrapper)
    if wrapper.status in {"behavior_only", "unsupported"}:
        return finish("incomplete", "config lint passed; Wrapper qualification is incomplete",
                      lint=lint, wrapper=wrapper)
    return finish("failed", f"Wrapper validation failed: {wrapper.reason}",
                  lint=lint, wrapper=wrapper)
