"""URL intake, pinned component handoffs, and durable partial run."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from dataclasses import replace
from typing import Any, Callable

from processorci.adapters.discover import (
    DiscoveryResult, RevalidationResult, revalidate_discover, run_discover,
)
from processorci.adapters.perf import inspect_perf_readiness
from processorci.adapters.perf_execution import execute_perf_job
from processorci.adapters.tests import select_tests
from processorci.adapters.wrapper import WrapperHandoff, run_wrapper_workflow
from processorci.contracts import contract_api, infrastructure_contracts
from processorci.custom_workloads import snapshot_custom_workload, select_custom_workload
from processorci.generator_profiles import select_generator_profile
from processorci.host_perf import discover_host_perf_targets
from processorci.input_intake import verify_input_snapshot
from processorci.perf_targets import REQUIRED_STAGES, select_perf_targets
from processorci.pico_target import (
    CORE_REVISION as PICO_CORE_REVISION,
    TEST_CASE_ID as PICO_TEST_CASE_ID,
    WRAPPER_CANDIDATE_SHA256 as PICO_WRAPPER_CANDIDATE_SHA256,
    materialize_pico_basic_harness, pico_basic_fact_claims,
    run_pico_controller_basic, select_pico_rv32i_pilot,
)
from processorci.registry import CoreRegistry
from processorci.reconcile import lock_reconciliation
from processorci.repository import (
    RepositoryError, RepositoryRevision, canonical_repository_url, fetch_repository,
)
from processorci.results import RunStore
from processorci.rtl_target import (
    materialize_vex_basic_harness, probe_vex_basic_target,
    vex_basic_applicability, vex_basic_fact_claims,
)
from processorci.serial_workload_target import (
    materialize_pico_serial_harness, materialize_vex_serial_harness,
    package_word_writes, pico_serial_fact_claims, vex_serial_fact_claims,
    run_pico_serial_workload, run_vex_serial_workload, select_serial_profile,
)
from processorci.stage_configs import publish_perf_stage_config
from processorci.test_profiles import select_test_isa_profile
from processorci.target_facts import build_target_fact_receipt
from processorci.test_execution import archive_selected_assets, preflight_tests
from processorci.test_filters import filter_test_selection


_COMPONENTS = (
    "communication", "controller", "discover",
    "infrastructure", "inspector", "perf", "tests", "wrapper",
)


def component_pins(repository_root: Path) -> dict[str, str]:
    """Read eight gitlinks and verify Infrastructure's pinned contract bytes."""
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
    contracts = infrastructure_contracts()
    pins["configuration_contracts_origin"] = contracts.source_revision
    pins["configuration_contracts_manifest"] = contracts.manifest_sha256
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


def _checked_component_digest(root: Path, relative: str) -> str:
    """Use only bytes selected by a component gitlink for an RTL target."""
    path = root / relative
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"selected component source is unavailable: {relative}")
    selected = path.read_bytes()
    committed = subprocess.run(
        ["git", "-C", str(root), "show", f"HEAD:{relative}"],
        capture_output=True, check=False, timeout=10,
    )
    if committed.returncode or committed.stdout != selected:
        raise ValueError(f"selected component source differs from gitlink: {relative}")
    return hashlib.sha256(selected).hexdigest()


def _has_generator(config_path: Path) -> bool:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        return False
    preparation = config.get("preparation")
    return isinstance(preparation, dict) and isinstance(preparation.get("generator"), dict)


def _catalog_source_parity(flat_path: Path, neutral_path: Path,
                           report_path: Path) -> tuple[bool, str]:
    """Admit only a small, exact flat-to-neutral frontend projection.

    This compares the selected compile inputs, not the historical wrapper's
    validation label. Wider flat fields need a reviewed migration and remain
    blocked rather than being dropped silently.
    """
    flat = json.loads(flat_path.read_bytes())
    neutral = json.loads(neutral_path.read_bytes())
    report = json.loads(report_path.read_bytes())
    if not all(isinstance(item, dict) for item in (flat, neutral, report)):
        return False, "catalog config or Discover artifact is malformed"
    allowed = {"name", "folder", "repository", "top_module", "files", "sim_files",
               "include_dirs", "march", "clock_port", "two_memory",
               "language_version", "extra_flags", "is_simulable",
               "synth_hardware_frontend"}
    extra = set(flat) - allowed
    if extra:
        return False, f"catalog fields lack reviewed neutral projection: {', '.join(sorted(extra))}"
    files = flat.get("sim_files") or flat.get("files")
    if (not isinstance(files, list) or not files or
            any(not isinstance(item, str) for item in files)
            or flat.get("sim_files") not in (None, [], flat.get("files"))):
        return False, "catalog simulation sources need a reviewed stage projection"
    if neutral.get("preparation"):
        return False, "generated source preparation has no catalog equivalence proof"
    try:
        flat_url, _ = canonical_repository_url(flat["repository"])
        neutral_url, _ = canonical_repository_url(neutral["repository"])
    except RepositoryError:
        return False, "catalog repository identity is unsupported"
    if flat_url != neutral_url or flat.get("top_module") != neutral.get("elaboration", {}).get("top"):
        return False, "catalog repository or top differs from Discover selection"
    sources = neutral.get("source_sets", {})
    if (sources.get("files") != files or
            sources.get("source_files", files) != files or
            sources.get("include_dirs", []) != flat.get("include_dirs", []) or
            sources.get("stages")):
        return False, "catalog source or include order differs from Discover selection"
    options = neutral.get("tool_options", {}).get("simulation", {})
    if options.get("defines") or neutral.get("parameters"):
        return False, "Discover selected defines or parameters absent from catalog"
    flags = options.get("flags", {})
    selected_flags = flags.get("verilator", []) if isinstance(flags, dict) else None
    if selected_flags != flat.get("extra_flags", []):
        return False, "catalog frontend flags differ from Discover selection"
    language = flat.get("language_version")
    if language is not None:
        candidate = report.get("successful_candidate")
        argv = candidate.get("compile_command") if isinstance(candidate, dict) else None
        if not isinstance(argv, list) or "--language" not in argv:
            return False, "catalog compile dialect has no matching Discover invocation"
        position = argv.index("--language")
        if position + 1 >= len(argv) or argv[position + 1] != language:
            return False, "catalog compile dialect differs from Discover invocation"
    return True, "catalog compile inputs match the validated Discover selection"


