# Phase I5: MCP coordination implementation plan

Status: proposed implementation detail for the two **unchanged** frozen I5
checks in `orchestrator-refactor-gap-analysis.md`. Date: 2026-12-24. This
plan describes the central service and its evidence gates; it does not mark
I5 complete or change the default URL workflow.

## Goal and present boundary

ProcessorCI already has typed registry, queue, immutable job plan, target
fact, test-preflight and retained-result APIs. `processorci add URL` runs
without an agent. The central MCP should expose those same APIs to an agent
at initial planning and during diagnosis, then route bounded candidate work
to the owning specialist. It must not implement a second discovery, Wrapper,
Perf or Tests algorithm.

| Existing owner | Available now | Coordination gap |
| --- | --- | --- |
| Discover | Pinned source/config reports; a failed-report MCP with bounded source reads and candidate validation. | ProcessorCI has no central view joining Discover alternatives to later Wrapper and target outcomes. |
| Wrapper | MCP inspection, bus detection, adapter selection, binding, rendering, compilation, behavioral oracles and isolated patch validation. | The orchestrator does not expose one stable chain from selected Wrapper candidate to target facts and test blockers. |
| Inspector | Pinned adapter reports that the current `main` has no public checked ISA handoff. | ISA stays explicitly deferred. An agent cannot convert `march` or a source-backed assumption into checked ISA evidence. |
| Tests | Finite directed, ACT4 and riscv-dv catalog and deterministic target preflight. | Many selected packages are blocked by missing target capabilities or package build/asset work; there is no central investigation queue by owner and evidence. |
| Perf | Selected-job MCPs for ASIC, FPGA metrics and hardware, including classified bounded repair/replay paths. | ProcessorCI records target failures but does not offer one source-pinned, reviewable proposal path from its run to a specialist replay. |
| Controller/Communication | Checked source pins and finite target facts. | No general fact extractor verifies reset, memory, loading and completion for an arbitrary core and generated Wrapper. |
| ProcessorCI | Registry, queue, scheduler, target facts, run store and comparison. | No central MCP façade or typed cross-component proposal lifecycle; legacy launch scripts and README commands still coexist with the new CLI. |

## Where AI can help

An agent can **investigate and propose** the following gaps. The associated
host or specialist check determines whether the gap is closed.

| Gap | Useful agent action | Required admission evidence |
| --- | --- | --- |
| Several plausible processor tops or source preparations | Examine bounded Discover alternatives and source context; propose one top or preparation candidate. | Discover reruns the exact frontend job and pins the chosen source/config. Other viable tops stay visible. |
| Ambiguous bus, adapter or connection mapping | Use Wrapper's observed interface and `detect_bus`/adapter list, then propose a binding or state-machine repair. | Wrapper compiles the exact candidate and runs every applicable behavioral oracle. A source guess or smoke compile alone cannot qualify it. |
| Missing or conflicting target facts | Locate reset PC, sequence, clocks, RAM geometry, image loading, completion/transport and limits in checked RTL, generated Wrapper, Controller/Communication or prior receipts; propose a target profile or a small probe. | `TargetFactReceipt` validates file hashes and excerpts, detects conflicts, and a bounded target run verifies behavior where source association is insufficient. Unknown/assumed facts continue blocking dependent packages. |
| Test packages blocked by target mismatch | Group `CasePreflight.reasons` by owner and suggest a compatible image relocation, memory/service provision, observer or limit change. | Tests preflight reruns for **all** ISA-matching packages; package bytes, target identity and executable probe are pinned. The agent cannot silently narrow the default test set. |
| Package build or malformed assets | Route `package:requires_build`, malformed image/reference and unsupported requirement reports to the Tests owner with exact asset IDs. | The Tests package builder or reviewed catalog revision supplies valid bytes and a new preflight. ProcessorCI does not fabricate expected results. |
| FPGA/ASIC synthesis failure | Classify the first attributed stage, distinguish source delta, target asset, memory macro/limit, clock or tool issue, and request the matching Perf replay. | Perf owns a separately catalogued, single-axis candidate and checks its source, target, tool and output receipts. No candidate replaces a previous selected job merely because a model suggested it. |
| New core commit changes outcomes | Compare stable case IDs and raw logs, identify the first boundary and suggest an exact replay or config-version candidate. | `RunStore.compare_runs` must report comparable pins, target and package bytes with raw logs. A non-equivalent pair cannot be called an instruction regression. |

