# I2 result identity and comparison checkpoint

Date: 2026-12-23. I2 is closed for the selected URL workflow. The
[target identity](i2-target-identity-checkpoint.md) and
[public binding](i2-workflow-binding-checkpoint.md) checkpoints document the
implementation and focused controls.

## Real same-target replay

Two public `add https://github.com/YosysHQ/picorv32.git --top picorv32_wb`
runs in the same state root retained run IDs
`1cf5535c23f14800820c6dfe6d61e2e4` and
`469ebb0b875c4798800c3c13aab710db`. Both qualified the exact Wrapper,
passed the unchanged `RV32I/basic/000-addi` case through Controller/UART, and
bound 109 deterministic per-case package digests. Their comparable target
identity is the same:
`1b95947eba68c0e882413c9ed324beedc73ea5f827f1ad59e88fda91c763dedc`.
The complete target-fact receipts remain separately hashed because their
run-local evidence paths differ.

The public `compare` command reports `comparable`, with no identity mismatch,
both raw-log sets available, one `unchanged_pass` and 108
`unchanged_blocked` cases. Its case result links the two retained UART logs.
Blocked packages are not called core failures, and an outcome change alone
never asserts an ISA regression. Both aggregate URL runs remain blocked at
Perf because this host selected no compatible PicoRV32 target; their passing
case receipts remain visible.

## Cross-revision and retention controls

The result comparator requires identical config digest, comparable target
identity, component pins and every selected case digest before classifying
different core revisions. It keys Perf attempt comparisons by stage and
target ID, so two FPGA targets cannot overwrite each other. It records
new, fixed and unchanged execution failures separately from blocked or
unsupported cases, includes first diagnostics and links to both checked raw
logs when those logs are retained. A non-equivalent comparison records the
reason and available raw-log examples without claiming an ISA regression.

A focused public onboarding test uses bounded adapter doubles for four
distinct source commits: failed, fully qualified pass, failed, failed. The
second run is the prior qualified result because its selected case and both
required Perf stages pass in the test; the fourth is a failed new commit.
After the fourth terminal run, the latest three commits still have their raw
logs, including the qualified second and failed fourth. The oldest run keeps
its compact receipt while its raw files are pruned. The registry retains the
second commit as `last_qualified_commit`. This test proves the orchestration
and retention rule; it does not stand in for a physical or RTL qualification.

The current real-core target profiles are pinned to specific revisions.
Cross-revision failure classification becomes applicable when a later core
revision retains the same generated Wrapper binding and target contract.
Changed binding or target facts are explicitly non-equivalent. Full Perf
normalization and release pins remain I3 work.
