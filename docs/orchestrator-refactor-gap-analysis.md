# ProcessorCI integration roadmap

Status: active integration roadmap, reconciled 2026-12-23. The integration
gates below define the work needed to turn the current URL intake into a
repeatable cross-tool workflow. Earlier sections retain the architecture and
ownership decisions; the dated [URL onboarding checkpoint](evidence/url-onboarding-checkpoint.md)
records the exact implemented commits and run evidence. A checked box means
the stated bounded capability has executable evidence, not that every core or
platform is qualified.

## Integration gates and order

Work on each gate in order unless an independent task has no prerequisite on
the preceding gate. Keep source, config, component, package and target hashes
in each attempt. A failing core or unavailable host tool produces a retained
diagnostic and does not change the selected config or suppress other jobs.

### I0 — URL intake and specialist handoff

- [x] Fetch one GitHub URL at an exact branch commit, retain its source assets,
  admit Discover's frontend-validated neutral config, and reuse those config
  bytes on later commits.
- [x] Run Wrapper's complete applicable public validation for the selected
  route and retain candidate and suite identities. The pinned VexRiscv route
  has a fully qualified Wrapper receipt.
- [x] Select the finite committed Tests catalog using an explicitly labeled
  source-backed ISA assumption while Inspector integration is deferred.
- [x] Select and execute every compatible supported Perf target found on this
  host. Retain each target's plan, native result, raw logs and unavailable
  reason. The VexRiscv ECP5 and Vivado reports are partial; ASAP7 has a
  retained synthesis memory-limit failure.
- [x] Let Discover select the highest-ranked validated top when the user gives
  no override. Retain its selected, attempted and untried candidate tops in
  the source-pinned report. `--top MODULE` requests one exact top; if Discover
  validates another, block promotion. A different top from an already admitted
  config requires a separate config version.

### I1 — Executable simulation target and package runs

- [x] Define a versioned, source-backed target-fact receipt for the exact
  qualified Wrapper plus Controller and Communication revisions: reset PC and
  sequence, memory map and size, image loading, clocks, cycle and wall limits,
  completion observer, and host transport. Mark each fact verified, assumed
  or unknown with its evidence source. Conflicts block dependent cases.
- [x] Construct one isolated RTL simulation target from those facts and prove
  that it loads a pinned package and observes completion. A Wrapper protocol
  pass alone cannot supply memory or completion facts.
- [x] Preflight every ISA-matching directed, ACT4 and riscv-dv package against
  the target; execute every runnable package and retain a case-level blocked
  reason for each unmet requirement. Keep package bytes, seed, oracle, argv,
  transcript and first failing diagnostic in per-case receipts.
- [x] Exercise at least one package on a pinned real core through the public
  URL command, then verify a deliberately unmet target requirement remains
  blocked without hiding the runnable cases.

I1 closed for the reviewed PicoRV32 `picorv32_wb` URL target on 2026-12-23.
The [I1 URL checkpoint](evidence/i1-url-target-checkpoint.md) pins the exact run,
selected package, target facts, raw asset archive and blocked decisions.
It does not qualify other cores, top choices, target profiles or Perf jobs.

### I2 — Result identity and cross-revision diagnosis

- [x] Bind the admitted simulation target digest and per-case package digests
  to the run. Key Perf attempts by stage **and target**, so several FPGA or
  ASIC targets remain distinct in comparisons and summaries.
- [x] Compare two exact core revisions only when config, target, component and
  package identities are equivalent. Record new/fixed/unchanged failures and
  non-equivalence with links to both retained raw logs; never infer an ISA
  regression solely from a changed outcome.
- [x] Prove the latest-three-tested-commits raw-log window and compact older
  summaries on the public update path, including a failed new commit and a
  still-readable prior qualified result.

I2 closed for the selected URL workflow on 2026-12-23. The
[I2 result checkpoint](evidence/i2-result-identity-checkpoint.md) separates real
same-target replay from the bounded four-revision orchestration test. It does
not claim that the current PicoRV32 run has a complete Perf result.

