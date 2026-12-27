"""URL-only ProcessorCI intake CLI."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from processorci.coordination import CoordinationService
from processorci.catalog import Catalog, DEFAULT_CATALOG
from processorci.catalog_runs import (build_catalog_plan, execute_catalog_entry,
                                      summarize_catalog_sweep)
from processorci.config_validation import (validate_config_workflow,
                                           validate_wrapper_workflow)
from processorci.input_intake import prepare_inputs
from processorci.profile_admission import admit_profile, load_admitted_profile
from processorci.profile_runs import (build_profile_plan, select_profiles,
                                      summarize_profile_sweep)
from processorci.target_proposals import TargetProposals
from processorci.registry import CoreRegistry
from processorci.queued_workflow import (recover_interrupted_queue,
                                         run_queued_item, verify_queued_item)
from processorci.reconcile import (read_queue, reconcile_all_tracked,
                                   reconcile_tracked_core, retry_queued_item)
from processorci.repository import RepositoryError
from processorci.results import RunStore
from processorci.scheduler import Plan, run_plan
from processorci.scheduler.storage import file_lock
from processorci.scheduler.storage import atomic_json, read_json
from processorci.sweep import build_queued_plan
from processorci.workflow import component_pins, onboard


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def _processorci_revision() -> str:
    root = Path(__file__).resolve().parents[1]
    run = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                         capture_output=True, text=True, check=True)
    revision = run.stdout.strip()
    expected = os.environ.get("PROCESSORCI_PLAN_REVISION")
    if expected is not None and expected != revision:
        raise ValueError("ProcessorCI source revision differs from immutable job plan")
    changed = subprocess.run(["git", "-C", str(root), "diff", "--quiet", "HEAD", "--",
                              "processorci"], check=False)
    if changed.returncode:
        raise ValueError("ProcessorCI source has uncommitted changes")
    return revision


def _execute_profile(state: Path, core_key: str, profile_id: str, *,
                     family: str | None = None, extension: str | None = None,
                     case_id: str | None = None,
                     workload_package: Path | None = None) -> dict:
    root = Path(__file__).resolve().parents[1]
    entry = CoreRegistry(state / "registry.json").get(core_key)
    if entry is None:
        raise ValueError("core is not tracked")
    pins = component_pins(root)
    profile = load_admitted_profile(
        core_key=core_key, profile_id=profile_id,
        state_root=state, repository_root=root, pins=pins)
    return onboard(
        entry["url"], state_root=state, repository_root=root,
        branch=entry["branch"], source_sha=profile["source_revision"],
        allow_locked_initial=True, pins=pins, admitted_profile=profile,
        test_family=family, test_extension=extension, test_case_id=case_id,
        custom_workload_path=workload_package)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="processorci")
    result.add_argument("--state-root", type=Path, default=Path(".processorci-state"))
    commands = result.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="track and begin a run from one GitHub repository URL")
    add.add_argument("url", help="HTTPS GitHub repository root URL")
    add.add_argument("--branch", help="tracked branch; remote default when omitted")
    add.add_argument("--top", "--top-module", dest="top_module",
                     help="request a specific processor top; otherwise use Discover's selection")
    add.add_argument("--max-candidates", type=_positive, default=3)
    add.add_argument("--discover-timeout", type=_positive, default=900)
    add.add_argument("--config", type=Path,
                     help="neutral config; proceed only if fresh Discover publishes exact bytes")
    add.add_argument("--wrapper-bundle", type=Path,
                     help="HDL wrapper bundle, including helper sources, to import and qualify")
    add.add_argument("--source-revision",
                     help="exact source commit for a supplied config or wrapper bundle")
    add.add_argument("--family", choices=("directed_basic", "directed_advanced",
                                           "act4", "riscv_dv"))
    add.add_argument("--extension", help="select cases for one extension of the admitted ISA")
    add.add_argument("--case-id", help="select one exact committed Tests case")
    add.add_argument("--workload-package", type=Path,
                     help="run one complete user sparse-package manifest")
    validate_inputs = commands.add_parser(
        "validate-inputs", help="snapshot and structurally check a supplied config or wrapper bundle")
    validate_inputs.add_argument("url", help="HTTPS GitHub repository root URL")
    validate_inputs.add_argument("--config", type=Path)
    validate_inputs.add_argument("--wrapper-bundle", type=Path)
    validate_inputs.add_argument("--source-revision")
    validate_inputs.add_argument("--top", dest="top_module")
    validate_config = commands.add_parser(
        "validate-config", help="check and lint a supplied neutral config")
    validate_config.add_argument("url", nargs="?",
                                 help="GitHub URL; defaults to the config's repository")
    validate_config.add_argument("--config", type=Path, required=True)
    validate_config.add_argument("--source-revision")
    validate_config.add_argument("--branch")
    validate_config.add_argument("--top", dest="top_module")
    validate_wrapper = commands.add_parser(
        "validate-wrapper", help="qualify a supplied Wrapper against a passed config receipt")
    validate_wrapper.add_argument("--config-validation", type=Path, required=True,
                                  help="receipt.json from validate-config")
    validate_wrapper.add_argument("--wrapper-bundle", type=Path, required=True)
    admit = commands.add_parser(
        "admit-profile", help="admit passing config and Wrapper receipts as one versioned core profile")
    admit.add_argument("--wrapper-validation", type=Path, required=True,
                       help="receipt.json from validate-wrapper")
    profiles = commands.add_parser("profiles", help="list admitted versions for one core")
    profiles.add_argument("core_key")
    run_profile = commands.add_parser("run-profile", help="run one exact admitted core profile")
    run_profile.add_argument("core_key")
    run_profile.add_argument("profile_id")
    run_profile.add_argument("--family", choices=("directed_basic", "directed_advanced",
                                                  "act4", "riscv_dv"))
    run_profile.add_argument("--extension")
    run_profile.add_argument("--case-id")
    run_profile.add_argument("--workload-package", type=Path)
    run_core = commands.add_parser("run", help="rerun one tracked core and selected profile")
    run_core.add_argument("core_key")
    choice = run_core.add_mutually_exclusive_group()
    choice.add_argument("--profile-id", help="exact admitted profile ID")
    choice.add_argument("--legacy", action="store_true",
                        help="use the legacy single-config selection")
    run_core.add_argument("--source-revision",
                          help="observed exact revision for a legacy run")
    run_core.add_argument("--family", choices=("directed_basic", "directed_advanced",
                                             "act4", "riscv_dv"))
    run_core.add_argument("--extension")
    run_core.add_argument("--case-id")
    run_core.add_argument("--workload-package", type=Path)
    profile_execute = commands.add_parser("profile-execute", help=argparse.SUPPRESS)
    profile_execute.add_argument("core_key")
    profile_execute.add_argument("profile_id")
    profile_run = commands.add_parser(
        "profile-run", help="plan or run admitted profile versions serially or in parallel")
    profile_selection = profile_run.add_mutually_exclusive_group(required=True)
    profile_selection.add_argument("--core", help="run every admitted version of one core")
    profile_selection.add_argument("--all", action="store_true",
                                   help="run every admitted profile")
    profile_selection.add_argument("--plan-id", help="run a saved exact profile plan")
    profile_run.add_argument("--plan", action="store_true")
    profile_run.add_argument("--mode", choices=("serial", "parallel"), default="parallel")
    profile_run.add_argument("--max-jobs", type=_positive, default=2)
    profile_run.add_argument("--memory-budget-gib", type=_positive, default=48)
    profile_run.add_argument("--scratch-budget-gib", type=_positive, default=24)
    profile_status = commands.add_parser("profile-status", help="read one admitted profile batch")
    profile_status.add_argument("batch_id")
    configs = commands.add_parser("configs", help="inspect exact versioned configuration names")
    config_commands = configs.add_subparsers(dest="config_command", required=True)
    config_list = config_commands.add_parser("list", help="list catalog configurations")
    config_list.add_argument("--catalog", default=DEFAULT_CATALOG)
    config_list.add_argument("--core", help="canonical repository URL or core key")
    config_show = config_commands.add_parser("show", help="show one CATALOG:KEY config")
    config_show.add_argument("ref")
    catalog_run = commands.add_parser(
        "catalog-run", aliases=["run-configs"],
        help="plan or run named catalog intake jobs with bounded parallel execution")
    selected = catalog_run.add_mutually_exclusive_group(required=True)
    selected.add_argument("--config-ref", help="exact CATALOG:KEY selection")
    selected.add_argument("--config", help="exact key in --catalog")
    selected.add_argument("--core", help="canonical repository URL or core key")
    selected.add_argument("--all", action="store_true", help="all keys in --catalog")
    selected.add_argument("--plan-id", help="run a previously saved immutable catalog plan")
    catalog_run.add_argument("--catalog", default=DEFAULT_CATALOG)
    catalog_run.add_argument("--all-profiles", action="store_true")
    catalog_run.add_argument("--plan", action="store_true", help="show the immutable job plan")
    catalog_run.add_argument("--mode", choices=("serial", "parallel"), default="parallel")
    catalog_run.add_argument("--max-jobs", type=_positive, default=2)
    catalog_run.add_argument("--memory-budget-gib", type=_positive, default=48)
    catalog_run.add_argument("--scratch-budget-gib", type=_positive, default=24)
    catalog_status = commands.add_parser("catalog-status", help="read one catalog batch summary")
    catalog_status.add_argument("batch_id", help="saved plan ID or completed sweep ID")
    catalog_execute = commands.add_parser("catalog-execute", help=argparse.SUPPRESS)
    catalog_execute.add_argument("ref")
    catalog_execute.add_argument("--config-sha256", required=True)
    catalog_execute.add_argument("--source-revision", required=True)
    status = commands.add_parser("status", help="read a saved run receipt")
    status.add_argument("run_id")
    compare = commands.add_parser("compare", help="compare two retained run receipts")
    compare.add_argument("old_run_id")
    compare.add_argument("new_run_id")
    inspect_core = commands.add_parser("inspect-core", help="read one tracked core's saved workflow")
    inspect_core.add_argument("core_key")
    inspect_run = commands.add_parser("inspect-run", help="read one bounded run summary")
    inspect_run.add_argument("run_id")
    inspect_plan = commands.add_parser("inspect-plan", help="read one immutable job plan")
    inspect_plan.add_argument("plan_id")
    unresolved = commands.add_parser("unresolved", help="group a run's unresolved requirements")
    unresolved.add_argument("run_id")
    work_view = commands.add_parser("plan-work", help="page the complete saved Tests selection")
    work_view.add_argument("run_id")
    work_view.add_argument("--offset", type=int, default=0)
    work_view.add_argument("--limit", type=int, default=128)
    evidence = commands.add_parser("evidence", help="read one stage's bounded evidence")
    evidence.add_argument("run_id")
    evidence.add_argument("attempt_id")
    specialist = commands.add_parser("specialist-context", help="read a pinned specialist MCP handoff")
    specialist.add_argument("run_id")
    specialist.add_argument("provider", choices=("discover", "wrapper", "perf"))
    specialist.add_argument("--target-id")
    open_specialist = commands.add_parser("open-specialist", help="open a private specialist MCP session")
    open_specialist.add_argument("run_id")
    open_specialist.add_argument("provider", choices=("discover", "wrapper", "perf"))
    open_specialist.add_argument("--target-id")
    attach = commands.add_parser("attach-specialist", help="attach a specialist's saved result")
    attach.add_argument("session_id")
    attach.add_argument("result_id")
    replay_attachment = commands.add_parser(
        "attach-perf-replay", help="attach one reviewed disposable Perf ASIC replay")
    replay_attachment.add_argument("session_id")
    replay_attachment.add_argument("original_job_id")
    replay_attachment.add_argument("candidate_job_id")
    replay_attachment.add_argument("--candidate-catalog", required=True)
    replay_disposition = commands.add_parser(
        "perf-replay-disposition", help="read the selected Perf replay boundary")
    replay_disposition.add_argument("session_id")
    replay_disposition.add_argument("original_job_id")
    attached = commands.add_parser("specialist-attachment", help="read a saved specialist attachment")
    attached.add_argument("session_id")
    attached.add_argument("attachment_id")
    propose = commands.add_parser("propose-target", help="stage one bounded target profile claim")
    propose.add_argument("run_id")
    propose.add_argument("--profile", required=True)
    propose.add_argument("--case-id", required=True)
    propose.add_argument("--fact-name", required=True)
    propose.add_argument("--fact-json", required=True)
    propose.add_argument("--reason", required=True)
    propose.add_argument("--attempt-number", type=int, default=1)
    validate = commands.add_parser("validate-target", help="run one private pinned target probe")
    validate.add_argument("proposal_id")
    candidate = commands.add_parser("target-candidate", help="read a target proposal result")
    candidate.add_argument("proposal_id")
    commands.add_parser("cores", help="show the moving core registry")
    reconcile = commands.add_parser("reconcile", help="queue every new commit on tracked branches")
    reconcile.add_argument("core_key", nargs="?", help="one tracked core; omit for scheduled scan")
    reconcile.add_argument("--push", action="store_true", help="scan after a push notification")
    commands.add_parser("queue", help="show the durable moving-core queue")
    commands.add_parser("plan-queue", help="show the immutable queued-core dependency plan")
    commands.add_parser("recover-queue", help="retain orphan attempts and requeue them")
    run_queue = commands.add_parser("run-queue", help="execute queued cores with resource limits")
    run_queue.add_argument("--mode", choices=("serial", "parallel"), default="parallel")
    run_queue.add_argument("--max-jobs", type=_positive, default=2)
    run_queue.add_argument("--memory-budget-gib", type=_positive, default=24)
    run_queue.add_argument("--scratch-budget-gib", type=_positive, default=12)
    run_queued = commands.add_parser("run-queued", help="run one queued exact core revision")
    run_queued.add_argument("item_id")
    execute_queued = commands.add_parser(
        "execute-queued", help="execute a queued revision for the dependency scheduler")
    execute_queued.add_argument("item_id")
    verify_queued = commands.add_parser(
        "verify-queued", help="verify a terminal queued run against its retained receipt")
    verify_queued.add_argument("item_id")
    retry = commands.add_parser("retry-queued", help="requeue a terminal nonpass")
    retry.add_argument("item_id")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    state = args.state_root.resolve()
    try:
        if args.command == "add":
            if args.source_revision and args.config is None and args.wrapper_bundle is None:
                raise ValueError("--source-revision requires a supplied config or wrapper bundle")
            selected_input = (prepare_inputs(
                url=args.url, state_root=state, config_path=args.config,
                wrapper_bundle=args.wrapper_bundle,
                source_revision=args.source_revision,
                top_module=args.top_module)
                if args.config is not None or args.wrapper_bundle is not None else None)
            receipt = onboard(
                args.url,
                state_root=state,
                repository_root=Path(__file__).resolve().parents[1],
                branch=args.branch,
                source_sha=args.source_revision,
                allow_locked_initial=bool(args.source_revision),
                top_module=args.top_module,
                max_candidates=args.max_candidates,
                discover_timeout=args.discover_timeout,
                test_family=args.family, test_extension=args.extension,
                test_case_id=args.case_id,
                custom_workload_path=args.workload_package,
                **({"submitted_config_path": Path(selected_input["config_path"]),
                    "submitted_config_sha256": selected_input["config_sha256"]}
                   if selected_input and selected_input["config_path"] else {}),
                **({"submitted_input_manifest_path": Path(selected_input["manifest_path"])}
                   if selected_input else {}),
            )
            output = receipt
            code = 0 if receipt["status"] == "passed" else 2
        elif args.command == "validate-inputs":
            output = prepare_inputs(
                url=args.url, state_root=state, config_path=args.config,
                wrapper_bundle=args.wrapper_bundle,
                source_revision=args.source_revision, top_module=args.top_module)
            code = 0
        elif args.command == "validate-config":
            output = validate_config_workflow(
                url=args.url, config_path=args.config, state_root=state,
                repository_root=Path(__file__).resolve().parents[1],
                source_revision=args.source_revision, top_module=args.top_module,
                branch=args.branch)
            code = 0 if output["status"] == "passed" else 2
        elif args.command == "validate-wrapper":
            output = validate_wrapper_workflow(
                config_validation_receipt=args.config_validation,
                wrapper_bundle=args.wrapper_bundle, state_root=state,
                repository_root=Path(__file__).resolve().parents[1])
            code = 0 if output["status"] == "passed" else 2
        elif args.command == "admit-profile":
            output = admit_profile(
                wrapper_validation_receipt=args.wrapper_validation,
                state_root=state, repository_root=Path(__file__).resolve().parents[1])
            code = 0
        elif args.command == "profiles":
            entry = CoreRegistry(state / "registry.json").get(args.core_key)
            if entry is None:
                raise ValueError("core is not tracked")
            output = {"status": "selected", "core_key": args.core_key,
                      "profiles": sorted(entry.get("profiles", {}).values(),
                                         key=lambda row: row["version"])}
            code = 0
        elif args.command == "run-profile":
            output = _execute_profile(
                state, args.core_key, args.profile_id,
                family=args.family, extension=args.extension, case_id=args.case_id,
                workload_package=args.workload_package)
            code = 0 if output["status"] == "passed" else 2
        elif args.command == "run":
            root = Path(__file__).resolve().parents[1]
            entry = CoreRegistry(state / "registry.json").get(args.core_key)
            if entry is None:
                raise ValueError("core is not tracked")
            profiles = entry.get("profiles", {})
            if args.profile_id is not None or (not args.legacy and len(profiles) == 1
                                               and entry.get("config") is None):
                profile_id = args.profile_id or next(iter(profiles))
                if args.source_revision is not None:
                    raise ValueError("admitted profiles have an exact source revision")
                output = _execute_profile(
                    state, args.core_key, profile_id,
                    family=args.family, extension=args.extension, case_id=args.case_id,
                    workload_package=args.workload_package)
            else:
                if not entry.get("config"):
                    raise ValueError("core has no legacy config; select an admitted profile")
                if not args.legacy and profiles:
                    raise ValueError("core has legacy and admitted profiles; select --legacy or --profile-id")
                output = onboard(
                    entry["url"], state_root=state, repository_root=root,
                    branch=entry["branch"], source_sha=args.source_revision,
                    allow_locked_initial=bool(args.source_revision),
                    test_family=args.family, test_extension=args.extension,
                    test_case_id=args.case_id,
                    custom_workload_path=args.workload_package)
            code = 0 if output["status"] == "passed" else 2
        elif args.command == "profile-execute":
            if not os.environ.get("PROCESSORCI_JOB_ID"):
                raise ValueError("profile-execute requires a scheduler job")
            _processorci_revision()
            output = _execute_profile(state, args.core_key, args.profile_id)
            # A durable run receipt is a completed scheduler job even when its
            # qualification status is blocked or failed.
            code = 0
        elif args.command == "profile-run":
            root = Path(__file__).resolve().parents[1]
            revision = _processorci_revision()
            pins = component_pins(root)
            if args.plan_id:
                if not re.fullmatch(r"[0-9a-f]{64}", args.plan_id):
                    raise ValueError("invalid profile plan ID")
                plan = Plan.from_dict(read_json(
                    state / "profile-plans" / f"{args.plan_id}.json"))
                selected = []
                for job in plan.jobs:
                    if (job.stage != "admitted_profile" or len(job.argv) < 3
                            or job.argv[-3] != "profile-execute"):
                        raise ValueError("saved plan is not an admitted profile plan")
                    key, profile_id = job.argv[-2:]
                    selected.append((key, load_admitted_profile(
                        core_key=key, profile_id=profile_id, state_root=state,
                        repository_root=root, pins=pins)))
                expected = build_profile_plan(
                    selected, state_root=state, component_pins=pins,
                    processorci_revision=revision)
                if expected.as_dict() != plan.as_dict() or plan.plan_id != args.plan_id:
                    raise ValueError("saved profile plan differs from selected runtime")
            else:
                selected = select_profiles(
                    state_root=state, repository_root=root,
                    component_pins=pins, core_key=args.core)
                plan = build_profile_plan(
                    selected, state_root=state, component_pins=pins,
                    processorci_revision=revision)
            plan_path = state / "profile-plans" / f"{plan.plan_id}.json"
            if plan_path.exists():
                if Plan.from_dict(read_json(plan_path)).as_dict() != plan.as_dict():
                    raise ValueError("stored profile plan differs from selected inputs")
            else:
                atomic_json(plan_path, plan.as_dict())
            if args.plan:
                output = {"status": "planned", "profile_count": len(plan.jobs),
                          "plan": plan.as_dict(), "plan_path": str(plan_path)}
                code = 0
            else:
                scheduler_root = state / "profile-scheduler"
                sweep = run_plan(
                    plan, scheduler_root, mode=args.mode, max_jobs=args.max_jobs,
                    memory_budget_bytes=args.memory_budget_gib * 1024 ** 3,
                    scratch_budget_bytes=args.scratch_budget_gib * 1024 ** 3)
                output = summarize_profile_sweep(sweep, plan, scheduler_root)
                target = state / "profile-batches" / f"{sweep.sweep_id}.json"
                output["summary_path"] = str(target)
                atomic_json(target, output)
                code = 0 if output["status"] == "passed" else 2
        elif args.command == "profile-status":
            if re.fullmatch(r"[0-9a-f]{32}", args.batch_id):
                output = read_json(state / "profile-batches" / f"{args.batch_id}.json")
            elif re.fullmatch(r"[0-9a-f]{64}", args.batch_id):
                Plan.from_dict(read_json(
                    state / "profile-plans" / f"{args.batch_id}.json"))
                sweeps_root = state / "profile-scheduler" / "sweeps"
                matches = [read_json(path) for path in sweeps_root.glob("*.json")]
                matches = [row for row in matches if row.get("plan_id") == args.batch_id]
                if not matches:
                    output = {"status": "planned", "plan_id": args.batch_id}
                else:
                    current = max(matches, key=lambda row: row["started_at_ns"])
                    completed = state / "profile-batches" / f"{current['sweep_id']}.json"
                    output = read_json(completed) if completed.exists() else current
            else:
                raise ValueError("invalid profile batch or plan ID")
            code = 0
        elif args.command == "configs":
            root = Path(__file__).resolve().parents[1]
            if args.config_command == "show":
                catalog_id, separator, key = args.ref.partition(":")
                if not separator or not key:
                    raise ValueError("config ref must be CATALOG:KEY")
                entry = Catalog(root, catalog_id).get(key)
                output = {"status": "selected", "config": entry.as_dict()}
            else:
                catalog = Catalog(root, args.catalog)
                entries = (catalog.select(core=args.core, all_profiles=True)
                           if args.core else catalog.entries)
                output = {"status": "selected", "catalog": catalog.catalog_id,
                          "catalog_sha256": catalog.manifest_sha256,
                          "count": len(entries),
                          "configs": [entry.as_dict() for entry in entries]}
            code = 0
        elif args.command in {"catalog-run", "run-configs"}:
            root = Path(__file__).resolve().parents[1]
            revision = _processorci_revision()
            pins = component_pins(root)
            if args.plan_id:
                if args.all_profiles:
                    raise ValueError("saved plan cannot be combined with --all-profiles")
                if not re.fullmatch(r"[0-9a-f]{64}", args.plan_id):
                    raise ValueError("invalid catalog plan ID")
                plan = Plan.from_dict(read_json(
                    state / "catalog-plans" / f"{args.plan_id}.json"))
                if plan.plan_id != args.plan_id:
                    raise ValueError("saved catalog plan ID differs from filename")
                catalog_cache = {}
                pinned_entries = []
                for job in plan.jobs:
                    if job.stage != "catalog_intake" or len(job.argv) < 7:
                        raise ValueError("saved plan is not a catalog intake plan")
                    ref = job.argv[6]
                    catalog_id, separator, key = ref.partition(":")
                    if not separator:
                        raise ValueError("saved catalog plan has an invalid ref")
                    if catalog_id not in catalog_cache:
                        catalog_cache[catalog_id] = Catalog(root, catalog_id)
                    pinned_entries.append(catalog_cache[catalog_id].get(key))
                expected = build_catalog_plan(
                    pinned_entries, state_root=state, component_pins=pins,
                    processorci_revision=revision)
                if expected.as_dict() != plan.as_dict():
                    raise ValueError("saved catalog plan differs from selected runtime")
                catalog_id = "saved-selection"
                catalog_sha = None
            else:
                catalog_id = args.catalog
                key = args.config
                if args.config_ref:
                    catalog_id, separator, key = args.config_ref.partition(":")
                    if (not separator or not key or
                            args.catalog != DEFAULT_CATALOG and args.catalog != catalog_id):
                        raise ValueError("config ref must be CATALOG:KEY and match --catalog")
                catalog = Catalog(root, catalog_id)
                entries = catalog.select(config_key=key, core=args.core,
                                         all_configs=args.all, all_profiles=args.all_profiles)
                plan = build_catalog_plan(
                    entries, state_root=state, component_pins=pins,
                    processorci_revision=revision)
                catalog_sha = catalog.manifest_sha256
            plan_path = state / "catalog-plans" / f"{plan.plan_id}.json"
            if plan_path.exists():
                if Plan.from_dict(read_json(plan_path)).as_dict() != plan.as_dict():
                    raise ValueError("stored catalog plan differs from selected inputs")
            else:
                atomic_json(plan_path, plan.as_dict())
            if args.plan:
                output = {"status": "planned", "catalog": catalog_id,
                          "catalog_sha256": catalog_sha,
                          "config_count": len(plan.jobs), "plan": plan.as_dict(),
                          "plan_path": str(plan_path)}
                code = 0
            else:
                scheduler_root = state / "catalog-scheduler"
                sweep = run_plan(
                    plan, scheduler_root, mode=args.mode, max_jobs=args.max_jobs,
                    memory_budget_bytes=args.memory_budget_gib * 1024 ** 3,
                    scratch_budget_bytes=args.scratch_budget_gib * 1024 ** 3)
                output = summarize_catalog_sweep(sweep, plan, scheduler_root)
                target = state / "catalog-batches" / f"{sweep.sweep_id}.json"
                atomic_json(target, output)
                output["summary_path"] = str(target)
                code = 0 if output["status"] == "passed" else 2
        elif args.command == "catalog-status":
            if re.fullmatch(r"[0-9a-f]{32}", args.batch_id):
                output = read_json(state / "catalog-batches" / f"{args.batch_id}.json")
            elif re.fullmatch(r"[0-9a-f]{64}", args.batch_id):
                Plan.from_dict(read_json(
                    state / "catalog-plans" / f"{args.batch_id}.json"))
                sweeps_root = state / "catalog-scheduler" / "sweeps"
                matches = [read_json(path) for path in sweeps_root.glob("*.json")]
                matches = [row for row in matches if row.get("plan_id") == args.batch_id]
                if not matches:
                    output = {"status": "planned", "plan_id": args.batch_id}
                else:
                    current = max(matches, key=lambda row: row["started_at_ns"])
                    completed = state / "catalog-batches" / f"{current['sweep_id']}.json"
                    output = read_json(completed) if completed.exists() else current
            else:
                raise ValueError("invalid catalog batch or plan ID")
            code = 0
        elif args.command == "catalog-execute":
            if not os.environ.get("PROCESSORCI_JOB_ID"):
                raise ValueError("catalog-execute requires a scheduler job")
            _processorci_revision()
            output = execute_catalog_entry(
                repository_root=Path(__file__).resolve().parents[1],
                state_root=state, ref=args.ref,
                expected_config_sha256=args.config_sha256,
                expected_source_revision=args.source_revision,
                component_pins=component_pins(Path(__file__).resolve().parents[1]),
            )
            # Exit zero means a durable job receipt was written; the batch
            # summary uses the nested status for qualification.
            code = 0
        elif args.command == "status":
            output = RunStore(state).get_run(args.run_id)
            code = 0
        elif args.command == "compare":
            output = RunStore(state).compare_runs(args.old_run_id, args.new_run_id)
            code = 0
        elif args.command in {"inspect-core", "inspect-run", "inspect-plan",
                              "unresolved", "plan-work", "evidence", "specialist-context"}:
            service = CoordinationService(state, Path(__file__).resolve().parents[1])
            if args.command == "inspect-core":
                output = service.inspect_core(args.core_key)
            elif args.command == "inspect-run":
                output = service.inspect_run(args.run_id)
            elif args.command == "inspect-plan":
                output = service.inspect_plan(args.plan_id)
            elif args.command == "unresolved":
                output = service.list_unresolved(args.run_id)
            elif args.command == "plan-work":
                output = service.plan_work(args.run_id, offset=args.offset, limit=args.limit)
            elif args.command == "evidence":
                output = service.collect_evidence(args.run_id, args.attempt_id)
            else:
                output = service.specialist_context(args.run_id, args.provider,
                                                    args.target_id)
            code = 0
        elif args.command in {"open-specialist", "attach-specialist", "attach-perf-replay",
                              "perf-replay-disposition",
                              "specialist-attachment", "propose-target",
                              "validate-target", "target-candidate"}:
            service = TargetProposals(state, Path(__file__).resolve().parents[1])
            if args.command == "open-specialist":
                output = service.open_specialist_session(args.run_id, args.provider,
                                                         args.target_id)
            elif args.command == "attach-specialist":
                output = service.attach_specialist_receipt(args.session_id, args.result_id)
            elif args.command == "attach-perf-replay":
                output = service.attach_perf_replay(
                    args.session_id, args.original_job_id, args.candidate_job_id,
                    args.candidate_catalog)
            elif args.command == "perf-replay-disposition":
                output = service.perf_replay_disposition(
                    args.session_id, args.original_job_id)
            elif args.command == "specialist-attachment":
                output = service.specialist_attachment(args.session_id, args.attachment_id)
            elif args.command == "propose-target":
                if len(args.fact_json.encode()) > 64 * 1024:
                    raise ValueError("target fact JSON exceeds byte limit")
                output = service.propose_target_profile(
                    args.run_id, profile=args.profile, case_id=args.case_id,
                    fact_name=args.fact_name, fact_value=json.loads(args.fact_json),
                    reason=args.reason, attempt_number=args.attempt_number)
            elif args.command == "validate-target":
                output = service.validate_target_profile(args.proposal_id)
            else:
                output = service.target_candidate_result(args.proposal_id)
            code = 0 if output.get("status") not in {"blocked", "rejected"} else 2
        elif args.command == "reconcile":
            pins = component_pins(Path(__file__).resolve().parents[1])
            if args.push and not args.core_key:
                raise ValueError("push reconciliation requires a tracked core key")
            if args.core_key:
                result = reconcile_tracked_core(
                    state, args.core_key, component_pins=pins,
                    trigger="push" if args.push else "scheduled")
                output = result.as_dict()
                code = 0 if result.status != "blocked" else 2
            else:
                results = reconcile_all_tracked(state, component_pins=pins)
                output = {"results": [item.as_dict() for item in results]}
                code = 0 if all(item.status != "blocked" for item in results) else 2
        elif args.command == "queue":
            output = read_queue(state)
            code = 0
        elif args.command == "plan-queue":
            output = build_queued_plan(
                state, processorci_revision=_processorci_revision()).as_dict()
            code = 0
        elif args.command == "run-queue":
            with file_lock(state / ".queue-coordinator.lock"):
                recover_interrupted_queue(state)
                plan = build_queued_plan(state, processorci_revision=_processorci_revision())
                sweep = run_plan(
                    plan, state, mode=args.mode, max_jobs=args.max_jobs,
                    memory_budget_bytes=args.memory_budget_gib * 1024 ** 3,
                    scratch_budget_bytes=args.scratch_budget_gib * 1024 ** 3)
            output = sweep.as_dict()
            code = 0 if sweep.status == "passed" else 2
        elif args.command == "recover-queue":
            output = recover_interrupted_queue(state)
            code = 0
        elif args.command in {"run-queued", "execute-queued"}:
            if args.command == "execute-queued":
                if not os.environ.get("PROCESSORCI_JOB_ID"):
                    raise ValueError("execute-queued requires a scheduler job")
                _processorci_revision()
                output = run_queued_item(
                    state, Path(__file__).resolve().parents[1], args.item_id)
            else:
                with file_lock(state / ".queue-coordinator.lock"):
                    with file_lock(state / ".scheduler.lock"):
                        output = run_queued_item(
                            state, Path(__file__).resolve().parents[1], args.item_id)
            code = 0 if (output["status"] == "passed" or
                         (args.command == "execute-queued" and "run" in output)) else 2
        elif args.command == "verify-queued":
            _processorci_revision()
            output = verify_queued_item(state, args.item_id)
            code = 0 if output["run_status"] == "passed" else 2
        elif args.command == "retry-queued":
            output = retry_queued_item(state, args.item_id)
            code = 0
        else:
            output = CoreRegistry(state / "registry.json")._read()
            code = 0
    except (RepositoryError, ValueError, OSError, RuntimeError) as exc:
        output = {
            "status": "input_error" if isinstance(exc, (RepositoryError, ValueError)) else "failure",
            "reason": str(exc),
            "code": exc.code if isinstance(exc, RepositoryError) else type(exc).__name__,
        }
        code = 2
    print(json.dumps(output, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
