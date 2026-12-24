# Phase I5 coordinator: retained-evidence entry point

Status: I5-A read-only entry point implemented; I5-B through I5-E remain open.
Date: 2026-12-24. The two frozen I5 checks in
`orchestrator-refactor-gap-analysis.md` are unchanged.

`processorci.coordination.CoordinationService` now reads the existing registry,
immutable plans and run store. `processorci.mcp_server` exposes that service as
an optional stdio FastMCP server; the ordinary URL and queue commands never
import FastMCP. The CLI exposes the same reads through `inspect-core`,
`inspect-run`, `inspect-plan`, `unresolved`, `evidence` and
`specialist-context`. Existing `status` and `compare` commands retain their
formats. The MCP adds a `compare_runs` view of that existing comparison.

Example:

```sh
python -m processorci.cli --state-root STATE unresolved RUN_ID
python -m processorci.cli --state-root STATE specialist-context RUN_ID perf --target-id TARGET_ID
python -m processorci.mcp_server --state-root STATE
```

The read-only handoff points to the *owning* specialist MCP. Discover gets a
retained failed report only when its hash and source revision match. Wrapper
gets the admitted config and clean pinned source and must create a new private
candidate state; the former run's scratch and candidate ID are not reused.
Perf gets the exact retained target catalog. Handoffs check the recorded
component pin against the current gitlink and materialized component HEAD.
Missing, changed or unmaterialized inputs return a blocked or unsupported
context. No specialist repair logic, target-profile proposal, scheduler write,
or automatic candidate promotion is implemented in this slice.

The bounded requirement view groups nonverified target facts, case preflight
reasons, the deferred Inspector handoff, and failed Discover, Wrapper and Perf
stages by owner. It preserves overlapping case blockers. Stage evidence
verifies retained log hashes and returns at most 4 KiB per stream. The MCP
limits each JSON response to 128 KiB. Raw evidence pruned by the three-commit
window remains unavailable rather than being reconstructed.

On the retained VexRiscv run
`250c7bd5250946748beff8b3bbdbef15`, the service reported 130 blocked and
one passed case, 16 unresolved groups, an available pinned Perf catalog for
`asap7-orfs`, and an available Wrapper input context. Comparison with run
`09f28ca969a345a09f9fbf7214edb2d7` remained `non_equivalent` because
component, target and package identities differ. A real in-process FastMCP
client read the same run summary. These are read-only local receipts, not a new
end-to-end MCP repair validation.

Next I5 work must include the complete package/target requirement graph,
pre-render Wrapper selection handoff, specialist receipt attachment, isolated
execution-target proposals, scheduler operations, and legacy cleanup. The
current source checkout must be clean for a source-based handoff; a dirty or
absent checkout needs a separately prepared exact-SHA copy before specialist
use.