### I3 — Complete specialist results and release pins

- [x] Normalize successful FPGA reports into typed Perf measurements instead
  of leaving the generic result partial. Keep the raw ECP5 and Vivado reports
  independently inspectable. Diagnose VexRiscv's ASAP7 memory-limit failure
  through Perf's reviewed source/target repair path; do not turn it into a
  pass by changing ProcessorCI's aggregation.
- [x] Requalify the selected Tests and Perf branch commits and promote them to
  reviewed component `main` pins. Continue recording their exact gitlinks in
  every run.
- [x] Move the neutral configuration package and schemas into Infrastructure,
  merge the package branch to `main`, pin its hosted gitlink, and reject package
  byte drift.
- [ ] Integrate Inspector's checked ISA handoff in a later component update.
  Until then, keep the source-backed ISA assumption visible in selection and
  prevent it from becoming a checked ISA or DUT behavior claim.

I3 current integration scope closed on 2026-12-23. The dated scope decision
defers the Inspector handoff to a later component update; its frozen check
remains open. The [I3 checkpoint](evidence/i3-specialist-results-release-pins.md)
records the reviewed FPGA measurements, ASIC memory diagnosis, and Tests/Perf
`main` pins. No checked ISA or DUT behavior is inferred from the interim
source-backed ISA assumption.

### I4 — Moving core updates and parallel operation

- [x] Reconcile tracked branches on pushes and by scheduled fallback. Enqueue
  every newly reachable commit, deduplicate by core and SHA, and diagnose
  force-pushed or missing history without rewriting the admitted config.
- [x] Use one immutable dependency plan for serial and parallel modes. Admit
  independent jobs within CPU, memory and scratch budgets, isolate build
  roots, and serialize only named exclusive resources such as a board or
  license. Record interrupted/crashed attempts and retry without overwriting
  prior logs.
- [x] Demonstrate two independent core revisions or jobs overlapping while a
  dependent job waits, then show the same job identities and outcomes in
  serial mode. Add a local headless CI tier for these contracts.

I4 local closure evidence is in `docs/evidence/i4-integration-checkpoint.md`. The
full VexRiscv URL rerun produced retained FPGA and ASIC receipts; its ASIC
profile failed the existing synthesis memory limit, which is recorded as a
target outcome rather than a moving-core or scheduler failure.

### I5 — Coordination and repository handoff

- [x] Expose the same registry, plan, target facts and result APIs through a
  central MCP, including unresolved requirements and bounded repair proposals.
  The ordinary URL workflow remains callable without an agent.
- [x] Remove replaced legacy orchestration and document the supported CLI,
  target inventory, result retention and limits after the end-to-end command
  and comparison checks pass. Board execution is an additional tier when a
  physical board and pin binding exist.

The implementation sequence, dated Perf replay scope amendment, and AI
evidence boundaries are in `docs/i5-mcp-coordination-plan.md`. The
[I5 checkpoint](evidence/i5-coordination-actions-checkpoint.md) records the two URL
runs, bounded target probe, specialist handoffs and replay disposition. The
legacy command inventory found no root script whose caller and output were
already covered by the URL CLI; those compatibility entry points remain.
The original ASIC failures remain failures in retained history.

## Two different kinds of revision

**ProcessorCI tool repositories are Git submodules.** Discover, Wrapper,
Inspector, Perf, Tests, Controller, Communication and Infrastructure are pinned
by gitlinks in ProcessorCI. Infrastructure owns the shared configuration
contracts. Each pin selects an
explicit reviewed commit from that repository's `main` lineage. ProcessorCI
updates these pins periodically, then reruns cross-tool integration checks.
A tool update is a deliberate ProcessorCI change, separate from a core update.

**Core repositories follow selected upstream branches.** ProcessorCI maintains
a core list with repository URL, tracked branch (often `main`), and the current
observed commit. It does not freeze all core commits in an RV-Bench-style
edition lock. An upstream push advances the observed commit and queues a run
against that exact SHA. The run record still pins the SHA, source preparation,
tool gitlinks and exact argv so an individual result remains reproducible.
The last successful revision's summary remains available in history even if
the newest revision fails; raw logs follow the three-commit retention window.

