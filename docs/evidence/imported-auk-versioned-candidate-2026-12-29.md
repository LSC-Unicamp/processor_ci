# AUK-V-Aethia imported-wrapper request-hold candidate — 2026-12-29

The correction-5 bundle at
`wrappers/rvbench-v1.0-correction5-8653260/cores/AUK-V-Aethia` remains
unchanged. Its HDL SHA-256 is
`f2d91165645e25b2ba379a4f2523cad13b0b1de71298847ac3928255a43df835`.
The separate candidate is
`wrappers/candidates/2026-12-29/AUK-V-Aethia/AUK-V-Aethia.sv`, SHA-256
`a4f9d7514dc8b5517ec4b91ec7fc9dacb980072ba47eebc4970362b93c003d46`.
Its versioned `bundle.json` has SHA-256
`a1177ee96748de397c789be4affe30420b19c7dcaa1bda7a4548be03ab72f7ba`
and explicitly records `validated=false`.

The selected core checkout HEAD is
`3d54f827367b11d6d53fa45d998af3fdb5a11341`; the checked `aukv.v`,
`aukv_fetch.v` and `aukv_mem.v` source SHA-256 values are
`5964ed4b258650712344a6dd04930d748075615aab7da005813fe73b46acb4ea`,
`a14b0c436b93a31e91b735323f08553e59596821cc632a97a7ceee8afb4fccb6`
and `820760ae9f617baff8c619e595aa6c293c0d6732243b02d85361970b812bbb10`.
The selected neutral config SHA-256 is
`a808bad8172c29247fd1b11a78e75e584ad3bd6e4ddc6eceffe8827d7ecf088e`.

The prior public dual-backing retry at `/tmp/m4-auk-dual-retry-20261228`
compiled the original wrapper, but produced 1,993 accepted reads and two
DATA writes, with no completion signature. The two writes went to `0x4` and
`0x3c` carrying `0x10000093`, rather than the workload's expected read at
`0x100`, write at `0x104` and completion write `0x3c=5`. Source inspection
shows why the original can issue false transactions: both core request-enable
ports were left open while CORE and DATA `cyc/stb` were held high.

This candidate connects `o_code_mem_en` and `o_data_mem_en` to independent
request launch signals. It captures each address and DATA write/control field
and holds `cyc/stb` and those fields through the corresponding external ACK.
It presents only an accepted, registered ACK and captured response data back
to the core, breaking the direct combinational request/ACK loop. No core RTL,
image, workload or imported correction-5 bytes changed. The core's request
validity and the wrapper's delayed-response behavior remain to be established
by execution; the candidate is not promoted.

Static one-driver/port-name checks against the pinned core source passed.
A source-only Verilator 5.054 `--lint-only -j 1 -DSIMULATION` with the selected
eight RTL files, selected include directory, `--language 1800-2017`, and this
candidate returned zero. It reported only existing core TIMESCALEMOD,
IMPLICIT and WIDTH warnings; there was no remaining UNOPTFLAT request/ACK
loop warning or syntax error. This did not execute a workload or check
functional timing. The next bounded step is the public `inspect-project` and
`validate-imported` baseline plus delayed-response run in a fresh isolated
root using this exact candidate bundle and the same neutral config/source
pins. A passing public receipt would qualify only this candidate bundle;
the original cohort receipt, correction-5 bundle and M4 gate remain intact.
