# I2 public workflow binding checkpoint

Date: 2026-12-23. The URL workflow binds the target's stable
`identity_digest` to the run and retains the full target-fact `digest` for
receipt integrity. It binds one deterministic package digest per selected
case ID from the case family, selected asset hashes, seed, oracle hash and
requirements hash. Duplicate case IDs fail before binding. Execution status
and run-local artifact paths do not enter these package digests.

The run summary records each selected case's status, reasons and first
diagnostic. A failed executed case also has its first diagnostic in the
`tests_case` attempt beside retained logs. Perf plans and execution attempts
carry both stage and target ID, and the summary keys target outcomes as
`stage:target_id`; two FPGA boards in one stage remain distinct.

The focused public update test drives four exact source revisions through
the URL orchestration boundary using bounded adapter doubles. Its second run
passes one selected case and both required Perf stages, so it is the prior
qualified result. The later runs fail the selected case. After the fourth
terminal run, raw logs for the latest three tested commits remain readable,
including the prior qualified and newest failed runs, while the oldest run is
compact. The registry retains the second revision as the last qualified one.
This test checks orchestration and retention, not HDL behavior; the I1
PicoRV32 and VexRiscv checkpoints carry the real simulator evidence.