def _same_generated_identity(old_report: Path, new_report: Path, source_root: Path,
                             source_revision: str, config_sha256: str) -> bool:
    """Check source and generated bytes across a same-revision retry."""
    try:
        old = json.loads(old_report.read_text(encoding="utf-8"))
        new = json.loads(new_report.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return False
    if any(not isinstance(value, dict) for value in (old, new)):
        return False
    old_lineage, new_lineage = old.get("generated_lineage"), new.get("generated_lineage")
    if not isinstance(old_lineage, dict) or not isinstance(new_lineage, dict):
        return False
    old_artifact, new_artifact = old.get("canonical_config_artifact"), new.get("canonical_config_artifact")
    old_provenance, new_provenance = old.get("provenance", {}), new.get("provenance", {})
    if (not isinstance(old_artifact, dict) or not isinstance(new_artifact, dict)
            or not isinstance(old_provenance, dict) or not isinstance(new_provenance, dict)):
        return False
    files = old_lineage.get("generated_files")
    if isinstance(files, list):
        for item in files:
            if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                return False
            relative = Path(item["path"])
            if relative.is_absolute() or ".." in relative.parts or not relative.parts:
                return False
            selected = source_root / relative
            if selected.is_symlink() or not selected.is_file():
                return False
            if not selected.resolve(strict=True).is_relative_to(source_root.resolve(strict=True)):
                return False
            if hashlib.sha256(selected.read_bytes()).hexdigest() != item.get("sha256"):
                return False
    return (
        isinstance(files, list) and bool(files)
        and isinstance(old_lineage.get("lineage_id"), str)
        and bool(old_lineage["lineage_id"])
        and all(isinstance(item, dict) and isinstance(item.get("path"), str)
                and isinstance(item.get("sha256"), str) for item in files)
        and old_lineage.get("lineage_id") == new_lineage.get("lineage_id")
        and files == new_lineage.get("generated_files")
        and old.get("source_revision") == new.get("source_revision") == source_revision
        and old.get("repository_url") == new.get("repository_url")
        and old.get("final_status") == new.get("final_status") == "success"
        and old.get("source_dirty") is False and new.get("source_dirty") is False
        and old.get("source_pin_reusable") is True and new.get("source_pin_reusable") is True
        and old_artifact.get("sha256") == new_artifact.get("sha256") == config_sha256
        and old_provenance.get("generator_tool_pins")
            == new_provenance.get("generator_tool_pins")
    )


def _record_wrapper(store: RunStore, run_id: str, result: WrapperHandoff) -> Path | None:
    for step in result.steps:
        store.record_stage(
            run_id, "wrapper_step", step.status,
            Path(step.stdout_path).read_bytes(), Path(step.stderr_path).read_bytes(),
            details={"operation": step.operation, "argv": list(step.argv),
                     "return_code": step.return_code, "record_id": step.record_id},
        )
    retained_candidate = None
    if result.candidate_artifact:
        artifact_id = store.record_artifact(run_id, "wrapper", result.candidate_artifact)
        retained_candidate = store.runs / run_id / "artifacts" / artifact_id / "data"
    retained_helpers = []
    for helper in result.imported_helpers:
        path = Path(helper["artifact"])
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != helper["sha256"]:
            raise ValueError("imported Wrapper helper changed before run retention")
        artifact_id = store.record_artifact(run_id, "wrapper_helper", path)
        retained_helpers.append({"path": helper["path"], "sha256": helper["sha256"],
                                 "artifact_id": artifact_id})
    status = ("passed" if result.status == "qualified" else
              "blocked" if result.status in {"unsupported", "behavior_only"} else "failed")
    store.record_stage(run_id, "wrapper", status,
                       details=result.as_dict() | {"retained_imported_helpers": retained_helpers})
    return retained_candidate


def _case_package_digests(preflight: Any) -> dict[str, str]:
    """Bind each selected case to its input, seed, oracle and requirements."""
    digests: dict[str, str] = {}
    for case in preflight.cases:
        if case.case_id in digests:
            raise ValueError(f"Tests selection repeats case ID: {case.case_id}")
        payload = {
            "family": case.family,
            "case_id": case.case_id,
            "assets": dict(sorted(case.asset_sha256.items())),
            "seed": case.seed,
            "oracle_sha256": case.oracle_sha256,
            "requirements_sha256": case.requirements_sha256,
        }
        digests[case.case_id] = hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        ).encode()).hexdigest()
    return digests


