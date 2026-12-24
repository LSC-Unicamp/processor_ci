# I4 moving-core and parallel execution checkpoint

Date: 2026-12-24. The three frozen I4 checks in
`orchestrator-refactor-gap-analysis.md` are complete for the local
orchestrator service. Inspector's checked ISA handoff remains deferred under
the I3 scope decision.

## Integrated path

`processorci reconcile CORE --push` and `processorci reconcile` resolve the
tracked remote branch, queue every newly reachable SHA in order, and keep
the admitted config and component pins unchanged. The second form is the
scheduled fallback entrypoint; deployment supplies the push notification and
timer. Force pushes and missing ancestry produce durable diagnostics. Queue
claims, attempts, terminal receipts, interruption, and retry are retained.

`processorci plan-queue` derives one content-addressed DAG from all queued
revisions. Each exact-SHA URL job has a dependent retained-receipt check. A
job pins its config digest, component gitlinks, ProcessorCI revision, URL,
branch, resource request and command. `processorci run-queue --mode serial`
and `--mode parallel` execute the same job IDs. The scheduler uses separate
worker processes and build roots, CPU affinity, declared memory and scratch
budgets, timeouts, and named exclusive resources. Its worker records stdout,
stderr and atomic attempt receipts. The queued URL job puts its disposable
build output inside the scheduler-assigned scratch root; selected evidence is
copied into the durable run store. `processorci recover-queue` requeues an
orphan claim only after the local scheduler lock is free; neither it nor
`retry-queued` overwrites an earlier attempt.

The default queued URL resource request is 24 GiB memory and 12 GiB scratch,
covering the current Perf ASIC container's 20 GiB memory cap and 10 GiB
temporary volume plus host-side headroom. Smaller reviewed jobs may request
less through the plan API. The 12 GiB / 4 GiB gate below applied to the
separate direct URL rerun, not to simultaneous queued URL jobs.

The headless contract entrypoint `python scripts/check_orchestrator_contracts.py`
passed **30 tests and 13 subtests**. These include a real local Git remote
with two rapid commits, deduplication, force-push and missing-history
controls; two independent process jobs overlapping while a dependent job
waits; the same job IDs and outcomes in serial mode; CPU, memory, scratch and
exclusive-resource controls; interruption and retry. The complete top-level
ProcessorCI suite passed **63 tests and 13 subtests**. These are scoped
orchestration checks, not new core protocol tests.

## Full URL rerun

The resource watcher observed **15,986,084 KiB MemAvailable** and more than
4 GiB free in `/tmp` after the 12 GiB / 4 GiB launch gate. We then ran the
full URL command for `https://github.com/spinalhdl/VexRiscv.git` using the
retained state at `/tmp/processorci-url-vex-integration3/state`. Its exact
source SHA was `baf7dc82f855eddaf5b0a20a6802c526f127e38a`, admitted
config SHA-256 was
`606bd738dfdf43c11a5b94308085596cbc5e88626089d1de6a1e8c96a7627a0b`,
and run ID was `250c7bd5250946748beff8b3bbdbef15`. The run took 2:57.95
wall time; its raw stage logs, artifacts, component pins, target facts and
package digests remain in that run directory.

Discover passed; Wrapper was fully qualified and passed behavioral
validation; one selected directed case passed; 130 cases remained blocked
under the current test/target selection and Inspector deferment. ECP5 and
Vivado FPGA metrics each produced a measured, retained report. The ASAP7
ASIC job reached cell mapping and failed at the selected profile's
`SYNTH_MEMORY_MAX_BITS=4096` limit. Its stage receipt reports 71,168 total
inferred memory bits and a 32,768-bit largest instance. The overall URL run
therefore has status `failed`, with a first-stage ASIC diagnostic and no
misclassification as a scheduler crash. This target profile needs a
separate reviewed Perf qualification; I4 does not silently change it.

The earlier retained run `7dd68e2eb80d46b4802272c1a133f301` compares
as `non_equivalent` because component pins, target digest and package
selection differ. Both raw log sets remain available. No instruction
regression claim is made from that comparison.

## Limits

The local service provides push and scheduled reconciliation entrypoints;
hosting the webhook and timer belongs to deployment. A queued revision whose
older component pins are not materialized blocks safely until those exact
pins are checked out. Current queued execution schedules one complete URL
workflow per core SHA, so different core jobs overlap while each core's
selected Perf targets run serially inside that URL job. A future finer DAG
can expose independent target branches without changing the queue or
scheduler identities. Hosted CI and physical board execution are not part of
the local I4 check.