The current retained VexRiscv URL run (`250c7bd5250946748beff8b3bbdbef15`)
illustrates distinct owners. Its 130 blocked cases include overlapping
reset-PC/image-layout, memory-map/tohost, completion-observer and cycle-limit
reasons; 27 selected source cases report `package:requires_build`. Its ASAP7
job instead failed at a 4,096-bit synthesis memory cap against 71,168 inferred
bits. A coordinator should create separate target, Tests and Perf candidate
threads, not one guessed core repair. The earlier run comparison is
`non_equivalent` because its component pins, target and package selection
changed.

An agent **cannot close** an absent physical board, unavailable tool/license,
unreviewed RTL behavior, unsupported CSR/privilege/trap/interrupt/PMP/PMA
capability, or Inspector's missing checked-ISA handoff through text inference.
Such requirements remain `unknown`, `assumed`, `blocked` or `unsupported`
until the owning component produces a checked receipt. An ISA string and a
passing software reference do not establish DUT behavior.

## Service architecture

Use one typed `processorci.coordination` service behind both CLI operations
and an optional local stdio MCP façade. The MCP dependency is optional and
must not affect `processorci add`, scheduled reconciliation or headless runs.
It reads the existing state store rather than creating a second registry.

1. **Evidence view.** Assemble an immutable bundle keyed by run ID, core SHA,
   admitted config digest, component gitlinks, target identity, package
   digests and artifact references. Provide bounded excerpts and hashes, not
   unbounded logs or arbitrary filesystem paths. Every field names its
   source owner and a stable receipt/artifact ID.
2. **Requirement graph.** Join `TargetFactReceipt` statuses (`verified`,
   `assumed`, `unknown`, `conflict`), Tests case requirements, Wrapper route
   qualification and Perf target requirements. Expose one row per requirement
   with affected cases/jobs, current evidence, first blocker and owner.
   Conflicts block execution; model confidence is never a fact status.
3. **Specialist routing.** A fixed capability registry maps an allowed action
   to Discover, Wrapper, Tests or Perf. Launch their pinned CLI/MCP service
   with exact selected IDs in private state and scheduler-owned scratch.
   Inspector is read-only/unsupported until its checked handoff is integrated.
   The agent receives returned IDs and receipts, not shell access or a raw
   command-construction API.
4. **Candidate lifecycle.** A typed proposal contains parent run/failure ID,
   owner, action kind, selected source/config/tool/target/package pins,
   evidence refs, one bounded change, expected effect and validation profile.
   The host checks scope and pins, saves a candidate in isolation, delegates
   validation, and records `proposed`, `rejected`, `blocked` or `validated`.
   Promotion of an admitted config, Wrapper, target or package requires the
   owning gate and a separate reviewed selection; candidate success is not
   automatic promotion.
5. **Execution.** Start only a previously inspected immutable plan or one
   bounded candidate validation. Return a durable job ID immediately. Polling
   and reconnecting read the same receipt. Resource limits, exclusive board
   or license names, retries and log retention remain scheduler responsibilities.

### Initial MCP tool surface

Keep the public surface small and reuse the same service methods from the
CLI. All calls require exact IDs; no tool accepts arbitrary shell commands.