def onboard(
    url: str,
    *,
    state_root: Path,
    repository_root: Path,
    branch: str | None = None,
    source_sha: str | None = None,
    top_module: str | None = None,
    max_candidates: int = 3,
    discover_timeout: int = 900,
    allow_local: bool = False,
    fetcher: Callable[..., RepositoryRevision] = fetch_repository,
    discover_runner: Callable[..., DiscoveryResult] = run_discover,
    revalidation_runner: Callable[..., RevalidationResult] = revalidate_discover,
    wrapper_runner: Callable[..., WrapperHandoff] = run_wrapper_workflow,
    pins: dict[str, str] | None = None,
    catalog_config_path: Path | None = None,
    catalog_config_sha256: str | None = None,
    allow_locked_initial: bool = False,
    submitted_config_path: Path | None = None,
    submitted_config_sha256: str | None = None,
    submitted_input_manifest_path: Path | None = None,
    test_family: str | None = None,
    test_extension: str | None = None,
    test_case_id: str | None = None,
    custom_workload_path: Path | None = None,
    admitted_profile: dict | None = None,
) -> dict[str, Any]:
    """Run the finite URL-only slice and report every unqualified stage.

    A Discover frontend pass does not become Wrapper or RTL evidence. Current
    downstream adapters report source-pinned eligibility and execute selected
    Perf jobs. Tests still require an admitted execution target.
    """
    state = Path(state_root).resolve()
    state.mkdir(parents=True, exist_ok=True)
    if custom_workload_path is not None and any(value is not None for value in (
            test_family, test_extension, test_case_id)):
        raise ValueError("custom workload cannot be combined with Tests inventory filters")
    custom_workload = (snapshot_custom_workload(custom_workload_path, state)
                       if custom_workload_path is not None else None)
    selected_repository, _ = canonical_repository_url(url, allow_local=allow_local)
    if admitted_profile is not None:
        if (submitted_config_path is not None or submitted_input_manifest_path is not None
                or catalog_config_path is not None):
            raise ValueError("admitted profile cannot be combined with submitted inputs")
        if admitted_profile.get("repository") != selected_repository:
            raise ValueError("admitted profile repository differs")
        if branch is not None and branch != admitted_profile.get("branch"):
            raise ValueError("admitted profile branch differs")
        if source_sha is not None and source_sha != admitted_profile.get("source_revision"):
            raise ValueError("admitted profile source revision differs")
        source_sha = admitted_profile["source_revision"]
        if top_module is not None and top_module != admitted_profile.get("top_module"):
            raise ValueError("admitted profile top differs")
    if top_module is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", top_module):
        raise ValueError("requested top module is invalid")
    selected_input = None
    if submitted_input_manifest_path is not None:
        selected_input = verify_input_snapshot(submitted_input_manifest_path)
        if selected_input["repository"] != selected_repository:
            raise ValueError("submitted input snapshot repository differs")
        if selected_input["config"] is not None:
            if (submitted_config_sha256 != selected_input["config"]["sha256"]
                    or Path(submitted_config_path or "") !=
                       Path(submitted_input_manifest_path).parent / "config.json"):
                raise ValueError("submitted config differs from input snapshot")
    if submitted_config_path is not None:
        submitted = Path(submitted_config_path)
        if submitted.is_symlink() or not submitted.is_file():
            raise ValueError("submitted config snapshot is unavailable")
        submitted_config_path = submitted.resolve(strict=True)
        if (submitted_config_sha256 is None or
                hashlib.sha256(submitted_config_path.read_bytes()).hexdigest()
                != submitted_config_sha256):
            raise ValueError("submitted config differs from its input snapshot")
        submitted_core = contract_api().load_core(
            json.loads(submitted_config_path.read_bytes())).raw
        if (canonical_repository_url(submitted_core["repository"],
                                     allow_local=allow_local)[0]
                != selected_repository):
            raise ValueError("submitted config repository differs from selected URL")
        if (top_module is not None and
                submitted_core["elaboration"]["top"] != top_module):
            raise ValueError("submitted config top differs from requested top")
    contracts = infrastructure_contracts()
    selected_pins = dict(pins) if pins is not None else component_pins(repository_root)
    expected_contract_pins = {
        "configuration_contracts_origin": contracts.source_revision,
        "configuration_contracts_manifest": contracts.manifest_sha256,
    }
    if any(selected_pins.get(name, value) != value for name, value in expected_contract_pins.items()):
        raise ValueError("selected configuration contracts differ from Infrastructure")
    selected_pins.update(expected_contract_pins)
    if admitted_profile is not None and admitted_profile.get("component_pins") != selected_pins:
        raise ValueError("admitted profile component pins differ")
    fetch_options = {"branch": branch, "allow_local": allow_local}
    if source_sha is not None:
        fetch_options["selected_sha"] = source_sha
    revision = fetcher(url, state / "repositories", **fetch_options)
    if admitted_profile is not None and revision.branch != admitted_profile.get("branch"):
        raise ValueError("fetched branch differs from admitted profile")
    if (submitted_config_path is not None
            and submitted_core.get("source_revision") not in (None, revision.sha)):
        raise ValueError("submitted config source revision differs from fetched source")
    if catalog_config_path is not None:
        selected_catalog_path = Path(catalog_config_path)
        if selected_catalog_path.is_symlink() or not selected_catalog_path.is_file():
            raise ValueError("catalog config is unavailable or is a symlink")
        catalog_config_path = selected_catalog_path.resolve(strict=True)
        if (catalog_config_sha256 is None
                or hashlib.sha256(catalog_config_path.read_bytes()).hexdigest()
                    != catalog_config_sha256):
            raise ValueError("catalog config differs from selected digest")
        if source_sha is None:
            raise ValueError("catalog intake requires an exact locked source revision")
    registry = CoreRegistry(state / "registry.json")
    with lock_reconciliation(state):
        previous = registry.get(revision.core_key)
        if previous and (previous.get("url") != revision.url
                         or previous.get("branch") != revision.branch):
            raise ValueError("tracked core URL or branch changed")
        if source_sha is not None and (revision.sha != source_sha
                                       or (previous is None and not allow_locked_initial)
                                       or (previous is not None and
                                           source_sha not in previous.get("observed_history", []))):
            raise ValueError("queued source revision is not an observed exact commit")
        if top_module is not None and admitted_profile is None:
            if previous and previous.get("config"):
                prior_config, _, _ = _previous_artifacts(state, previous)
                prior = json.loads(prior_config.read_bytes())
                selected = prior.get("elaboration", {}).get("top")
                if selected != top_module:
                    raise ValueError("requested top differs from the admitted config; use a new config version")
            profile = select_generator_profile(state, revision.url, revision.sha)
            if profile is not None and profile.top_module != top_module:
                raise ValueError("requested top differs from the pinned generator profile")
        if (not previous or revision.sha not in previous.get("observed_history", [])) and (
                source_sha is None or allow_locked_initial):
            registry.upsert_observed(revision)
    assigned_work = os.environ.get("PROCESSORCI_WORK_ROOT")
    if assigned_work:
        work_parent = Path(assigned_work)
        if work_parent.is_symlink() or not work_parent.is_dir():
            raise ValueError("scheduler work root is not a regular directory")
        work_parent = work_parent.resolve(strict=True)
    store = RunStore(state)
    case_summary: dict[str, dict[str, Any]] = {}
    perf_summary: dict[str, dict[str, Any]] = {}
    test_choice = None
    run_id = store.start_run(
        revision.core_key, revision.branch, revision.sha,
        (admitted_profile["config_sha256"] if admitted_profile is not None else
         previous["config"]["digest"] if previous and previous.get("config") else None),
        selected_pins,
        profile_id=admitted_profile["profile_id"] if admitted_profile else None,
    )
    if custom_workload is not None:
        store.record_artifact(run_id, "custom_workload", custom_workload.path)
    if assigned_work:
        work_root = work_parent / run_id
    else:
        work_root = state / "work" / run_id
    assets = revision.assets.as_dict()
    store.record_stage(run_id, "source", "passed" if assets["complete"] else "blocked", details={
        "url": revision.url, "branch": revision.branch, "sha": revision.sha,
        "checkout": str(revision.checkout), "assets": assets,
    })
    if catalog_config_path is not None:
        store.record_artifact(run_id, "catalog_input", catalog_config_path)
        store.record_stage(run_id, "catalog_input", "passed", details={
            "path": str(catalog_config_path), "sha256": catalog_config_sha256,
            "source_revision": revision.sha,
        })
    if submitted_config_path is not None:
        store.record_artifact(run_id, "submitted_config", submitted_config_path)
        store.record_stage(run_id, "submitted_config", "passed", details={
            "sha256": submitted_config_sha256, "source_revision": revision.sha,
            "scope": "schema checked; exact Discover publication still required",
        })
    if selected_input is not None:
        store.record_artifact(run_id, "submitted_inputs", submitted_input_manifest_path)
        if selected_input["wrapper_bundle"]:
            store.record_stage(run_id, "submitted_wrapper", "snapshotted", details={
                "snapshot_id": selected_input["snapshot_id"],
                "files": selected_input["wrapper_bundle"],
                "scope": "candidate import, compile and behavior remain required",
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
        if admitted_profile is not None:
            relative = Path(admitted_profile["config_path"])
            config = state / relative
            if (relative.is_absolute() or ".." in relative.parts or config.is_symlink()
                    or not config.is_file() or not config.resolve(strict=True).is_relative_to(state)
                    or hashlib.sha256(config.read_bytes()).hexdigest()
                       != admitted_profile["config_sha256"]):
                raise ValueError("admitted profile config changed")
            config_sha = admitted_profile["config_sha256"]
            receipt = state / admitted_profile["config_validation_receipt"]
            report = receipt.parent / "discover" / "lint" / "receipt.json"
            if report.is_symlink() or not report.is_file():
                raise ValueError("admitted profile lint evidence is unavailable")
            store.record_artifact(run_id, "discover", config)
            store.record_artifact(run_id, "discover", report)
            store.record_stage(run_id, "discover", "passed", details={
                "validation_level": "admitted_config_receipt",
                "profile_id": admitted_profile["profile_id"],
                "config_sha256": config_sha,
                "source_revision": revision.sha,
            })
            store.record_stage(run_id, "profile", "passed", details={
                "profile_id": admitted_profile["profile_id"],
                "version": admitted_profile["version"],
                "wrapper_candidate_sha256": admitted_profile["wrapper_candidate_sha256"],
            })
            store.bind_config(run_id, config_sha)
            discovery_level = "admitted_config_receipt"
        elif previous and previous.get("config"):
            config, report, config_sha = _previous_artifacts(state, previous)
            if (submitted_config_sha256 is not None
                    and config_sha != submitted_config_sha256):
                reason = "submitted config differs from the admitted version; use a new profile"
                store.record_stage(run_id, "config_alignment", "blocked",
                                   details={"reason": reason})
                _blocked_downstream(store, run_id, reason)
                final = store.finish_run(run_id, "blocked", summary={"reason": reason})
                registry.mark_tested(revision.core_key, revision.sha, qualified=False)
                return final
            if previous.get("observed_commit") == revision.sha and _has_generator(config):
                profile = select_generator_profile(state, revision.url, revision.sha)
                generated = discover_runner(
                    repository_url=revision.url,
                    source_root=revision.checkout,
                    output_root=work_root / "discover",
                    component_root=Path(repository_root) / "components" / "discover",
                    core_name=revision.core_key.replace("/", "_"),
                    max_candidates=max_candidates,
                    timeout_seconds=discover_timeout,
                    extra_python_paths=(contracts.root,),
                    **({"top_module": top_module} if top_module else {}),
                    **({"generator_profile": profile} if profile else {}),
                )
                status = "passed" if generated.status == "validated" else (
                    "blocked" if generated.status in {"blocked", "no_success"} else "failed"
                )
                store.record_stage(
                    run_id, "discover", status,
                    Path(generated.stdout_path).read_bytes(),
                    Path(generated.stderr_path).read_bytes(),
                    details=generated.as_dict() | {"same_revision_republication": True},
                )
                if generated.report_path:
                    store.record_artifact(run_id, "discover", generated.report_path)
                if generated.config_path:
                    store.record_artifact(run_id, "discover", generated.config_path)
                if (generated.status != "validated" or generated.source_revision != revision.sha
                        or generated.config_sha256 != config_sha or not generated.report_path
                        or not generated.report_sha256
                        or not _same_generated_identity(report, Path(generated.report_path),
                                                        revision.checkout, revision.sha, config_sha)):
                    reason = "Discover same-revision generated identity differs or failed"
                    _blocked_downstream(store, run_id, reason)
                    final = store.finish_run(run_id, "blocked", summary={"reason": reason,
                                                    "config_path": str(config)})
                    registry.mark_tested(revision.core_key, revision.sha, qualified=False)
                    return final
                report = _save_artifact(
                    generated.report_path,
                    config.with_name(f"discover-report-retry-{generated.report_sha256}.json"),
                    generated.report_sha256,
                )
                discovery_level = "frontend_republished_same_revision"
            else:
                replay = revalidation_runner(
                    config_path=config, prior_report_path=report,
                    source_root=revision.checkout,
                    output_root=work_root / "discover",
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
                output_root=work_root / "discover",
                component_root=Path(repository_root) / "components" / "discover",
                core_name=revision.core_key.replace("/", "_"),
                max_candidates=max_candidates,
                timeout_seconds=discover_timeout,
                extra_python_paths=(contracts.root,),
                **({"top_module": top_module} if top_module else {}),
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
            if submitted_config_path is not None:
                matches = (hashlib.sha256(submitted_config_path.read_bytes()).hexdigest()
                           == submitted_config_sha256 == discover.config_sha256
                           and Path(discover.config_path).read_bytes()
                           == submitted_config_path.read_bytes())
                reason = ("submitted config exactly matches the fresh Discover publication"
                          if matches else "submitted config differs from fresh Discover publication")
                store.record_stage(run_id, "config_alignment",
                                   "passed" if matches else "blocked",
                                   details={"reason": reason,
                                            "submitted_sha256": submitted_config_sha256,
                                            "discover_sha256": discover.config_sha256})
                if not matches:
                    _blocked_downstream(store, run_id, reason)
                    final = store.finish_run(run_id, "blocked", summary={"reason": reason})
                    registry.mark_tested(revision.core_key, revision.sha, qualified=False)
                    return final
            if catalog_config_path is not None:
                matches, reason = _catalog_source_parity(
                    catalog_config_path, Path(discover.config_path), Path(discover.report_path))
                store.record_stage(run_id, "catalog_alignment",
                                   "passed" if matches else "blocked",
                                   details={"reason": reason,
                                            "catalog_config_sha256": catalog_config_sha256,
                                            "neutral_config_sha256": discover.config_sha256})
                if not matches:
                    _blocked_downstream(store, run_id, reason)
                    final = store.finish_run(run_id, "blocked", summary={"reason": reason})
                    registry.mark_tested(revision.core_key, revision.sha, qualified=False)
                    return final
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
            if selected_input is not None:
                verify_input_snapshot(submitted_input_manifest_path)
            wrapper_result = wrapper_runner(
                config_path=config, source_root=revision.checkout,
                component_root=Path(repository_root) / "components" / "wrapper",
                output_root=work_root / "wrapper",
                frontend=frontend, expected_source_revision=revision.sha,
                expected_config_sha256=config_sha,
                extra_python_paths=(contracts.root,),
                **({"discover_report_path": report} if generated else {}),
                **({"import_bundle_path": state / admitted_profile["wrapper_bundle_path"]}
                   if admitted_profile is not None else
                   {"import_bundle_path": Path(submitted_input_manifest_path).parent / "wrapper"}
                   if selected_input and selected_input["wrapper_bundle"] else {}),
            )
            if (admitted_profile is not None and wrapper_result.status == "qualified"
                    and (wrapper_result.candidate_sha256 !=
                         admitted_profile["wrapper_candidate_sha256"]
                         or wrapper_result.imported_bundle_sha256 !=
                            admitted_profile["wrapper_bundle_sha256"]
                         or wrapper_result.component_revision != selected_pins["wrapper"]
                         or wrapper_result.qualification != "fully_qualified")):
                raise ValueError("admitted Wrapper replay differs from validated candidate")
            retained_candidate = _record_wrapper(store, run_id, wrapper_result)
            if retained_candidate is not None:
                wrapper_result = replace(wrapper_result,
                                         candidate_artifact=str(retained_candidate))
            if wrapper_result.status == "qualified":
                store.record_stage(run_id, "inspector", "deferred", details={
                    "reason": "Inspector is outside the selected integration scope",
                    "component_revision": selected_pins["inspector"],
                })
                isa_profile = select_test_isa_profile(
                    state, revision.url, revision.sha, config_sha, revision.checkout,
                )
                profile_from_host = isa_profile is not None
                if isa_profile is None:
                    isa_profile = select_pico_rv32i_pilot(
                        repository_url=revision.url, source_revision=revision.sha,
                        config_sha256=config_sha, source_root=revision.checkout,
                        handoff=wrapper_result,
                    )
                if isa_profile is not None:
                    profile_catalog = state / "admin" / "test-isa-profiles.json"
                    if profile_from_host:
                        store.record_artifact(run_id, "tests", profile_catalog)
                    store.record_artifact(run_id, "tests", revision.checkout / isa_profile.evidence_path)
                selection = select_tests(
                    component_root=Path(repository_root) / "components" / "tests",
                    march=isa_profile.march if isa_profile else None,
                    march_provenance=isa_profile.provenance if isa_profile else None,
                    march_evidence_sha256=isa_profile.evidence_sha256 if isa_profile else None,
                    expected_component_revision=selected_pins["tests"],
                )
                try:
                    test_choice = (select_custom_workload(selection, custom_workload)
                                   if custom_workload is not None else
                                   filter_test_selection(
                                       selection, family=test_family, extension=test_extension,
                                       case_id=test_case_id))
                except ValueError as exc:
                    if not any(value is not None for value in
                               (test_family, test_extension, test_case_id,
                                custom_workload)):
                        raise
                    reason = f"Tests selection blocked: {exc}"
                    store.record_stage(run_id, "tests_selection", "blocked",
                                       details={"reason": reason})
                    _blocked_downstream(store, run_id, reason, ("tests", "perf"))
                    final = store.finish_run(run_id, "blocked", summary={"reason": reason,
                                                                           "tests_scope": "focused"})
                    registry.mark_tested(revision.core_key, revision.sha, qualified=False)
                    return final
                selection = test_choice.selection
                external_assets = (
                    {selection.published_packages[0].manifest_path: custom_workload.path}
                    if custom_workload is not None else None)
                store.record_stage(run_id, "tests_selection", "passed",
                                   details=test_choice.as_dict())
                controller_root = Path(repository_root) / "components" / "controller"
                communication_root = Path(repository_root) / "components" / "communication"
                direct_case = next((case for case in selection.cases
                                    if revision.url == "https://github.com/spinalhdl/vexriscv.git"
                                    and vex_basic_applicability(
                                        wrapper_profile=wrapper_result.profile,
                                        case_id=case.case_id)), None)
                pico_case = next((case for case in selection.cases
                                  if revision.url == "https://github.com/yosyshq/picorv32.git"
                                  and revision.sha == PICO_CORE_REVISION
                                  and wrapper_result.candidate_sha256 == PICO_WRAPPER_CANDIDATE_SHA256
                                  and isa_profile is not None
                                  and isa_profile.provenance == "source_backed_assumption"
                                  and case.case_id == PICO_TEST_CASE_ID), None)
                serial_selection = (select_serial_profile(
                    repository_url=revision.url, source_revision=revision.sha,
                    handoff=wrapper_result, isa_profile=isa_profile,
                ) if custom_workload is not None else None)
                serial_kind = serial_selection[0] if serial_selection else None
                serial_package_error = None
                if serial_selection is not None:
                    try:
                        package_word_writes(custom_workload.document,
                                            profile=serial_selection[1])
                    except ValueError as exc:
                        serial_package_error = str(exc)
                direct_files = None
                direct_pins = None
                if direct_case is not None:
                    wrapper_root = Path(repository_root) / "components" / "wrapper"
                    core_path = revision.checkout / "VexRiscv.v"
                    endpoint_path = wrapper_root / "internal/vexriscv_wb_word30_endpoint.sv"
                    memory_path = controller_root / "rtl/memory.sv"
                    tests_root = Path(repository_root) / "components" / "tests"
                    harness_root = work_root / "tests" / "vex-basic-harness"
                    materialize_vex_basic_harness(
                        output_root=harness_root, image_sha256=direct_case.memory_sha256,
                    )
                    direct_files = {
                        "core": core_path,
                        "wrapper": Path(wrapper_result.candidate_artifact),
                        "endpoint": endpoint_path,
                        "controller_memory": memory_path,
                        "image": tests_root / direct_case.memory_path,
                        "reference": tests_root / direct_case.reference_path,
                    }
                    direct_pins = {
                        "core": hashlib.sha256(core_path.read_bytes()).hexdigest(),
                        "wrapper": wrapper_result.candidate_sha256,
                        "endpoint": _checked_component_digest(
                            wrapper_root, "internal/vexriscv_wb_word30_endpoint.sv"),
                        "controller_memory": _checked_component_digest(
                            controller_root, "rtl/memory.sv"),
                        "image": direct_case.memory_sha256,
                        "reference": direct_case.reference_sha256,
                    }
                    claims = vex_basic_fact_claims(
                        harness_root=harness_root,
                        core_sha256=direct_pins["core"],
                        controller_memory_sha256=direct_pins["controller_memory"],
                    )
                    target_facts = build_target_fact_receipt(
                        wrapper_handoff=wrapper_result,
                        controller_root=controller_root,
                        communication_root=communication_root,
                        claims=claims,
                        expected_controller_revision=selected_pins["controller"],
                        expected_communication_revision=selected_pins["communication"],
                        source_root=revision.checkout, source_paths=("VexRiscv.v",),
                        **({"discover_report_path": report,
                            "discover_report_sha256": hashlib.sha256(report.read_bytes()).hexdigest()}
                           if admitted_profile is None else {}),
                        evidence_root=harness_root,
                        evidence_paths=("tb.sv", "profile.json"),
                    )
                    store.record_artifact(run_id, "target_facts", harness_root / "tb.sv")
                    store.record_artifact(run_id, "target_facts", harness_root / "profile.json")
                elif pico_case is not None:
                    tests_root = Path(repository_root) / "components" / "tests"
                    harness_root = work_root / "tests" / "pico-basic-harness"
                    materialize_pico_basic_harness(
                        output_root=harness_root, handoff=wrapper_result,
                        case=pico_case, tests_root=tests_root,
                    )
                    core_path = revision.checkout / "picorv32.v"
                    claims = pico_basic_fact_claims(
                        harness_root=harness_root,
                        core_sha256=hashlib.sha256(core_path.read_bytes()).hexdigest(),
                        communication_serial_sha256=_checked_component_digest(
                            communication_root, "core/serial.py"),
                    )
                    target_facts = build_target_fact_receipt(
                        wrapper_handoff=wrapper_result,
                        controller_root=controller_root,
                        communication_root=communication_root,
                        claims=claims,
                        expected_controller_revision=selected_pins["controller"],
                        expected_communication_revision=selected_pins["communication"],
                        source_root=revision.checkout, source_paths=("picorv32.v",),
                        **({"discover_report_path": report,
                            "discover_report_sha256": hashlib.sha256(report.read_bytes()).hexdigest()}
                           if admitted_profile is None else {}),
                        evidence_root=harness_root,
                        evidence_paths=("tb.sv", "processor_ci_defines.vh", "program.hex",
                                        "wrapper.sv", "target_profile.json"),
                    )
                    for name in ("tb.sv", "processor_ci_defines.vh", "program.hex",
                                 "wrapper.sv", "target_profile.json"):
                        store.record_artifact(run_id, "target_facts", harness_root / name)
                elif serial_kind == "pico" and serial_package_error is None:
                    harness_root = work_root / "tests" / "pico-serial-harness"
                    materialize_pico_serial_harness(
                        output_root=harness_root, handoff=wrapper_result,
                        document=custom_workload.document,
                        package_path=custom_workload.path,
                        package_sha256=custom_workload.sha256,
                    )
                    claims = pico_serial_fact_claims(
                        harness_root=harness_root, document=custom_workload.document,
                        communication_serial_sha256=_checked_component_digest(
                            communication_root, "core/serial.py"),
                    )
                    target_facts = build_target_fact_receipt(
                        wrapper_handoff=wrapper_result,
                        controller_root=controller_root,
                        communication_root=communication_root,
                        claims=claims,
                        expected_controller_revision=selected_pins["controller"],
                        expected_communication_revision=selected_pins["communication"],
                        source_root=revision.checkout, source_paths=("picorv32.v",),
                        **({"discover_report_path": report,
                            "discover_report_sha256": hashlib.sha256(report.read_bytes()).hexdigest()}
                           if admitted_profile is None else {}),
                        evidence_root=harness_root,
                        evidence_paths=("tb.sv", "processor_ci_defines.vh",
                                        "wrapper.sv", "package.json",
                                        "target_profile.json"),
                    )
                    for name in ("tb.sv", "processor_ci_defines.vh", "wrapper.sv",
                                 "package.json", "target_profile.json"):
                        store.record_artifact(run_id, "target_facts", harness_root / name)
                elif serial_kind == "vex" and serial_package_error is None:
                    wrapper_root = Path(repository_root) / "components" / "wrapper"
                    endpoint_path = wrapper_root / "internal/vexriscv_wb_word30_endpoint.sv"
                    _checked_component_digest(
                        wrapper_root, "internal/vexriscv_wb_word30_endpoint.sv")
                    harness_root = work_root / "tests" / "vex-serial-harness"
                    materialize_vex_serial_harness(
                        output_root=harness_root, handoff=wrapper_result,
                        document=custom_workload.document,
                        package_path=custom_workload.path,
                        package_sha256=custom_workload.sha256,
                        endpoint_path=endpoint_path,
                    )
                    claims = vex_serial_fact_claims(
                        harness_root=harness_root, document=custom_workload.document,
                        communication_serial_sha256=_checked_component_digest(
                            communication_root, "core/serial.py"),
                    )
                    target_facts = build_target_fact_receipt(
                        wrapper_handoff=wrapper_result,
                        controller_root=controller_root,
                        communication_root=communication_root,
                        claims=claims,
                        expected_controller_revision=selected_pins["controller"],
                        expected_communication_revision=selected_pins["communication"],
                        source_root=revision.checkout, source_paths=("VexRiscv.v",),
                        **({"discover_report_path": report,
                            "discover_report_sha256": hashlib.sha256(report.read_bytes()).hexdigest()}
                           if admitted_profile is None else {}),
                        evidence_root=harness_root,
                        evidence_paths=("tb.sv", "processor_ci_defines.vh", "wrapper.sv",
                                        "endpoint.sv", "package.json", "target_profile.json"),
                    )
                    for name in ("tb.sv", "processor_ci_defines.vh", "wrapper.sv",
                                 "endpoint.sv", "package.json", "target_profile.json"):
                        store.record_artifact(run_id, "target_facts", harness_root / name)
                else:
                    target_facts = build_target_fact_receipt(
                        wrapper_handoff=wrapper_result,
                        controller_root=controller_root,
                        communication_root=communication_root,
                        expected_controller_revision=selected_pins["controller"],
                        expected_communication_revision=selected_pins["communication"],
                    )
                store.record_stage(
                    run_id, "target_facts",
                    "passed" if target_facts.status == "ready" else "blocked",
                    details=target_facts.as_dict(),
                )
                if target_facts.status == "ready":
                    store.bind_target(run_id, target_facts.identity_digest)
                preflight = preflight_tests(
                    selection=selection,
                    component_root=Path(repository_root) / "components" / "tests",
                    target_facts=target_facts,
                    external_assets=external_assets,
                )
                store.bind_packages(run_id, _case_package_digests(preflight))
                selected_assets = work_root / "tests" / "selected-assets.tar"
                selected_assets_sha256 = archive_selected_assets(
                    preflight=preflight,
                    component_root=Path(repository_root) / "components" / "tests",
                    output_path=selected_assets,
                    external_assets=external_assets,
                )
                selected_assets_id = store.record_artifact(run_id, "tests", selected_assets)
                case_outcomes = []
                for selected_case in preflight.cases:
                    outcome = selected_case.as_dict()
                    case_root = None
                    if selected_case.status == "runnable":
                        if (direct_case is not None
                                and selected_case.case_id == direct_case.case_id
                                and direct_files is not None and direct_pins is not None):
                            case_root = work_root / "tests" / "vex-basic-run"
                            try:
                                executed = probe_vex_basic_target(
                                    files=direct_files, pins=direct_pins,
                                    wrapper_profile=wrapper_result.profile,
                                    case_id=selected_case.case_id,
                                    output_root=case_root,
                                )
                                outcome["status"] = ("passed" if executed["status"] == "passed"
                                                     else "failed")
                                outcome["execution"] = executed
                                for name in ("report.json", "tb.sv", "program.hex",
                                             "reference.hex", "compile.stdout.log",
                                             "compile.stderr.log", "run.stdout.log",
                                             "run.stderr.log"):
                                    path = case_root / name
                                    if path.is_file():
                                        store.record_artifact(run_id, "tests_case", path)
                            except ValueError as exc:
                                outcome["status"] = "blocked"
                                outcome["reasons"] = [f"target:{exc}"]
                        elif pico_case is not None and selected_case.case_id == pico_case.case_id:
                            case_root = work_root / "tests" / "pico-basic-run"
                            try:
                                executed = run_pico_controller_basic(
                                    handoff=wrapper_result, case=pico_case,
                                    source_root=revision.checkout,
                                    controller_root=controller_root,
                                    communication_root=communication_root,
                                    tests_root=Path(repository_root) / "components" / "tests",
                                    output_root=case_root,
                                )
                                outcome["status"] = executed.status
                                outcome["execution"] = executed.as_dict()
                                (case_root / "result.json").write_text(
                                    json.dumps(executed.as_dict(), indent=2, sort_keys=True) + "\n")
                                for name in ("result.json", "tb.sv", "program.hex",
                                             "processor_ci_defines.vh", "wrapper.sv",
                                             "target_profile.json", "compile.stdout.log",
                                             "compile.stderr.log", "compile.time",
                                             "run.stdout.log", "run.stderr.log", "run.time"):
                                    path = case_root / name
                                    if path.is_file():
                                        store.record_artifact(run_id, "tests_case", path)
                            except ValueError as exc:
                                outcome["status"] = "blocked"
                                outcome["reasons"] = [f"target:{exc}"]
                        elif (custom_workload is not None
                              and selected_case.case_id == custom_workload.case_id
                              and serial_kind in {"pico", "vex"}):
                            case_root = work_root / "tests" / f"{serial_kind}-serial-run"
                            try:
                                parameters = {
                                    "handoff": wrapper_result,
                                    "document": custom_workload.document,
                                    "package_path": custom_workload.path,
                                    "package_sha256": custom_workload.sha256,
                                    "source_root": revision.checkout,
                                    "controller_root": controller_root,
                                    "communication_root": communication_root,
                                    "output_root": case_root,
                                }
                                if serial_kind == "vex":
                                    parameters["endpoint_path"] = (
                                        Path(repository_root) / "components" / "wrapper"
                                        / "internal/vexriscv_wb_word30_endpoint.sv")
                                    executed = run_vex_serial_workload(**parameters)
                                else:
                                    executed = run_pico_serial_workload(**parameters)
                                outcome["status"] = executed["status"]
                                outcome["execution"] = executed
                                (case_root / "result.json").write_text(
                                    json.dumps(executed, indent=2, sort_keys=True) + "\n")
                                for name in ("result.json", "tb.sv", "package.json",
                                             "processor_ci_defines.vh", "wrapper.sv",
                                             "target_profile.json",
                                             "compile.stdout.log", "compile.stderr.log",
                                             "run.stdout.log", "run.stderr.log"):
                                    path = case_root / name
                                    if path.is_file():
                                        store.record_artifact(run_id, "tests_case", path)
                            except ValueError as exc:
                                outcome["status"] = "blocked"
                                outcome["reasons"] = [f"target:{exc}"]
                        else:
                            outcome["status"] = "blocked"
                            outcome["reasons"] = ["target:no_selected_executor"]
                    if (outcome["status"] == "blocked" and custom_workload is not None
                            and serial_package_error is not None
                            and selected_case.case_id == custom_workload.case_id):
                        outcome["reasons"] = [f"target:{serial_package_error}",
                                              *outcome["reasons"]]
                    if outcome["status"] == "blocked" and outcome["reasons"]:
                        outcome["first_diagnostic"] = outcome["reasons"][0]
                    elif outcome["status"] == "failed":
                        diagnostic = None
                        if case_root is not None:
                            for name in ("compile.stderr.log", "run.stderr.log",
                                         "run.stdout.log", "compile.stdout.log"):
                                path = case_root / name
                                if not path.is_file():
                                    continue
                                diagnostic = next((line[:1024] for line in
                                                   path.read_text(errors="replace").splitlines()
                                                   if re.search(r"error|fatal|fail|timeout", line,
                                                                re.IGNORECASE)), None)
                                if diagnostic is not None:
                                    break
                        outcome["first_diagnostic"] = diagnostic or "RTL target failed; see retained logs"
                    if "execution" in outcome and case_root is not None:
                        store.record_stage(
                            run_id, "tests_case", outcome["status"],
                            (case_root / "run.stdout.log").read_bytes()
                            if (case_root / "run.stdout.log").is_file() else b"",
                            (case_root / "run.stderr.log").read_bytes()
                            if (case_root / "run.stderr.log").is_file() else b"",
                            details=outcome,
                        )
                    case_outcomes.append(outcome)
                case_summary = {
                    row["case_id"]: {
                        "status": row["status"],
                        "family": row["family"],
                        "reasons": row.get("reasons", []),
                        "first_diagnostic": row.get("first_diagnostic"),
                    }
                    for row in case_outcomes
                }
                case_statuses = [item["status"] for item in case_outcomes]
                tests_status = ("failed" if "failed" in case_statuses else
                                "passed" if case_statuses and all(
                                    status == "passed" for status in case_statuses) else
                                "partial" if "passed" in case_statuses else "blocked")
                store.record_stage(run_id, "tests", tests_status, details=
                                   selection.as_dict() | {
                                       "isa_profile": isa_profile.as_dict() if isa_profile else None,
                                       "target_facts_sha256": target_facts.digest,
                                       "target_identity_sha256": target_facts.identity_digest,
                                       "selected_assets_sha256": selected_assets_sha256,
                                       "selected_assets_artifact_id": selected_assets_id,
                                       "preflight": preflight.as_dict(),
                                       "case_outcomes": case_outcomes,
                                   })
                stage_config = publish_perf_stage_config(
                    state, revision.core_key, config, config_sha, revision.sha,
                )
                store.record_artifact(run_id, "perf", stage_config.path)
                host_targets = discover_host_perf_targets(
                    state_root=state, run_id=run_id, core_key=revision.core_key,
                    config_path=config, stage_config_path=stage_config.path,
                    source_root=revision.checkout, discover_report_path=report,
                    perf_root=Path(repository_root) / "components" / "perf",
                    repository_url=revision.url, source_revision=revision.sha,
                    config_sha256=config_sha, perf_revision=selected_pins["perf"],
                )
                manual_targets = select_perf_targets(state, revision.core_key)
                targets = (*host_targets.selected.targets, *manual_targets.targets)
                identities = [(item.stage, item.target_id) for item in targets]
                if len(identities) != len(set(identities)):
                    raise ValueError("Perf host and manual target selections overlap")
                store.record_artifact(run_id, "perf", host_targets.selected.catalog_path)
                if manual_targets.catalog_path:
                    store.record_artifact(run_id, "perf", manual_targets.catalog_path)
                perf_rows = []
                for target in targets:
                    perf = inspect_perf_readiness(
                        config_path=config,
                        source_root=revision.checkout,
                        component_root=Path(repository_root) / "components" / "perf",
                        expected_config_sha256=config_sha,
                        expected_source_revision=revision.sha,
                        expected_component_revision=selected_pins["perf"],
                        expected_repository_url=revision.url,
                        selection_path=target.selection_path,
                        stage_config_path=stage_config.path,
                        output_root=(work_root / "perf" /
                                     f"{target.stage}-{target.target_id}"),
                        extra_python_paths=(contracts.root,),
                    )
                    if perf.stage not in (None, target.stage) or perf.target_id not in (
                            None, target.target_id):
                        raise ValueError("Perf plan identity differs from selected target")
                    plan_row = perf.as_dict() | {"stage": target.stage,
                                                  "target_id": target.target_id}
                    store.record_stage(run_id, f"perf_{target.stage}_plan", perf.status,
                                       Path(perf.stdout_path).read_bytes() if perf.stdout_path else b"",
                                       Path(perf.stderr_path).read_bytes() if perf.stderr_path else b"",
                                       details=plan_row)
                    store.record_artifact(run_id, "perf", target.selection_path)
                    if perf.plan_path:
                        store.record_artifact(run_id, "perf", perf.plan_path)
                    row = plan_row
                    if perf.status == "planned":
                        selected_catalog = json.loads(target.selection_path.read_text(encoding="utf-8"))
                        execution = execute_perf_job(
                            planned=perf,
                            component_root=Path(repository_root) / "components" / "perf",
                            catalog_path=Path(selected_catalog["catalog_path"]),
                            output_root=(work_root / "perf" /
                                         f"{target.stage}-{target.target_id}-execution"),
                            extra_python_paths=(contracts.root,),
                        )
                        if (execution.stage != target.stage
                                or execution.target_id != target.target_id):
                            raise ValueError("Perf execution identity differs from selected target")
                        row["status"] = execution.status
                        row["reason"] = execution.reason
                        row["execution"] = execution.as_dict()
                        store.record_stage(
                            run_id, f"perf_{target.stage}", execution.status,
                            Path(execution.stdout_path).read_bytes() if execution.stdout_path else b"",
                            Path(execution.stderr_path).read_bytes() if execution.stderr_path else b"",
                            details=row,
                        )
                        for evidence in (execution.native_receipt_path, execution.result_path):
                            if evidence:
                                store.record_artifact(run_id, "perf", evidence)
                        for path, _ in execution.artifacts:
                            if Path(path).stat().st_size <= 64 * 1024 * 1024:
                                store.record_artifact(run_id, "perf", path)
                    else:
                        store.record_stage(run_id, f"perf_{target.stage}", "blocked", details=row)
                    perf_rows.append(row)
                perf_summary = {
                    f"{row['stage']}:{row['target_id']}": {
                        "status": row["status"], "reason": row.get("reason"),
                        **({"measurement": row["execution"]["measurement"]}
                           if row.get("execution", {}).get("measurement") is not None else {}),
                    }
                    for row in perf_rows
                }
                missing_stages = tuple(stage for stage in REQUIRED_STAGES
                                       if not any(row["stage"] == stage for row in perf_rows))
                for stage in missing_stages:
                    store.record_stage(run_id, f"perf_{stage}", "blocked", details={
                        "reason": f"no reviewed {stage} target is available for this core",
                        "component_revision": selected_pins["perf"],
                        "derived_config_sha256": stage_config.sha256,
                    })
                required_rows = [row for row in perf_rows if row["stage"] in REQUIRED_STAGES]
                statuses = [row.get("execution", {}).get("status", "blocked")
                            for row in required_rows]
                perf_status = ("failed" if any(value == "failed" for value in statuses) else
                               "blocked" if missing_stages or any(value in {
                                   "blocked", "unsupported", "running"} for value in statuses) else
                               "passed" if statuses and all(value == "measured" for value in statuses) else
                               "partial")
                store.record_stage(run_id, "perf", perf_status, details={
                    "reason": "automatic host target results",
                    "target_inventory_sha256": host_targets.selected.catalog_sha256,
                    "manual_inventory_sha256": manual_targets.catalog_sha256,
                    "unavailable_host_targets": list(host_targets.unavailable),
                    "targets": perf_rows, "missing_stages": list(missing_stages),
                })
                reason = (f"Tests: {tests_status}, "
                          f"{case_statuses.count('passed')} passed, "
                          f"{case_statuses.count('blocked')} blocked, "
                          f"{case_statuses.count('failed')} failed; Perf: "
                          f"{len(perf_rows)} selected targets, "
                          f"status {perf_status}, "
                          f"missing {', '.join(missing_stages) or 'no required stage'}")
                terminal = ("failed" if perf_status == "failed" or tests_status == "failed"
                            else "passed" if perf_status == tests_status == "passed"
                            else "blocked")
            else:
                reason = f"Wrapper {wrapper_result.status}: {wrapper_result.reason}"
                terminal = "failed" if wrapper_result.status == "failed" else "blocked"
                _blocked_downstream(store, run_id, reason, ("inspector", "tests", "perf"))
        if frontend is None:
            _blocked_downstream(store, run_id, reason, ("inspector", "tests", "perf"))
        final = store.finish_run(run_id, terminal, summary={
            "reason": reason, "config_path": str(config), "discover_report_path": str(report),
            "discover_validation_level": discovery_level,
            "profile_id": admitted_profile["profile_id"] if admitted_profile else None,
            "wrapper_qualification": wrapper_result.qualification if wrapper_result else "none",
            "tests_scope": test_choice.scope if test_choice else None,
            "tests_selection_digest": test_choice.digest if test_choice else None,
            "cases": case_summary, "perf_targets": perf_summary,
        })
        registry.mark_tested(revision.core_key, revision.sha,
                             qualified=terminal == "passed")
        return final
    except Exception as exc:
        store.record_stage(run_id, "orchestration", "crashed", stderr=str(exc),
                           details={"error_type": type(exc).__name__})
        final = store.finish_run(run_id, "crashed", summary={
            "reason": str(exc), "cases": case_summary, "perf_targets": perf_summary,
        })
        registry.mark_tested(revision.core_key, revision.sha, qualified=False)
        return final
    finally:
        if not assigned_work:
            shutil.rmtree(work_root, ignore_errors=True)
