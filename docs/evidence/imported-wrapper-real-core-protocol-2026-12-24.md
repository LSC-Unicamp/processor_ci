# Imported Wrapper checks on additional selected real cores

The archived RV-Bench correction-5 configs and imported Wrapper HDL were
checked against three distinct selected real cores. The repeatable check is
`python -m pytest -q tests/test_imported_real_core_wishbone.py` from this
repository. It passed four cases on 2026-12-24 with GHDL 6.0.0 and Verilator
5.054. The test pins each config and Wrapper SHA-256, the selected source
checkout HEAD, and requires the selected source files to be clean. Both
language frontends first compile the imported Wrapper with the full selected
real-core source list and elaborate its `processorci_top`.

| Selected config | Real core checkout HEAD | Imported Wrapper SHA-256 | Result |
| --- | --- | --- | --- |
| leaf | `6ecd2ee4e26aa7f1dcc3e02b8e260bfb67033da9` | `c90c384b44f24643aefa50f3ef0f51e0d1dd15d183c0f0e29ea64693aed80b24` | GHDL bus replay and exact RV32I program oracle passed |
| potato | `404e6bb26f38931d6c6982ba4631dc7724f15409` | `7fe119bd3c94409fa669b9220b56e56e6c6ed3c9a4bc12b35930a2662f9f249b` | GHDL bus replay and exact RV32I program oracle passed |
| Grande-Risco-5_complete | `81a6084117741fd99558be7c4d5be4d24692194d` | `07743abca48611b555469845b9291ef12516683752c199a5d089a5ed9c715442` | Verilator full-word bus replay passed; program bus-event prefix passed, runner still signature-only |
| Grande-Risco-5_max | same checked real core | `9d2f042794f21067c5c7e31cdf00993ccdc87bb40342b226ef00d900ef66f698` | Verilator full-word bus replay passed; program bus-event prefix passed, runner still signature-only |

The behavioral replay uses the existing Wrapper Wishbone stimulus and sink.
The core is substituted with that stimulus using its exact source entity or
module declaration and source-backed port names. Leaf and potato completed
one masked write and one read with two held requests and two delayed ACKs.
Grande Risco has no byte-select core port, and both imported bundles drive
`core_sel = 4'b1111`; their replay therefore uses one full-word write and
one read with the same request and ACK counts. The fixture source hashes are
`6adaba4ae6e0e6d0f52e76a49942f374732dc1458451d675c688a1d44c71578d`
and `5052ffaa9b28ab3cb3dddc5827105d8d0d5b6a559833865db69ee9eff8801faf`
for VHDL, and `8df2df3738d8b4e193129a59c16e625d7528b15b1bde60e343bb4a7826f80f5a`
and `c4ebd7278b82ba5abb590b363fcaa933a6c36ad9f43e8df908a1991b8b002cd3`
for SystemVerilog.

The same four imported wrappers were subsequently checked with the pinned
`wrapper_directed_load_store.json` RV32I program (SHA-256
`aac3831c11ff687cc973fa5e922e56a25def014d213f209366c9bacbce7692ab`).
Leaf and potato passed an exact ordered fetch, data read, data store and
completion-write oracle with independent VHDL ACK observations. Grande Risco
complete and max reached the same ordered bus-event prefix and one completion
write; their existing SV runner still labels the run signature-only, so those
two results are diagnostic and not a full directed qualification. The original
replay remains bus-protocol evidence using a substituted stimulus. These
program results are for the named checked checkouts only and do not establish
general ISA behavior or full bus compliance.
The current Wrapper MCP exact-binding route also does not yet admit these
historical noncanonical port names and source options, so this evidence is
separate from a successful end-to-end URL workflow qualification. The
archive's `potato/bundle.json` still says `validated: false`; this narrower
new result does not rewrite its historical status.

On 2026-12-25 the unchanged program segments moved to
`components/wrapper/core/workloads/rv32i_load_store_completion.json`. Its new
SHA-256 is `65ecf5fb57ed09f6ac45b8036e454445cac70fbcd46fc9318deea76e43fb4168`
because the assembly path in the package changed. The original receipt above
retains the bytes and path used for that run.

An additional compile-only audit analyzed and elaborated ORCA's selected
VHDL source set with its imported Wrapper, and Verilator analyzed both Grande
Risco selected configs with their wrappers. ORCA's imported Wrapper exposes
instruction and data request paths with substantial extra signals, so the
single Wishbone replay above does not qualify its behavior. No ORCA
qualification status changed.
