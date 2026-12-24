# I3 specialist results and release pins

Date: 2026-12-23. The first two frozen I3 checks are complete for the selected
URL workflow. The [FPGA measurement checkpoint](i3-fpga-normalization-checkpoint.md)
and Perf's `docs/asic-url-vex-memory-review.md` retain the detailed evidence.

## FPGA measurements

The two saved VexRiscv native Perf jobs still retain their independent CSV
reports and SHA-checked receipts. ProcessorCI now parses a successful selected
report into a typed measurement, with source, stage config, target, profile,
job, plan and report identities. ECP5 reports 79.69 MHz and 29 resource rows;
Vivado reports 105.90 MHz, eight resource rows and two vectorless power values.
These are report measurements; board timing is not qualified. An unknown report
format stays partial, and changed selected report bytes or units fail closed.
The final URL summary exposes the typed measurement for each measured target.

## VexRiscv ASIC diagnosis

The original ASAP7 job `731a1062707860334ebb2ab0a5a59577e6bb51d7bbf232b42bef501a1bddc3a4`
remains failed. Perf now classifies its actual ORFS stop as
`memory_size_limit`: eight inferred arrays total 71,168 bits while the native
job used `SYNTH_MEMORY_MAX_BITS=4096`. The source-pinned reviewed candidate
changes only that ORFS limit to 131,072 bits in a separate catalog. One fresh
`make -j1 synth` replay passed, produced 421,303 mapped cells, and reported
zero structural check problems. This establishes a bounded synthesis repair;
it does not qualify an ASIC physical result or change ProcessorCI's aggregate
failure rule. The original job and raw logs remain intact.

## Component promotion

Tests `main` is the exact selected commit
`e03aa577e36dfb1b441f32a608553561eeff8e84`, so ProcessorCI's Tests
gitlink and Pico package pins did not change. Its 47 ACT4 and two riscv-dv
catalog entries validated, both CLI entrypoints worked, and four focused
package/serial tests passed. Two fresh-checkout listing tests require the
generated build packages that CI constructs before running them.

Perf `main` is `45142af04b98d720dc9944995c852a756a747a3e`, a reviewed
fast-forward of the selected branch plus the bounded Vex memory diagnosis.
ProcessorCI pins that exact commit. Perf's two directly implicated repair
suites passed 21 tests. After both main pins, ProcessorCI's `tests/` suite
passed 47 tests and 13 subtests; saved ECP5 and Vivado receipts independently
replayed as typed measurements.

The new Perf main pin also planned all three VexRiscv host targets through
Perf's public planner from the retained neutral config and checked source:
ECP5, Vivado and ASAP7 each returned `planned` under the new component
revision. This planning check launched no synthesis or simulator process.

The user confirmed on 2026-12-23 that Inspector remains deferred for I3's
current integration scope. The public workflow labels its selected ISA as a
source-backed assumption and records Inspector as deferred; neither is a
checked ISA or DUT behavior claim. The fourth frozen I3 check remains open
for a later component update. I3's current integration scope is closed.
