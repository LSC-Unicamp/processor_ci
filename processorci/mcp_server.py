"""Optional read-only MCP view over retained ProcessorCI workflow evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from processorci.coordination import CoordinationService


MAX_OUTPUT = 128 * 1024


def create_server(*, state_root: str | Path,
                  repository_root: str | Path | None = None):
    from fastmcp import FastMCP  # Optional for ordinary URL and queue commands.

    root = Path(repository_root or Path(__file__).resolve().parents[1])
    service = CoordinationService(Path(state_root), root)
    server = FastMCP("ProcessorCI workflow coordination")

    def response(value: dict) -> str:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
        if len(raw.encode("utf-8")) > MAX_OUTPUT:
            raise ValueError("coordination response exceeds byte limit")
        return raw

    @server.tool
    def inspect_core(core_key: str) -> str:
        """Read a tracked core and its three most recent saved runs."""
        return response(service.inspect_core(core_key))

    @server.tool
    def inspect_run(run_id: str) -> str:
        """Read the pinned identity and bounded stage summary of one run."""
        return response(service.inspect_run(run_id))

    @server.tool
    def inspect_plan(plan_id: str) -> str:
        """Read a saved immutable scheduler plan without executing it."""
        return response(service.inspect_plan(plan_id))

    @server.tool
    def list_unresolved(run_id: str) -> str:
        """Group unresolved facts and test blockers by their owning component."""
        return response(service.list_unresolved(run_id))

    @server.tool
    def collect_evidence(run_id: str, attempt_id: str) -> str:
        """Read one attributed stage's hashes and bounded retained log excerpts."""
        return response(service.collect_evidence(run_id, attempt_id))

    @server.tool
    def specialist_context(run_id: str, provider: str,
                           target_id: str | None = None) -> str:
        """Get a pinned handoff to Discover, Wrapper or Perf's own MCP."""
        return response(service.specialist_context(run_id, provider, target_id))

    @server.tool
    def compare_runs(old_run_id: str, new_run_id: str) -> str:
        """Compare saved runs using ProcessorCI's equivalence-aware comparison."""
        return response(service.compare(old_run_id, new_run_id))

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="processorci-mcp")
    parser.add_argument("--state-root", type=Path, required=True)
    args = parser.parse_args(argv)
    create_server(state_root=args.state_root).run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
