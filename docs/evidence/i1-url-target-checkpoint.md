# I1 URL target checkpoint

Date: 2026-12-23. I1 is closed for one reviewed PicoRV32 Wishbone target and
the unchanged `RV32I/basic/000-addi` Tests package. This is an executable
target qualification, not a checked ISA determination or a Perf qualification.

## Public command and selected identities

```text
python -m processorci.cli --state-root /tmp/processorci-url-pico-i1-final/state add https://github.com/YosysHQ/picorv32.git --top picorv32_wb
```

The command retained run `841f89bcc0f14e7c9d3f0dc5baf3161a`, with receipt
SHA-256 `01736b161bc859937b621f4701a1b87060cccae1ae2f27a3ad40fe9f58853aaf`.
The source revision is `ef203c2b0a3fb793280f5114941416c425c5b461`;
Discover published config SHA-256
`557596f21da4f1fb7488a59e0564b138457ed2e415ade09cead8bcee7b8920ae`.
Wrapper revision `f25f4c46b315caba33afc8d761f1b509ed696d22` accepted this
exact Discover config through its pinned directed oracle, with the same
generated candidate SHA-256
`ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7`.
Controller, Communication and Tests revisions and their selected source hashes
are retained in the target receipt and [Pico target checkpoint](i1-pico-target-investigation.md).

The default URL command selected the alternative `picorv32` top and was
correctly blocked at Wrapper bus detection. The explicit reviewed
`picorv32_wb` top is the qualified target; both top possibilities are retained
in the Discover report. Automatic supported-top selection remains separate
work.

## Package and target result

The version 1 target-fact receipt is `ready`, with ten attributed facts, no
unresolved fact and digest
`75afba67c33d1c487ac8b037aac095a3b1b053db21289565d3aef69d3676d909`.
It pins the qualified Wrapper plus exact Controller, Communication, core and
materialized harness bytes. Conflict and nonverified facts block dependent
cases in preflight.

Preflight evaluated all 109 ISA-matching entries in the pinned Tests catalog:
one basic case was runnable and passed, 42 other basic cases, 27 advanced
source cases and 39 ACT4 packages were blocked with case-specific reasons.
No riscv-dv package matched the selected finite `rv32i` assumption. The
deliberately unmet `act4/I-add-00` requirement reported
`reset_pc:entry_mismatch` first and also retained its sparse-loading,
memory-map and completion mismatches. The complete selected input bytes,
including blocked cases, are retained in `selected-assets.tar` (195 entries,
SHA-256 `d9463136359b31f31e20917a7af08f74b8b1e257b9e87fc5e18f82af885b3947`).

The selected case compiled and ran the unchanged generated Wrapper with the
PicoRV32 core, Controller and Communication UART modules. The public serial
path observed the first instruction at address zero, one Wishbone result
write of `5` to `0x3c`, Controller completion word `0x45`, and serial readback
`5`. The case receipt retains compile/run argv, logs, resource records and
the exact testbench, header, image, candidate and profile bytes. The case
stage passed. The full URL run is **blocked** because no host Perf target was
selected for this PicoRV32 config; that later-stage result did not suppress
the passing case or the 108 blocked-case decisions.

The target evidence uses run-local artifact paths, so an identical target in
a different run currently gets a different target receipt digest. I2 must
separate stable target identity from run-local evidence locations before
cross-revision comparison. The current source-backed `rv32i` selection remains
an assumption until Inspector supplies a checked ISA handoff.
