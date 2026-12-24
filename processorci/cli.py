"""URL-only ProcessorCI intake CLI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from processorci.registry import CoreRegistry
from processorci.repository import RepositoryError
from processorci.results import RunStore
from processorci.workflow import onboard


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