The existing reviewed core configuration is reused unchanged on a new
upstream revision. A source or behavior change may make that configuration
invalid. ProcessorCI reports the failing stage and preserves the old config;
Discover or another specialist can propose a candidate correction. A reviewed
new config becomes a separate version. No push silently rewrites a top,
source list, bus binding, ISA, memory map or test oracle.

In the core registry, distinguish `observed_commit` (latest upstream branch
tip), `tested_commit` (latest commit with a completed run) and
`last_qualified_commit` (latest commit meeting the selected checks). These are
operational states, not three competing sources of core code. A failed test
does not roll the observed commit back. Each result is keyed by its tested
commit and configuration version.

## Replacement scope and legacy baseline

The repository began as a legacy FPGA build/Jenkins utility. Its historical
`main.py` and `core/fpga.py` read flat JSON, selected a local `rtl/<core>.sv`,
and created board Tcl to build or flash it. The old `config_generator.py`
duplicated Discover, while `core/jenkins.py` embedded test commands and fixed
serial ports. `config/` held 91 flat JSON files and `rtl/` held 94 SV wrappers;
the compared RV-Bench corpus had 202 named configs. These counts describe the
baseline, not the current URL workflow or a qualification denominator.

The URL path is implemented on the refactor branch. The dated
[repository layout decision](decisions/refactored-repository-layout-2026-12-24.md)
records the removal of the legacy root scripts and inputs after the user
selected the refactored workflow as the only supported path. The formerly
untracked `config/regfile_interfaces/` directory was removed by a later
explicit request. This status note does not change the frozen checks above.

RV-Bench provides the architectural pattern: a stable job key, prepared core
workspace, tool context, isolated scratch/results, resource-aware runner and
framework-owned run record. ProcessorCI need not inherit RV-Bench's frozen
corpus, edition sealing or benchmark-specific release policy. The shared
neutral configuration resolver should be the input contract; ProcessorCI
must still capture each consumer's final argv and native result.

## Proposed repository layout

This is the original target shape from the frozen roadmap. The
[current architecture](architecture.md) maps the implemented package and
specialist handoffs; some proposed subpackages below are represented by
modules rather than separate directories.

```text
components/                 Git submodules at reviewed main commits
  infrastructure/           Shared neutral configuration contract package
  discover/  wrapper/  inspector/  perf/  tests/
  controller/  communication/
processorci/                Installable orchestrator package
  cli.py                    list, plan, run, status, report, update-cores
  registry/                 core list, branch tracking, config versions
  jobs/                     effective-job identity, planner, dependencies
  scheduler/                serial and resource-aware parallel executors
  workspace/                core checkout/preparation and isolation
  adapters/                 public tool-command adapters
  execution/                RTL and optional device target adapters
  results/                  immutable receipts, logs, comparisons, diagnosis
  mcp/                      optional coordination facade over the same APIs
configs/                    reviewed core configs and target profiles
tests/                      focused orchestrator contract checks
docs/                       user guide, architecture, limitations, decisions
```

Core repositories are fetched into disposable cache/work directories. They
are not submodules. `runs/<core>/<commit>/<job-key>/` is illustrative result
storage; every run records its config digest, tool gitlinks, source commit,
prepared-source digest, exact commands, artifacts, resource use and outcomes.

## Run history and regression comparison

Here, a **retained run** means the complete saved result of one attempt on
one exact core revision. Retain an immutable run receipt **and its raw logs**
for each core SHA, config version, set of tool submodule pins, target profile
and test-package digest.
The receipt includes exact argv and environment selection, stdout/stderr,
frontend and compiler diagnostics, simulator or device transcripts, serial
traffic, completion/status bytes, timeout reason, and any bounded trace or
waveform artifact captured by that target. Store content hashes and sizes for
each artifact. Keep large artifacts in a content-addressed artifact store and
index them from the run database; do not put every pushed core's logs in Git.
The run record must remain readable after a newer commit fails or the current
core checkout moves. Failed, blocked and timed-out attempts are retained too
while their source SHA is within the raw-log window.

