# I1 direct RTL target checkpoint (2026-12-23)

The bounded VexRiscv target is `controller_memory_direct_monitor`. It uses the
qualified public Wrapper candidate, its unchanged endpoint support module,
the generated core, Controller's `Memory` module, and the committed Tests
`RV32I/basic/000-addi` word image and reference. It does **not** use the
Controller Interpreter or Communication UART. It is one direct simulator
profile, not an ACT4/riscv-dv or serial target.

## Exact selected inputs

| Input | Pin |
| --- | --- |
| Vex source revision | `baf7dc82f855eddaf5b0a20a6802c526f127e38a` |
| generated `VexRiscv.v` | `23a5b77354176ac1a0e55cb2062304566a8bcf617c07d48f6fb4d209ed5a21b5` |
| Wrapper revision | `418d772d13147cdb8ac28eb300db12a8a8dfcbeb` |
| retained qualified candidate | `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22` |
| Wrapper Wishbone endpoint | `345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5` |
| Controller revision / `rtl/memory.sv` | `e9a53aa55e4d00678d40b27f58345426510bf967` / `b325180098f418901ecb7f2b851d7fc92b090786392dfd6e7a9f66b7531accbc` |
| Communication revision | `ba3f163a9d1c30888f2fa508c44b3cf3b6b234fd` (not exercised) |
| Tests revision | `e03aa577e36dfb1b441f32a608553561eeff8e84` |
| Tests `000-addi.hex` / reference | `1728bb265474fd75d29061ef71f8f22573b7f624e1200f9d44cbc7024200d463` / `9294ef4a2f92785dd933c51b99f2aabd0f8da54a2536349b46c708039eff4c9b` |
| testbench | `1cf757e980be10777490c1529c3cdaeb9ba2ca6a24be0289cd334bf3f612f536` |

The core's reset PC source sets `0x80000000`. The basic catalog image is
address-zero word hex; this profile loads its unchanged words through
Controller `Memory` at the Vex instruction reset base. `Memory` indexes the
low address bits, so the instruction bank maps `0x80000000` to word zero.
A second 4 KiB `Memory` instance receives the data requests. This exact
package writes its result to data address `0x3c`; the monitor requires full
byte select and the reference value `5`. No other case is admitted by this
relocation rule.

The first compile stopped before elaboration because the local source list
omitted the unchanged Wrapper endpoint. After adding that source, the isolated
Verilator `-j 1` compile and short run passed. The implemented
`probe_vex_basic_target` API then independently compiled and ran the same
testbench bytes in a fresh root. Its retained report is
`/tmp/processorci-i1-vex-api/report.json` (SHA-256
`2c0f58c6e55b3f3576619ae8dd7ff5bb1d43a9e23bdbffd34ffdf37bfc20083c`);
the saved stdout is SHA-256
`8c9e2c661c73aba40c77c3828b6ed65601e8345431a65a24b8dbabba50671b89`.
It reports `PROCESSORCI_BASIC_PASS addr=0000003c data=00000005 cycle=170`.
The API compile took 9.569 seconds; the manual corrected compile measured
398,684 KiB peak process RSS and 1,490,756 scratch bytes. Both compiles
used separate isolated roots. The runner records exact argv and log hashes.

`materialize_vex_basic_harness` writes the fixed source-backed target before
package preflight. `vex_basic_fact_claims` attributes its ten direct-target
facts to the generated core, Controller Memory source and the materialized
testbench/profile. The independent target-fact builder accepted these exact
pins with digest
`769b54da109606b1b8f99dcc02ba40c36d6f5a340d8b88df35b5fc4c735d76e3`.
The public workflow must retain separate blocked reasons for all packages
outside this single case. In particular, the ACT4 packages require much
more than the two 4 KiB banks, and a Controller Interpreter/UART execution
target still needs checked loading and completion evidence.
