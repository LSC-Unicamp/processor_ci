# NEORV32 dual request-hold candidate — 2026-12-29

**Status: source-backed, unqualified.** The correction-5 imported wrapper is
unchanged (HDL SHA-256
`6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b`).
The separate candidate bundle is
`wrappers/candidates/2026-12-29/neorv32`, with HDL SHA-256
`8551053ff29653fa43b950db246f3398db4e5f7312d04dc612de147e8c21f4b5`,
exact bundle SHA-256
`4b30b6bd2bfd1c354c52b89a6959fe22f95386586ad337bde7360ccd6d4fa38f`,
and `validated=false` metadata. No source, config or golden case was changed.

The pinned NEORV32 source HEAD is
`352535060d629fe2d268020e85b7959b83774581`. Its package defines
`bus_req_t.stb` as a **single-shot** request; the instruction frontend asserts
it in `S_REQUEST`, enters `S_PENDING`, and waits there for response ACK.
The correction-5 wrapper passed the zero-wait external load/store/completion
workload but mapped each CPU request pulse directly to Wishbone STB, with CYC
constant high. The GHDL delayed responder requires CYC/STB to stay high and
cancels a pending request after withdrawal. The pinned retry
`/tmp/m4-neorv32-dual-retry-20261228/attempt.json`, SHA-256
`93cef91c65c4ee54688d1a20ef0ce5dd3225251d7bad9545562eabe7c65f254e`,
timed out waiting for the final write at 40005 ns. This is a wrapper bus
contract mismatch; merely changing the fixed testbench cutoff would not
produce the missing delayed ACK.

The candidate captures instruction and data requests independently on their
one-cycle strobes. For each bus it latches address, data, byte select and
read/write, drives CYC/STB and stable fields while pending, then captures
external response data and pulses ACK to the CPU after the Wishbone completion
edge. Reset clears both pending transactions and responses. It does not queue
multiple requests on one bus, translate AMO/error sidebands, or claim broader
NEORV32 bus coverage. Those limits must be reviewed if the selected workload
or source emits another strobe while the same bus remains pending.

The source-only check rehashed the exact neutral config, all 20 selected
source files and selected source HEAD, checked the package/frontend request
semantics, verified the original
wrapper bytes, and used Wrapper's pure bundle reader to select exactly one
VHDL `processorci_top`. Its receipt is
`/tmp/m4-neorv32-source-only-candidate-20261229.json`, SHA-256
`d99d5386d3951a7188611c1ec1bf79fa08f42e428c06b30fa1b8791ee88b2f61`.
No GHDL analysis, elaboration or simulator run was launched because the shared
HDL slot is occupied. Next is one isolated public `inspect-project` plus
`validate-imported` on this exact bundle and selected neutral job, with a
fresh compile and baseline/delayed behavior result. Do not add this candidate
to the M4 cohort until that exact public route qualifies it.