A completed run compares with the last qualified run for the **same admitted
config, target and test selection**, and preferably the same tool pins and
test-package bytes. Compare per-case outcomes, instruction or test identity,
completion status, error class, cycle counts and first relevant diagnostic.
If a stable directed case passed at the old core SHA and fails at the new SHA,
show both raw receipts and the first observable divergence; do not claim an
instruction regression until the wrapper, test bytes, target and environment
have been checked. For generated riscv-dv or ACT4 cases, pin seed, generator,
package bytes and oracle so the comparison is meaningful. If any comparison
input changed, report a **non-equivalent comparison** and run an explicit
replay or new baseline instead of calling it a core regression.

Track `new_failure`, `fixed_failure`, `unchanged_failure`, `new_pass`,
`not_run` and `non_equivalent` per case. A summary links both revisions and
their logs while those logs are retained. Retries are separate attempts under
one run request; they never overwrite the first failure.

**Raw-log retention is the latest three tested core commits per tracked core
branch.** Keep all stage logs, test logs, traces, and retry attempts for those
three source SHAs, whether the result passed, failed, blocked or timed out.
After a fourth commit's run reaches a terminal state, prune raw artifacts for
the oldest SHA, with content-addressed garbage collection that preserves any
artifact still referenced by a retained run. Keep compact older summaries:
source/config/tool/test identities, per-case outcomes, failure class, artifact
hashes and comparison metadata. A comparison needing a pruned raw log reports
`raw_comparison_unavailable`; it must not present a summary-only comparison
as an observed instruction trace. If the last qualified revision has aged
out, its summary remains visible but its raw-log baseline is unavailable.

## Serial and parallel execution modes

Follow RV-Bench's planner/executor split: build the same immutable job plan
for either `serial` or `parallel` mode. A job key includes its core SHA,
reviewed config digest, component gitlinks, stage, target and test selection.
The plan is a dependency graph: each job starts only after its required
preparation and evidence jobs succeed; independent cores and independent
branches of one core's graph may run concurrently. For example, two cores'
frontend jobs can overlap, while a core's Wrapper validation waits for its
own prepared source. A failure blocks only dependent jobs, with a saved
blocked receipt, and does not cancel unrelated cores.

`parallel` uses separate worker **processes** with a configurable `--max-jobs`
and per-job CPU/thread, memory, scratch-space and timeout limits. Admit work
from a queue using resource budgets rather than a permanent one-simulator
slot: two modest simulations may overlap if the host has capacity, while a
large synthesis job can consume more of the budget. Named exclusive resources
such as a board, serial endpoint or limited license serialize only jobs that
share them. Fair scheduling prevents a busy core from starving other updated
cores. `serial` remains the simple default and reproduces the same job keys
and stage semantics.

Each process gets its own writable source/build/scratch directory and log
stream. Immutable source downloads, tool submodules and approved packages may
be shared read-only after atomic preparation. A child writes one atomic
attempt receipt; the parent aggregates receipts by job key rather than
sharing mutable in-memory results. A killed worker, missing receipt or host
restart becomes an explicit interrupted/crashed attempt that can be retried
without overwriting earlier logs. The plan snapshots all component gitlinks
when queued so a periodic tool-pin update cannot mix versions within a run.
Multiple queued revisions of one core retain their exact SHAs and separate
results; a newer push does not silently discard an older queued revision.

The CLI and central MCP expose plan, queue, status and result by stable run/job
ID. `--continue-on-error` lets independent work finish. A requested fail-fast
mode stops *new* submissions and records which queued jobs did not run;
running jobs finish or are cancelled with their own receipts. A partial sweep
has a partial summary that can be inspected before all jobs finish. Final
regression comparison waits for the selected test jobs of that revision,
while individual stage logs are available as soon as their attempts end.

