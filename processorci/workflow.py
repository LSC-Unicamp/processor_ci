"""First URL-only intake, Discover handoff, and durable partial run."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any, Callable

from processorci.adapters.discover import (
    DiscoveryResult, RevalidationResult, revalidate_discover, run_discover,
)
from processorci.adapters.wrapper import WrapperHandoff, run_wrapper_workflow
from processorci.contracts import vendored_contracts
from processorci.generator_profiles import select_generator_profile
from processorci.registry import CoreRegistry
from processorci.repository import (
    RepositoryRevision, canonical_repository_url, fetch_repository,
)
from processorci.results import RunStore


_COMPONENTS = (
    "communication", "controller", "discover",
    "inspector", "perf", "tests", "wrapper",
)


def component_pins(repository_root: Path) -> dict[str, str]:
    """Read seven gitlinks and verify the byte-pinned contracts snapshot."""
    root = Path(repository_root).resolve(strict=True)
    pins: dict[str, str] = {}
    for name in _COMPONENTS:
        relative = f"components/{name}"
        index = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--stage", "--", relative],
            capture_output=True, text=True, check=False, timeout=10,
        )
        rows = index.stdout.strip().splitlines()
        if index.returncode or len(rows) != 1:
            raise ValueError(f"component {name} has no pinned gitlink")
        fields = rows[0].split()
        if len(fields) < 4 or fields[0] != "160000" or len(fields[1]) != 40:
            raise ValueError(f"component {name} has an invalid gitlink")
        checkout = root / relative
        actual = subprocess.run(
            ["git", "-C", str(checkout), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=False, timeout=10,
        )
        if actual.returncode or actual.stdout.strip() != fields[1]:
            raise ValueError(f"component {name} checkout differs from its gitlink")
        pins[name] = fields[1]
    contracts = vendored_contracts()
    pins["configuration_contracts"] = contracts.upstream_revision
    pins["configuration_contracts_vendor"] = contracts.manifest_sha256
    return pins


def _save_artifact(source: str, destination: Path, expected_sha256: str) -> Path:
    """Keep selected Discover evidence outside disposable execution scratch."""
    item = Path(source)
    data = item.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("Discover artifact changed before admission")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if hashlib.sha256(destination.read_bytes()).hexdigest() != expected_sha256:
            raise ValueError("admitted artifact path has different bytes")
        return destination
    fd, temporary = tempfile.mkstemp(prefix=".artifact-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def _previous_artifacts(state: Path, entry: dict) -> tuple[Path, Path, str]:
    """Resolve an admitted config and its original report within the run store."""
    selected = entry["config"]
    relative = Path(selected["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("admitted config path escapes state directory")
    path = state / relative
    report = path.with_name("discover-report.json")
    if path.is_symlink() or report.is_symlink() or not path.is_file() or not report.is_file():
        raise ValueError("admitted config or Discover report is unavailable")
    config, report = path.resolve(strict=True), report.resolve(strict=True)
    if not config.is_relative_to(state) or not report.is_relative_to(state):
        raise ValueError("admitted artifacts escape state directory")
    if hashlib.sha256(config.read_bytes()).hexdigest() != selected["digest"]:
        raise ValueError("admitted config digest changed")
    return config, report, selected["digest"]


def _blocked_downstream(store: RunStore, run_id: str, reason: str,
                        stages: tuple[str, ...] = ("wrapper", "inspector", "tests", "perf")) -> None:
    for stage in stages:
        store.record_stage(run_id, stage, "blocked", details={"reason": reason})


def _frontend(config_path: Path) -> str | None:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    source_sets = config.get("source_sets", {})
    files = source_sets.get("files") if isinstance(source_sets, dict) else None
    if not isinstance(files, list) or not files or not all(isinstance(p, str) for p in files):
        return None
    suffixes = {Path(name).suffix.lower() for name in files}
    if suffixes <= {".v", ".sv", ".vh", ".svh"}:
        return "verilator"
    if suffixes <= {".vhd", ".vhdl"}:
        return "ghdl"
    return None


def _record_wrapper(store: RunStore, run_id: str, result: WrapperHandoff) -> None:
    for step in result.steps:
        store.record_stage(
            run_id, "wrapper_step", step.status,
            Path(step.stdout_path).read_bytes(), Path(step.stderr_path).read_bytes(),
            details={"operation": step.operation, "argv": list(step.argv),
                     "return_code": step.return_code, "record_id": step.record_id},
        )
    if result.candidate_artifact:
        store.record_artifact(run_id, "wrapper", result.candidate_artifact)
    status = ("passed" if result.status == "qualified" else
              "blocked" if result.status in {"unsupported", "behavior_only"} else "failed")
    store.record_stage(run_id, "wrapper", status, details=result.as_dict())


def onboard(
    url: str,
    *,
    state_root: Path,
    repository_root: Path,
    branch: str | None = None,
    max_candidates: int = 3,
    discover_timeout: int = 900,
    allow_local: bool = False,
    fetcher: Callable[..., RepositoryRevision] = fetch_repository,
    discover_runner: Callable[..., DiscoveryResult] = run_discover,
    revalidation_runner: Callable[..., RevalidationResult] = revalidate_discover,
    wrapper_runner: Callable[..., WrapperHandoff] = run_wrapper_workflow,
    pins: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run the first finite URL-only slice and report every unqualified stage.

    This does not turn a Discover frontend pass into Wrapper or RTL evidence.
    Later stage adapters replace the explicit blocked receipts below.
    """
    state = Path(state_root).resolve()
    state.mkdir(parents=True, exist_ok=True)
    canonical_repository_url(url, allow_local=allow_local)
    contracts = vendored_contracts()
    selected_pins = dict(pins) if pins is not None else component_pins(repository_root)
    expected_contract_pins = {
        "configuration_contracts": contracts.upstream_revision,
        "configuration_contracts_vendor": contracts.manifest_sha256,
    }
    if any(selected_pins.get(name, value) != value for name, value in expected_contract_pins.items()):
        raise ValueError("selected configuration contracts differ from vendored snapshot")
    selected_pins.update(expected_contract_pins)
    revision = fetcher(url, state / "repositories", branch=branch, allow_local=allow_local)
    registry = CoreRegistry(state / "registry.json")
    previous = registry.get(revision.core_key)
    registry.upsert_observed(revision)
    store = RunStore(state)
    run_id = store.start_run(
        revision.core_key, revision.branch, revision.sha,
        previous["config"]["digest"] if previous and previous.get("config") else None,
        selected_pins,
    )
    assets = revision.assets.as_dict()
    store.record_stage(run_id, "source", "passed" if assets["complete"] else "blocked", details={
        "url": revision.url, "branch": revision.branch, "sha": revision.sha,
        "checkout": str(revision.checkout), "assets": assets,
    })
    try:
        if not assets["complete"]:
            reason = f"source assets incomplete: {assets['block_code']}"
            store.record_stage(run_id, "discover", "blocked", details={"reason": reason})
            _blocked_downstream(store, run_id, reason)
            final = store.finish_run(run_id, "blocked", summary={
                "reason": reason, "source_assets": assets,
            })
            registry.mark_tested(revision.core_key, revision.sha, qualified=False)
            return final
        if previous and previous.get("config"):
            config, report, config_sha = _previous_artifacts(state, previous)
            replay = revalidation_runner(
                config_path=config, prior_report_path=report,
                source_root=revision.checkout,
                output_root=state / "work" / run_id / "discover",
                component_root=Path(repository_root) / "components" / "discover",
                extra_python_paths=(contracts.root,),
            )
            stage_status = ("passed" if replay.status == "validated" else
                            "blocked" if replay.status == "blocked" else "failed")
            store.record_stage(
                run_id, "discover", stage_status,
                Path(replay.stdout_path).read_bytes(), Path(replay.stderr_path).read_bytes(),
                details=replay.as_dict(),
            )
            for artifact in (replay.receipt_path, replay.log_path):
                if artifact:
                    store.record_artifact(run_id, "discover", artifact)
            if replay.status != "validated":
                reason = f"Discover revalidation {replay.status}: {replay.reason}"
                _blocked_downstream(store, run_id, reason)
                final = store.finish_run(run_id, "blocked" if stage_status == "blocked" else "failed",
                                         summary={"reason": reason, "config_path": str(config)})
                registry.mark_tested(revision.core_key, revision.sha, qualified=False)
                return final
            if replay.config_sha256 != config_sha or replay.source_revision != revision.sha:
                raise ValueError("Discover revalidation identity differs from selected run")
            discovery_level = "frontend_revalidated"
        else:
            generator_profile = select_generator_profile(state, revision.url, revision.sha)
            generator_args = ({"generator_profile": generator_profile} if generator_profile else {})
            discover = discover_runner(
                repository_url=revision.url,
                source_root=revision.checkout,
                output_root=state / "work" / run_id / "discover",
                component_root=Path(repository_root) / "components" / "discover",
                core_name=revision.core_key.replace("/", "_"),
                max_candidates=max_candidates,
                timeout_seconds=discover_timeout,
                extra_python_paths=(contracts.root,),
                **generator_args,
            )
            stage_status = "passed" if discover.status == "validated" else (
                "blocked" if discover.status in {"blocked", "no_success"} else "failed"
            )
            store.record_stage(
                run_id, "discover", stage_status,
                Path(discover.stdout_path).read_bytes(), Path(discover.stderr_path).read_bytes(),
                details=discover.as_dict() | ({"generator_profile": {
                    "manifest_sha256": generator_profile.manifest_sha256,
                    "catalog_sha256": generator_profile.catalog_sha256,
                    "top_module": generator_profile.top_module,
                    "max_candidates": generator_profile.max_candidates,
                }} if generator_profile else {}),
            )
            if generator_profile:
                store.record_artifact(run_id, "discover", Path(discover.stdout_path).parent / "generator-tools.json")
            if discover.report_path:
                store.record_artifact(run_id, "discover", discover.report_path)
            if discover.config_path:
                store.record_artifact(run_id, "discover", discover.config_path)
            if discover.status != "validated":
                reason = f"Discover {discover.status}: {discover.reason}"
                _blocked_downstream(store, run_id, reason)
                final = store.finish_run(run_id, "blocked" if stage_status == "blocked" else "failed",
                                         summary={"reason": reason})
                registry.mark_tested(revision.core_key, revision.sha, qualified=False)
                return final
            if not discover.config_path or not discover.config_sha256 or not discover.report_path or not discover.report_sha256:
                raise ValueError("validated Discover result has incomplete artifact identity")
            artifact_root = state / "configs" / revision.core_key / discover.config_sha256
            config = _save_artifact(discover.config_path,
                                    artifact_root / Path(discover.config_path).name,
                                    discover.config_sha256)
            report = _save_artifact(discover.report_path, artifact_root / "discover-report.json",
                                    discover.report_sha256)
            config_sha = discover.config_sha256
            store.bind_config(run_id, config_sha)
            registry.attach_config(revision.core_key, digest=config_sha,
                                   path=str(config.relative_to(state)))
            discovery_level = discover.validation_level
        frontend = _frontend(config)
        config_object = json.loads(config.read_text(encoding="utf-8"))
        preparation = config_object.get("preparation")
        generated = isinstance(preparation, dict) and isinstance(preparation.get("generator"), dict)
        wrapper_result = None
        if frontend is None:
            reason = "Discover config has no single Verilog or VHDL frontend"
            store.record_stage(run_id, "wrapper", "blocked", details={"reason": reason})
            terminal = "blocked"
        else:
            wrapper_result = wrapper_runner(
                config_path=config, source_root=revision.checkout,
                component_root=Path(repository_root) / "components" / "wrapper",
                output_root=state / "work" / run_id / "wrapper",
                frontend=frontend, expected_source_revision=revision.sha,
                expected_config_sha256=config_sha,
                extra_python_paths=(contracts.root,),
                **({"discover_report_path": report} if generated else {}),
            )
            _record_wrapper(store, run_id, wrapper_result)
            reason = ("Inspector, Tests and Perf execution is not integrated"
                      if wrapper_result.status == "qualified" else
                      f"Wrapper {wrapper_result.status}: {wrapper_result.reason}")
            terminal = "failed" if wrapper_result.status == "failed" else "blocked"
        _blocked_downstream(store, run_id, reason, ("inspector", "tests", "perf"))
        final = store.finish_run(run_id, terminal, summary={
            "reason": reason, "config_path": str(config), "discover_report_path": str(report),
            "discover_validation_level": discovery_level,
            "wrapper_qualification": wrapper_result.qualification if wrapper_result else "none",
        })
        registry.mark_tested(revision.core_key, revision.sha, qualified=False)
        return final
    except Exception as exc:
        store.record_stage(run_id, "orchestration", "crashed", stderr=str(exc),
                           details={"error_type": type(exc).__name__})
        final = store.finish_run(run_id, "crashed", summary={"reason": str(exc)})
        registry.mark_tested(revision.core_key, revision.sha, qualified=False)
        return final
    finally:
        shutil.rmtree(state / "work" / run_id, ignore_errors=True)
