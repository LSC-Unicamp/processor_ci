"""URL-only ProcessorCI intake CLI."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from processorci.coordination import CoordinationService
from processorci.registry import CoreRegistry
from processorci.queued_workflow import (recover_interrupted_queue,
                                         run_queued_item, verify_queued_item)
from processorci.reconcile import (read_queue, reconcile_all_tracked,
                                   reconcile_tracked_core, retry_queued_item)
from processorci.repository import RepositoryError
from processorci.results import RunStore
from processorci.scheduler import run_plan
from processorci.scheduler.storage import file_lock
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
    evidence = commands.add_parser("evidence", help="read one stage's bounded evidence")
    evidence.add_argument("run_id")
    evidence.add_argument("attempt_id")
    specialist = commands.add_parser("specialist-context", help="read a pinned specialist MCP handoff")
    specialist.add_argument("run_id")
    specialist.add_argument("provider", choices=("discover", "wrapper", "perf"))
    specialist.add_argument("--target-id")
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
            receipt = onboard(
                args.url,
                state_root=state,
                repository_root=Path(__file__).resolve().parents[1],
                branch=args.branch,
                top_module=args.top_module,
                max_candidates=args.max_candidates,
                discover_timeout=args.discover_timeout,
            )
            output = receipt
            code = 0 if receipt["status"] == "passed" else 2
        elif args.command == "status":
            output = RunStore(state).get_run(args.run_id)
            code = 0
        elif args.command == "compare":
            output = RunStore(state).compare_runs(args.old_run_id, args.new_run_id)
            code = 0
        elif args.command in {"inspect-core", "inspect-run", "inspect-plan",
                              "unresolved", "evidence", "specialist-context"}:
            service = CoordinationService(state, Path(__file__).resolve().parents[1])
            if args.command == "inspect-core":
                output = service.inspect_core(args.core_key)
            elif args.command == "inspect-run":
                output = service.inspect_run(args.run_id)
            elif args.command == "inspect-plan":
                output = service.inspect_plan(args.plan_id)
            elif args.command == "unresolved":
                output = service.list_unresolved(args.run_id)
            elif args.command == "evidence":
                output = service.collect_evidence(args.run_id, args.attempt_id)
            else:
                output = service.specialist_context(args.run_id, args.provider,
                                                    args.target_id)
            code = 0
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
