# Two imported dual-wrapper completion failures — 2026-12-29

This is a source-only review of the fixed 30-core public validation receipts at
`/tmp/m4-imported-wrapper-30-qualified-candidates-20261229`. Both runs used
Wrapper `753eb11aa60ac6963f876e6fced9235afc6b14a5` and its unchanged
RV32I load/store/completion workload. Neither imported wrapper is qualified.

| Core | Pinned input | Baseline accepted DATA events | Delayed result |
| --- | --- | --- | --- |
| Fede997_RISCV-PROCESSOR | attempt SHA-256 `f9dbbb98591a985bd67720b8132306a1c7051ad704dd13d93052e6d78b29a3fc`; core HEAD `4a27436dc7b35ceb8c6b7b73bc162a883cafd784`; wrapper SHA-256 `b52d953f8d476062a691b578d0f458da5fd586ec06d1a8ab8ccea77644923b51`; neutral SHA-256 `ee480f4b432a09141a5389dbdbb49fb97833787c804db0c79da25d5a6eb51bca` | 93 total: 29 reads `0x100=5`, 29 writes `0x104=5`, and 29 completion writes `0x3c=5`, plus six other events. First completion at cycle 192, then every two cycles through 248. | No accepted external events. |
| RISCVPipelinedProcessor | attempt SHA-256 `4a04f22cfbcc225c2a69f199fa1fa38c206489a143f6c85003435e3bab9afea3`; core HEAD `19f2d165ebc325b386088c20e5f9d248d734633e`; wrapper SHA-256 `fcb97b82f91d47a6c42c7183db58f9394f40542ab5f135e579f224472f222faa`; neutral SHA-256 `2330e19381e328a22e63531bbbafcd14a586d29c84033353b7d78ef185f7fc7f` | 990 total: read `0x100=5` at cycle 2016, write `0x104=5` at 2018, then 988 completion writes `0x3c=5` from 2020 through 3998. | No completion signature by cycle 4000. |

The workload image contains a single store to `0x3c` followed by a self-loop
at byte address `0x10`; its package SHA-256 is
`65ecf5fb57ed09f6ac45b8036e454445cac70fbcd46fc9318deea76e43fb4168`.
`_processor_events` rejects a repeated accepted completion. That is the
correct selected behavior boundary: each `ACCEPTED_EVENT` is a separate
external ACK, so counting only the first would hide repeated writes. The
baseline traces do not include full `WB_EDGE` rows, so they do not alone
distinguish repeated core operations from a stuck wrapper request.

For Fede997, checked `cpuRISCV-cpu_summation.v` SHA-256
`58ed2097327ea7c9010822db1d2c2ed9c4d73af5f5db5786188ef2914a6bab64`
declares no instruction or data ready/ACK input on `core`. The imported
wrapper drives CORE `cyc/stb=1` and DATA `cyc/stb=memread|memwrite`, directly
from combinational core outputs. It cannot hold the core at an external
delayed response, and the delayed run's zero accepted events is consistent
with that source boundary. A versioned wrapper would need an independently
reviewed request/response state machine and a way to preserve the core's
operation while waiting; no generic oracle change is justified.

For RISCVPipelinedProcessor, checked `cpu.sv` SHA-256
`e8de9227aa7f589c183b8623de31af2a74b6f6e115dd6857998a057492496415`
has instruction and data response inputs. Its checked `pc_reg.sv` SHA-256
`6fdde7cee98ffea7a694618585d08ef68cf3c179309707287bfca22badf5a619`
resets PC to `0x60`, whereas the shared image begins at `0x0`. The wrapper
forwards `data_read|data_write` as DATA `cyc/stb` without a one-transaction
state machine. The late first useful read at cycle 2016 and no delayed
signature by 4000 expose an entry-point/timeout mismatch alongside the
repeated DATA ACKs. A separate, source-pinned execution-target profile can
place the workload at the checked reset PC, then a bounded WB edge trace can
isolate whether the repeated writes are wrapper or core behavior. This note
does not alter the shared workload, oracle, imported bundles, or frozen gates.