| Tool | Result |
| --- | --- |
| `inspect_core(core_key)` / `inspect_run(run_id)` | Registry selection, exact pins, stage status and bounded artifact links. |
| `collect_evidence(run_id, stage_id)` | Owner-attributed specialist and target evidence with hashes and read limits. |
| `list_unresolved(run_id)` | Requirement/fact rows and affected package or target IDs. |
| `plan_work(core_key_or_run_id)` | Immutable plan, all ISA-matching cases, preflight outcomes, budgets and missing facts; no execution. |
| `start_work(plan_id)` / `work_status(job_id)` | Scheduler submission and durable progress under existing resource rules. |
| `result(run_id)` / `compare(old_id, new_id)` | Existing run and equivalence-aware comparison APIs. |
| `propose_candidate(failure_id, proposal)` / `validate_candidate(proposal_id)` / `candidate_result(proposal_id)` | One pinned, bounded specialist or target candidate and saved validation. |

Separate `collect_evidence` and `validate_candidate` permissions by action
type. Limit returned text and proposal size, resolve IDs under the state
root, reject symlinks/changed hashes, and record caller, invocation, budget,
tool revision and result digest. A repeated read never reruns a tool. A
repeated validation uses its saved ID or creates a separately numbered
attempt without replacing the first log.

## Implementation order and acceptance

**I5-A: typed read-only coordination.** Extract registry, plan, target-fact,
test-preflight and result projections into the shared service. Add a small
stdio MCP façade and equivalent CLI reads. Accept when a pinned PicoRV32 and
VexRiscv run give the same IDs, facts, blockers and comparison status through
CLI, service and MCP, including a non-equivalent comparison negative. The
normal URL command runs with the optional MCP package absent.

**I5-B: requirement graph and initial planning.** Combine exact specialist
receipts and the complete Tests catalog; report every selected case as
runnable, blocked or unsupported with owner-attributed reasons. Accept when
reset/image/tohost conflicts, unavailable Inspector ISA, package-build cases
and missing board facts stay explicit. Model suggestions may rank
investigations, but cannot remove selected cases or mark facts verified.

**I5-C: bounded specialist action routing.** Connect Discover's candidate
and repair operations, Wrapper's detection/binding/validation, Perf's
selected repair/replay, and Tests' current catalog/preflight APIs through a
fixed allowlist. Accept when an agent can choose an adapter **before**
rendering, investigate a missing target fact, and request one reviewed Perf
replay without constructing commands or changing the admitted config.
Unavailable specialist operations return a typed `unsupported` result.

**I5-D: isolated target and repair proposals.** Implement the proposal schema,
private candidate state, source/excerpt checks and bounded target probe.
Accept one positive target-profile candidate, one conflict rejection, and a
Perf memory-limit classification against the retained Vex failure. Replay a
separately catalogued reviewed memory candidate where Perf supports it; the
Vex case remains `unsupported` for replay until such a catalog exists. Report the
candidate's own validation tier; require a separate reviewed selection and
full applicable rerun before using it in the ordinary workflow.

**I5-E: end-to-end and cleanup.** Exercise one URL-only run with the MCP
available and one with it absent, showing identical deterministic selections
when no candidate is approved. Exercise a failed stage, candidate validation,
run comparison, reconnect/status and scheduler interruption. Inventory
`main.py`, `config_generator.py`, `jenkins_generator.py`, `simulate.py`,
`utils/` and the README commands. Remove a legacy path only after its actual
caller and output are covered by the new CLI or an explicit compatibility
entrypoint. Publish the supported CLI/MCP commands, target inventory,
three-commit raw-log window, retained-summary behavior, optional board tier
and current Inspector limit. Then close the two frozen I5 checks.

## Test and parallel-work policy

Use focused schema and fail-closed tests for new proposal/fact transitions,
and a small number of end-to-end runs where they prove a real boundary.
Simple projection or documentation edits do not need mirror tests. Run
read-only service, requirement graph and specialist adapter work in separate
file ownership lanes; serialize shared CLI/schema integration and resource
heavy validations. Existing scheduler budgets and named exclusive resources
govern any concurrent candidate checks. Preserve failed and rejected
receipts, including the first diagnostic, rather than retrying until a pass.
