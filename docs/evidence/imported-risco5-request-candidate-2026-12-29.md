# Risco-5 imported request-control candidate — 2026-12-29

This is a **source-backed, unqualified** versioned candidate for the fixed-30
Wrapper intake. It does not replace the correction-5 wrapper or change the
Inspector cohort, frozen checks, or GPR golden cases.

The selected Risco-5 checkout is at
`12a570c7124f5f78f2c9513248f8e6bd85137068`. Its
`src/core/control_unit.v` SHA-256 is
`3dfaf72f866986f66ce2b755888c56e9c6001aeb458b3745718196191271d8aa`.
The source asserts `memory_read` in `FETCH`, `VALIDATE_FETCH`, and `MEMREAD`,
and `memory_write` in `MEMWRITE`. A store response transitions directly to
`FETCH`; therefore a new fetch may follow without a low interval on the
combined request signal.

The imported correction-5 wrapper SHA-256 is
`7d803bf2c61b8617d5d0eded0ba1343de34dbd8d62cea1782349ba90387869f8`.
It leaves `Core.memory_read` unconnected and drives external Wishbone CYC/STB
high constantly. The retained public attempt
`/tmp/m4-imported-wrapper-30-qualified-candidates-20261229/10-Risco-5/attempt.json`
has SHA-256
`ca03c92560fd23567cec34ce5a7dba6a17b494523bc67907e4727b276c03af4a`.
Its baseline reached the 0x100 read, 0x104 write, and 0x3c completion, but
the delayed-response run did not find the completion signature within 4000
cycles. This does not yet prove which delayed transition fails.

The new `wrappers/candidates/2026-12-29/Risco-5` bundle connects
`memory_read`, drives CYC/STB only for an unserved read or write request, and
holds read data after ACK for `VALIDATE_FETCH`. It retires a request at ACK,
then rearms after request deassertion or a changed operation/address. The
candidate HDL SHA-256 is
`e2e018dac490825e6dd47b67182b8059472a933f89eb9714067cdcf839a2afb1`;
the exact three-file imported bundle digest is
`a45d42d5af8a3a19dfa49986e597b484a8fcd7edd2542bdad88de55972462647`.
Its `validated` field remains false. The core's state machine appears to
hold address and write payload while waiting for `memory_response`, but this
candidate has no runtime request-stability or response proof.

The next check is one separately authorized public imported-wrapper run on
this exact bundle with both baseline and delayed workloads and retained first
mismatch. It must not inherit qualification from the original wrapper or the
earlier temporary candidate.

## Separate Grande-Risco-5 blocker

The selected checkout is at `81a6084117741fd99558be7c4d5be4d24692194d`.
Its `rtl/core/core.sv` SHA-256 is
`671f75ef2d688b68dc63c84c193fbddb9ad33f26d2ba0c02a709dd0546d79a81`.
The correction-5 wrapper SHA-256 is
`deec97b6393e9414ba4cae93b3f292d1608e52530d67f3d59e4ea7fd1bd4c215`.
It wires `instr_req_o` to CORE CYC and holds CORE STB high, but leaves
`data_mem_rd_o` unconnected while driving DATA STB/CYC only from writes.
The retained public attempt
`/tmp/m4-imported-wrapper-30-qualified-candidates-20261229/05-Grande-Risco-5/attempt.json`
has SHA-256
`712f1064d6cc62a137e9dcc1301319ba086a213627f83ddbd054f1415faf7716`.
Its baseline produced **zero** BUS or accepted events through 4000 cycles.
The pinned `rtl/core/IFID.sv` SHA-256 is
`72c379536f6ddbde8be17ca90d6925a963855a58e2bd50f6b7934d36c542ba0f`;
it assigns `instruction_request_o <= 1'b1` on clock edges,
so the source alone cannot explain the observed absence of instruction traffic.
The missing DATA read binding is a separate concrete defect, but repairing it
cannot explain zero instruction requests. A bounded early clock/reset/CORE
CYC/STB trace is needed before a versioned Grande candidate is justified.
