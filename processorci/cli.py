"""URL-only ProcessorCI intake CLI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from processorci.registry import CoreRegistry
from processorci.queued_workflow import run_queued_item
from processorci.reconcile import (read_queue, reconcile_all_tracked,
                                   reconcile_tracked_core, retry_queued_item)
from processorci.repository import RepositoryError
from processorci.results import RunStore
from processorci.workflow import component_pins, onboard


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return number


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
    commands.add_parser("cores", help="show the moving core registry")
    reconcile = commands.add_parser("reconcile", help="queue every new commit on tracked branches")
    reconcile.add_argument("core_key", nargs="?", help="one tracked core; omit for scheduled scan")
    reconcile.add_argument("--push", action="store_true", help="scan after a push notification")
    commands.add_parser("queue", help="show the durable moving-core queue")
    run_queued = commands.add_parser("run-queued", help="run one queued exact core revision")
    run_queued.add_argument("item_id")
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
        elif args.command == "run-queued":
            output = run_queued_item(
                state, Path(__file__).resolve().parents[1], args.item_id)
            code = 0 if output["status"] == "passed" else 2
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
