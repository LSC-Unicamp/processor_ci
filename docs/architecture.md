# Current orchestrator architecture

ProcessorCI owns the URL workflow, run identity, scheduling and results. It
does not copy the specialist tools' discovery, binding, validation or repair
algorithms. `components/` contains Git submodules; each run records the exact
component gitlinks and the Infrastructure configuration-contract digest.
The checked-out gitlinks, rather than the branches named in `.gitmodules`, are
the executable component versions.

| Responsibility | Current location |
| --- | --- |
| Core URL, exact checkout and source asset preflight | `processorci/repository.py` |
| Tracked cores, observed and tested commits | `processorci/registry.py` |
| Intake and component handoffs | `processorci/workflow.py`, `processorci/adapters/` |
| Host target selection and directed execution | `processorci/host_perf.py`, `processorci/rtl_target.py`, `processorci/test_execution.py` |
| Durable queue and resource-aware execution | `processorci/reconcile.py`, `processorci/queued_workflow.py`, `processorci/scheduler/` |
| Receipts, log retention and comparisons | `processorci/results.py` |
| Optional cross-component coordination | `processorci/coordination.py`, `processorci/coordination_actions.py`, `processorci/mcp_server.py` |
| Reviewed configuration contract | `components/infrastructure/` |
| Versioned RV-Bench reference configs and wrapper HDL | `configs/`, `wrappers/` |

## One URL run

1. `add` resolves the requested GitHub repository and branch to one exact
   commit. Missing core submodules or LFS objects block source preflight.
2. Discover runs on an isolated checkout. It ranks top candidates, selects
   ordered effective sources and runs the relevant frontend. `--top` guides
   the selection; the report retains the other candidates and failed attempts.
   ProcessorCI checks the CLI status, report, config, source revision and
   artifact digests before admitting the neutral config.
3. Wrapper receives that config, the same checkout and, for generated-source
   jobs, the Discover report. It inspects the interface, detects the bus,
   chooses a supported adapter, binds, renders, compiles and validates the
   candidate. ProcessorCI records each step's command, output and status.
4. Only a `qualified` Wrapper handoff with `fully_qualified` scope and an empty
   missing suite advances to Tests and Perf. A compile pass or a passing
   fixed-fixture probe alone does not qualify a new core.

The versioned RV-Bench catalogs are retained references and are never
automatically selected in this run. Their historical wrapper-validation
labels do not replace the exact handoff in step 4.
5. Tests selection uses an admitted ISA profile while Inspector's checked ISA
   handoff is deferred. Execution requires a checked target. Perf selects
   available FPGA and ASIC targets from host and reviewed target inventories;
   unavailable stages remain visible as blocked.
6. The run store retains stage receipts and compares equivalent run identities
   across core revisions. Raw logs are kept for the latest three tested core
   commits; older normalized summaries and digests remain.

For the Discover and Wrapper input contracts, see the
[specialist handoff guide](guides/discover-wrapper-handoff.md). The
[roadmap](orchestrator-refactor-gap-analysis.md) records the frozen phase
checks; [evidence](evidence/README.md) records selected historical jobs.

## Updates and repair

`reconcile` observes new branch commits and queues exact revisions. An
existing admitted config is replayed through Discover's bounded revalidation
path; a source or preparation mismatch blocks the new run rather than
silently promoting a different configuration. The queue keeps attempts
separate, and `compare` reports test and stage changes only for comparable
identities.

The ordinary workflow is deterministic. Discover, Wrapper and Perf own their
optional specialist MCPs. ProcessorCI's optional MCP attaches reviewed
specialist receipts and holds target proposals privately. A proposal is not
an ordinary run selection until it has separate review and a fresh applicable
run. The [I5 plan](i5-mcp-coordination-plan.md) details that boundary.
