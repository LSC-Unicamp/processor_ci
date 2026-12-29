# AdamRiscv and RPU imported-wrapper boundaries — 2026-12-29

These findings use the fixed 30-core receipts in
`/tmp/m4-imported-wrapper-30-qualified-candidates-20261229`, produced with
Wrapper `753eb11aa60ac6963f876e6fced9235afc6b14a5`.

## AdamRiscv

The attempt receipt SHA-256 is
`b6c50cf604545bf74012cf3885e8188617c0f1146bacc93cc67fcdccd2a399a3`.
Its selected core HEAD is `8bcbb59e043389c3679ed03fade410bc8ef75e3d`;
`adam_riscv.v` has SHA-256
`a7f154cc14a34f84788a3f6ca2e63d429790aa8966132df4e359736169e77baa`.
The imported wrapper SHA-256 is
`934b58770cd459b2e4685d9bd9f8115aa082e54cc0d0475ca73a1cc007559b11`,
and the selected neutral config SHA-256 is
`0c3ebe9e7ea159d728ea38ba24ec25ae2b62dd42627770770c206b6ac1e4d71e`.

The baseline simulation compiled and accepted the ordered three external
DATA events, including one completion. The delayed run finished with a
signature marker but zero accepted external bus events, so the delayed
protocol workload failed. The checked `adam_riscv` module exposes only
`sys_clk`, `sys_rstn`, and `led`; it has no external request/ready or ACK
ports. The imported wrapper reads hierarchical internal memory-stage signals,
drives both external WB ports from `en_mem`, and separately initializes the
core's internal instruction and data RAM arrays. External delayed ACK does
not stall those internal memory operations. This is a wrapper/core interface
limitation, not a public setup or accepted-event parser failure. A repaired
candidate requires a reviewed memory-stage interlock or replacement of the
internal memory path before the external delayed-response profile can qualify.

## RPU

The attempt receipt SHA-256 is
`f25a1650291c6c6b390918bd452069b592950d0fd8f1bd4448a5b4978c05b9cd`.
Its first Wrapper error is `imported wrapper bundle needs one processorci_top
source`, before compilation. The correction-5 RPU bundle contains two VHDL
files declaring `entity processorci_top`: `RPU.vhd` (SHA-256
`a9aa8446ffd99ea30a4c009f521322fe459f21a7f3e54eee88c2f32e9220a9ac`)
and `RPU_wrapper.vhd` (SHA-256
`fe7aa8a139d76c174154d8230a93c63d01ebe3bca0d9ea8a91ea6664ab675da5`).
Rejecting ambiguous entry files is the correct public setup behavior.

The separate candidate
`wrappers/candidates/2026-12-29/RPU-single-top` copies `RPU.vhd` byte for
byte and has a `bundle.json` with `validated=false` (SHA-256
`8443806b6d4366cae0e7f99b8bdd7201d71b2383387045883f3bf44b96ab849f`).
The copied original retains three existing trailing-whitespace lines; the
review checks its byte identity rather than editing the pinned HDL.
`RPU.vhd` is the main named single-bus top; its `core` declaration references
the checked `constants` package and has no DATA port set. The other top has
optional DATA ports whose default outputs are zero, so selecting it as a
mandatory dual request path would misstate the active topology. The checked
RPU source HEAD is `200284e361c667f21fb571809050ba4e0343d7ce`;
`core.vhd` SHA-256 is
`f967da6c29d8649be589509ae02b89d2858dc4a86c64190ad2bc0c8f3e1e9299`,
and the neutral config SHA-256 is
`2ba36eb34d28ae2559d8be2507f743d8a72dc8a518be4ea6177165b0f75d68a0`.

Source-only Wrapper `_bundle_files` selected exactly `RPU.vhd`, the checked
role projection selected `single_shared`, and `inspect_project` admitted
11 source files as project
`ffc1c33f413d80b01089882384e7f2c12b48c9deba1fb5b9d96b8aead0072cf5`.
No GHDL analysis, elaboration, simulation, behavioral workload, or wrapper
qualification was run. The original correction-5 bundle remains untouched.