Qualification of this mode should show: serial and parallel plans yield the
same job identities and results; two independent jobs overlap; a dependent
job waits; memory/CPU and named-resource caps hold; one crash leaves other
jobs and both log streams intact; and two rapid core updates keep separate
receipts. These are scheduler contract checks, not additional core protocol
tests.

The standalone configuration-contracts checkout had no configured `origin`
remote. Its byte-identical package and schemas are now in the hosted
Infrastructure repository and pinned as a ProcessorCI submodule. The old
standalone revision remains in the Infrastructure package manifest as migration
provenance. Infrastructure `main` contains the selected package commit.

## Tool and execution ownership

| Owner | ProcessorCI consumes | ProcessorCI does not reimplement |
| --- | --- | --- |
| Discover | Neutral core config, ordered source closure, preparation and frontend report. | Top search, dependency expansion, HDL frontend diagnostics, source repair. |
| Wrapper | Generated wrapper, interface plan and complete applicable validation report for that exact core, wrapper and route. | Bus binding, adapter generation, state-machine repair, directed wrapper probes. |
| Inspector | Checked ISA and other metadata when available. For an early pilot an explicit source-backed ISA assumption is permitted and labeled as such. | ISA/architecture inference. |
| Perf | Selected ASIC/FPGA stage profile and synthesis/measurement receipt. | Stage source-delta search, target assets, synthesis diagnosis or MCP repair. |
| Tests | Directed, ACT4 and riscv-dv packages, requirements and result oracles. | Package generation, reference simulation, instruction-result classification. |
| Controller and Communication | Exact RTL image and host transport capabilities selected by an execution target. | Controller protocol implementation or serial byte encoding. |
| ProcessorCI | Tool scheduling, source revision tracking, effective job, test target execution, provenance and aggregate diagnosis. | Specialist algorithms and benchmark edition policy. |

The Tests [riscv-dv](../../processor_ci_tests/docs/riscv-dv-execution-target-handoff.md)
and [ACT4](../../processor_ci_tests/docs/act4-execution-target-handoff.md)
notes specify package/target boundaries. A **qualified wrapper** is the
generated wrapper passing Wrapper's full applicable validation suite for the
selected route, with the suite selection and any unsupported cases reported.
An unsupported required validation case leaves that wrapper unqualified.
A compile or one smoke probe alone does not qualify it. ProcessorCI checks
that this report names the exact core and wrapper bytes used in the test job.

An **execution target** is the concrete place and setup in which test program
bytes run: a compiled RTL simulator harness or an attached board; the exact
core, qualified Wrapper, Controller and Communication versions; actual reset
PC and sequence; implemented memory regions; image-loading method; cycle and
wall-clock limits; and the means of observing completion and diagnostics.
ProcessorCI should construct a target from checked component capabilities
where possible, then validate it against each test package. The URL-only path
must not require the user to supply this target as another input. If a
required target fact cannot be established, the affected tests get explicit
blocked results and the run explains the missing fact. This is an
execution contract, not another ISA guess or proof that the core passes the
program. A compile, HostMock, RTL run and board run are separate evidence
tiers.

By default, select **every test in the versioned, finite directed, riscv-dv
and ACT4 catalogs whose declared ISA requirements match Inspector's checked
ISA**. Only an explicit
user selection narrows that set. Additional package needs, such as a reset
PC, memory region, CSR service or interrupt source, are preflight checks:
run the case when its target can provide them; otherwise save a visible
`blocked` result with the exact missing capability. Do not silently remove
an ISA-matching case or infer that the core lacks a feature from a missing
target service. A case that executes and fails remains a test failure for
diagnosis, with its raw evidence retained.

Controller and Communication need no blanket rewrite for the first flat
serial profile. Their source bytes, memory geometry, bank topology, byte
lanes, reset and completion semantics must be checked in each target job.
The old main board definitions provide 4–16 KiB primary RAM; selected ACT4
CV32E40S simulation requires 512 KiB. A core-name match cannot admit that
package to the old board image. An interface change in Controller or
Communication should follow a concrete unsupported target capability.

