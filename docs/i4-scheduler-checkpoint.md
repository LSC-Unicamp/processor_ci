# I4 immutable plan and local scheduler checkpoint

Date: 2026-12-23. This slice adds a generic scheduler API for the frozen I4
dependency-plan and parallel execution checks. It does not change the existing
URL `add` command. The orchestrator can build `JobSpec` records from the
reconciliation queue's pinned core SHA, admitted config digest and component
gitlinks, then call `build_plan(jobs)` once for either execution mode.

`JobSpec` hashes the exact source SHA, config digest, component pins, stage,
target and selection digest, dependencies, argv, environment and declared
resources. `Plan.plan_id` hashes the sorted DAG and rejects missing or cyclic
dependencies. Neither mode nor attempt number enters the job identity. The
plan is retained at `state/plans/<plan_id>.json` and checked on reuse.

`run_plan(plan, state_root, mode="serial" | "parallel", max_jobs=...,
cpu_budget=..., memory_budget_bytes=..., scratch_budget_bytes=...)` runs the
same plan with a host memory/scratch probe. Parallel admission rotates across
cores and starts only ready jobs that fit the CPU, memory, scratch and named
exclusive-resource budgets. Children have separate process groups, CPU
affinity, a virtual-address-space cap, worker thread environment, a timeout,
an isolated work directory and separate stdout/stderr logs. The worker writes
an atomic receipt. The parent retains a fallback `interrupted` or `crashed`
receipt if the child leaves none, and blocks only failed dependents. A later
run creates a new attempt directory and never overwrites prior logs. A
state-root scheduler lock prevents two coordinators racing recovery.

Focused local subprocess checks passed (`python -m pytest -q
tests/test_scheduler.py`: nine tests): two independent cores overlapped while
a dependent job waited, serial mode kept the same job IDs and outcomes,
exclusive resources serialized matching jobs, CPU affinity and static/live
budgets held, a failed job left an independent job intact, a killed worker
became an interrupted receipt and passed on a new attempt, an abandoned
attempt was recovered without replacing its partial log, fair core admission
prevented a second same-core launch from preempting another ready core, and
the worker enforced its scratch cap. Syntax and diff checks passed.

The service accepts already prepared commands; it does not yet connect a
reconciliation queue item to the exact-SHA URL runner or expose CLI queue,
plan and run commands. The parent integration lane owns that binding and the
local headless CI entrypoint. Virtual-address-space limits can be more
restrictive than RSS for tools that reserve sparse memory, so selected jobs
must declare a suitable limit. Actual board/license names must be supplied by
the target planner. No HDL or physical tool run was used for this checkpoint.
