# RPU buffered Wishbone candidate — 2026-12-29

The correction-5 RPU bundle and the first single-top candidate remain
unchanged. The first candidate's public attempt at
`/tmp/m4-rpu-single-top-20261229/attempt.json` has SHA-256
`9942a8c0c6e4570a090f7857adbb2fa7a7f73b12bab39574d00f7518f31974f5`.
It compiled and its baseline GHDL run accepted the ordered load, store, and
completion responses. The delayed run failed at 55 ns with `External Wishbone
request changed before ACK`, before an accepted-response report could be
recorded. The Wrapper step JSON SHA-256 is
`0709b03160d290ca274fbe4defd4211dd7a44444dee430dfe59dba5514e49923`.

The selected RPU source HEAD is
`200284e361c667f21fb571809050ba4e0343d7ce`. Its `mem_controller.vhd`
SHA-256 is `48f084d0bed91252f70727223f74474b127267c60efb8569233d7153d2b368a9`;
it raises `MEM_O_cmd` for one core clock, drops it in the read wait state,
and uses `MEM_I_ready` to admit a new command. Its `core.vhd` SHA-256 is
`f967da6c29d8649be589509ae02b89d2858dc4a86c64190ad2bc0c8f3e1e9299`.
The first candidate directly connected that one-clock `MEM_O_cmd` to external
`core_cyc`, so request withdrawal before a delayed ACK follows from source.

The separate, unqualified `wrappers/candidates/2026-12-29/RPU-hold-ack-v2`
candidate has HDL SHA-256
`bf3de6ce159df2b80368e4236aa74327452b7438b291567a1aff717c465cbd84`
and metadata SHA-256
`c75a6b3a39cf6249b62167f2697c07baa731ce6606272bafdf37bb2dc1adb588`.
It captures the core's command, write flag, address, and data in one pending
slot. External `cyc/stb` and those fields remain driven by the slot through
ACK. `MEM_I_ready` drops while the slot is occupied; accepted read data and
its completion pulse return to the core after ACK. The selected default
response path adds one register cycle; `PIPELINED_WISHBONE=true` retains an
additional response pipeline cycle. The existing full-word `core_sel` is
unchanged and needs separate byte-operation qualification.

Source-only Wrapper bundle and port-role checks selected exactly one
`processorci_top` VHDL file and `single_shared` backing. Structural checks
found one pending driver for both external request signals, an ACK-controlled
release, and a ready connection. No GHDL analysis, elaboration, simulation,
behavioral qualification, or gate change was performed. A fresh public
baseline and delayed-response run must decide whether the buffered timing
also satisfies RPU's read/write state sequencing; this candidate must not be
promoted on its source review alone.