## ProcessorCI coordination MCP

Expose an optional central MCP server over ProcessorCI's typed registry,
planner, result store and execution-target APIs. It is an entry point for an
agent coordinating Discover, Wrapper, Inspector, Perf and Tests, including
their own MCP tools. It is useful at **initial planning**, test and adapter
selection, and later diagnosis or repair. The ordinary scheduled pipeline
uses the same underlying APIs and does not depend on an agent being online.

The coordinator first asks specialists for their own evidence: Discover's
source/config report, Wrapper's selected and validated interface, Inspector's
checked ISA, Tests' package requirements, and Perf's stage profile. It then
builds a requirement/fact table for an execution target. Each fact has an
owner, source reference, selected job digest and one of `verified`, `assumed`
or `unknown`. Conflicting facts block the dependent run. In particular,
`march` cannot verify CSR, privilege, trap, interrupt, PMP/PMA or wakeup
behavior required by an ACT4 profile; Wrapper bus validation cannot establish
the Controller's RAM size or image loading behavior. A missing fact may be
proposed from checked RTL, documentation or prior receipts, but only a
source-backed validation or reviewed profile can promote it to `verified`.

The initial coordinator tool surface should be small: inspect a core/update,
collect specialist evidence, list unresolved target facts, plan all
ISA-matching tests and their preflight status, start a bounded job, read
progress/results, compare two revisions,
and submit/validate a proposed target-profile or repair change. Calls use
stable IDs and exact source/config/tool pins; a specialist proposal runs in
isolated scratch and does not modify the reviewed config or promote a result
on its own. The host owns limits, execution and promotion. The central MCP
links specialist receipts rather than copying their algorithms or granting
an agent arbitrary shell access.

For riscv-dv, unresolved target facts include actual reset PC, implemented
memory regions, image loading, cycle and wall limits, and the completion
observer. For ACT4, also reconcile its reviewed UDB/Sail/linker/macro profile
with core-visible CSR/reset/WARL behavior, privilege and traps, interrupts,
PMA/PMP, memory-mapped services and diagnostics. The planner lists cases
whose requirements are unverified as blocked and records why; an agent may
investigate or propose a target change. It must not infer unsupported DUT
behavior from `march` or from a software reference pass.

## First run from one GitHub URL

The intended public entry point is `processorci add <github-url>` followed
by automatic planning and execution. Its output is a complete run report,
even when some stages are blocked. A repository that cannot be compiled or
executed must produce a precise diagnostic, not a fabricated pass.

1. Resolve the GitHub repository and tracked branch to an exact SHA. Fetch
   into isolated storage; record submodules, LFS objects, generators and any
   missing authenticated inputs. A URL may contain several processor tops.
2. Ask Discover to explore bounded top/source candidates and publish a
   frontend-validated neutral config for each viable processor identity.
   Keep ambiguous alternatives explicit rather than silently selecting one.
   This generated first config is versioned and source-pinned. Later upstream
   revisions first reuse its exact bytes.
3. Ask Wrapper to construct each selected route and run its complete
   applicable validation suite on the exact generated wrapper. Only a pass
   of every required case qualifies that wrapper. A repair proposal gets its
   own candidate and full validation; it does not replace a passing wrapper
   or alter the core source without checked evidence.
4. Use Inspector's checked ISA when that handoff is integrated. In the interim,
   accept only an explicitly labeled, source-backed ISA assumption for package
   selection. Select every matching case in the finite Tests catalogs by
   default. An unknown ISA is a visible selection blocker, not a guessed
   successful qualification.
5. Build a simulator execution target from the qualified wrapper and checked
   Controller/Communication capabilities. Preflight every selected package
   for reset, memory, loading and completion. Run those whose target facts
   are established; retain a case-level blocked record for each remaining
   test. Perf ASIC/FPGA stages use their own selected target profiles and
   report missing tools or assets separately. A physical board is an
   additional tier when one is connected.
