"""Optional read-only MCP view over retained ProcessorCI workflow evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from processorci.coordination import CoordinationService
from processorci.target_proposals import TargetProposals


MAX_OUTPUT = 128 * 1024


def create_server(*, state_root: str | Path,
                  repository_root: str | Path | None = None):
    from fastmcp import FastMCP  # Optional for ordinary URL and queue commands.

    root = Path(repository_root or Path(__file__).resolve().parents[1])
    service = TargetProposals(Path(state_root), root)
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
    def plan_work(run_id: str, offset: int = 0, limit: int = 128) -> str:
        """Page every selected case and its owner-attributed blockers."""
        return response(service.plan_work(run_id, offset=offset, limit=limit))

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
    def open_specialist_session(run_id: str, provider: str,
                                target_id: str | None = None) -> str:
        """Open private state for a pinned existing specialist MCP."""
        return response(service.open_specialist_session(run_id, provider, target_id))

    @server.tool
    def attach_specialist_receipt(session_id: str, result_id: str) -> str:
        """Re-read and attach one exact specialist result without promotion."""
        return response(service.attach_specialist_receipt(session_id, result_id))

    @server.tool
    def attach_perf_replay(session_id: str, original_job_id: str,
                           candidate_job_id: str, candidate_catalog: str) -> str:
        """Attach one admitted disposable ASIC replay from Perf's MCP."""
        return response(service.attach_perf_replay(
            session_id, original_job_id, candidate_job_id, candidate_catalog))

    @server.tool
    def perf_replay_disposition(session_id: str, original_job_id: str) -> str:
        """Return typed unsupported when this Perf job lacks a reviewed replay."""
        return response(service.perf_replay_disposition(
            session_id, original_job_id))

    @server.tool
    def specialist_attachment(session_id: str, attachment_id: str) -> str:
        """Read one saved attachment after a client reconnects."""
        return response(service.specialist_attachment(session_id, attachment_id))

    @server.tool
    def propose_target_profile(run_id: str, profile: str, case_id: str,
                               fact_name: str, fact_value: object,
                               reason: str, attempt_number: int = 1) -> str:
        """Stage one pinned execution-target claim for the selected fixed probe."""
        return response(service.propose_target_profile(
            run_id, profile=profile, case_id=case_id, fact_name=fact_name,
            fact_value=fact_value, reason=reason, attempt_number=attempt_number))

    @server.tool
    def validate_target_profile(proposal_id: str) -> str:
        """Run or read one bounded private target probe under scheduler exclusion."""
        return response(service.validate_target_profile(proposal_id))

    @server.tool
    def target_candidate_result(proposal_id: str) -> str:
        """Read one private proposal result and verify its retained probe hash."""
        return response(service.target_candidate_result(proposal_id))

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