6. Save all attempts, logs, selected and blocked cases, source/config/tool
   identities, and a diagnosis of the first failing boundary. Register the
   branch for future push-triggered runs with this config unchanged.

The public URL command now composes Discover, Wrapper, Tests selection,
one reviewed Controller/Communication simulation target and supported host
Perf targets. I1 is closed for the exact PicoRV32 Wishbone target. I0 retains
the multi-top identity gap; I3 is the next execution gate. Inspector is
explicitly deferred, and the remaining operational gates are listed above.

## Core update workflow

1. Register a core URL, tracked branch and the config version admitted by the
   first run. Use the full ISA-matching test catalog and the automatically
   constructed target by default. Record the branch tip's full SHA as
   `observed_commit`.
2. On an upstream push, advance `observed_commit` and enqueue that branch-tip
   SHA. Use a webhook where available and scheduled reconciliation as a
   fallback; deduplicate by core and SHA. Reconciliation must enumerate newly
   reachable commits since the last observation so a fast series of pushes
   is not silently collapsed into the newest tip. A force push or missing
   commit is an explicit source-history diagnostic.
3. Materialize that exact SHA in an isolated workspace. Reuse the previous
   admitted config bytes. Resolve selected source files and tool inputs; do
   not replace them from a fresh heuristic search during this run.
4. Run bounded stages through the dependency graph: source preparation and
   Discover frontend; complete applicable Wrapper validation; selection and
   preflight of all ISA-matching test packages; RTL execution; optional Perf
   ASIC/FPGA and device tiers.
   Independent jobs may overlap in parallel mode. Stages without required
   tools or target capabilities report `unsupported` or `blocked`, rather
   than a fabricated pass.
5. Publish stage receipts and an aggregate result for this core commit and
   config version. A new failure is classified first by failing boundary:
   source/config, Wrapper/bus, tool/environment, target memory/loading,
   test/ISA assumption or observed core behavior. That classification is a
   diagnosis starting point, not an automatic claim that the core is wrong.
6. Update `tested_commit` after a completed run and
   `last_qualified_commit` only after the selected checks pass. Keep the
   failed run and prior successful result. Any config change is reviewed and
   rerun as a separate version against the same SHA before adoption.

The registry advances its observed commit on every detected upstream push.
When the registry is stored in Git, the updater opens a small, auditable
commit/PR with the new SHA and run link; an operational database may serve
the same role if its history is retained. Run evidence belongs in an artifact
store or results database so frequent upstream pushes do not add bulky logs
to the source repository.

## Completion rule

I1 and I2 establish the first complete, comparable URL-to-simulation run.
I3 makes the selected specialist outputs and component pins suitable for a
reviewed repository handoff. I4 supplies the moving-core and parallel service
promised by ProcessorCI. I5 completes the coordination and cleanup layer.
An individual target's synthesis or DUT test failure is an honest completed
attempt when its inputs and logs are retained; it is not evidence that the
whole workflow is qualified. Host-absent boards, unsupported target profiles
and deferred Inspector work retain explicit scope labels.

## Source references

- [RV-Bench job](../../RV-Bench/src/rv_bench/core/job.py), [runner](../../RV-Bench/src/rv_bench/core/runner.py), [executors](../../RV-Bench/src/rv_bench/core/executor.py), [scratch paths](../../RV-Bench/src/rv_bench/core/paths.py), [board lock](../../RV-Bench/src/rv_bench/core/board_lock.py), [run record](../../RV-Bench/src/rv_bench/core/runrecord.py)
- [Discover configuration](../../processor_ci_discover/docs/configuration.md), [shared effective-job resolver](../components/infrastructure/src/processor_ci_configuration_contracts/job.py)
- [Wrapper workflow](../../processor_ci_wrapper/docs/how-it-works.md), [Perf architecture](../../processor_ci_perf/docs/architecture.md)
- [Tests package contract](../../processor_ci_tests/riscv_test_runner/core/package.py), [Controller RTL](../../processor_ci_controller/rtl/controller.sv), [Communication API](../../processor_ci_communication/core/serial.py)
