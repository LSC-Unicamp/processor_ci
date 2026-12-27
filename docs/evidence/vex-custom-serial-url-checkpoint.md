# Exact VexRiscv custom serial URL run

Date: 2026-12-27. This checkpoint separates the custom workload result from
the independent Perf stages of the same URL run.

The URL `https://github.com/SpinalHDL/VexRiscv` selected source revision
`baf7dc82f855eddaf5b0a20a6802c526f127e38a`, top `VexRiscv`, and the
reviewed offline generator manifest SHA-256
`a025e74f1a074753c3b4d9b252519566928e8ac672cb4c2db71f9dd5d089f2bd`.
Discover regenerated `VexRiscv.v` SHA-256
`23a5b77354176ac1a0e55cb2062304566a8bcf617c07d48f6fb4d209ed5a21b5`
and neutral config SHA-256
`606bd738dfdf43c11a5b94308085596cbc5e88626089d1de6a1e8c96a7627a0b`.
Wrapper qualified candidate SHA-256
`af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`.

The [exact sparse package](vex-custom-serial-package.json) has SHA-256
`e84cf83e4838a72970aa7e4ace22ddd6a01cfb06c2597bced6f7910a0fbf4c90`.
It loads five RV32I words at reset PC `0x80000000`, initializes an eight-byte
tohost slot at data address `0x3c`, and writes `1` there. The checked target
facts passed with full receipt digest
`b7aee68957616be50573081202f71ee2082020426af0dc1f180db15411c0d133`
and target identity digest
`8d74ed4f92ad0644e8df9d0531f07b9e132db84daa7bbbc7e0f2b6d88552a7c6`.
The exact Vex source, endpoint, candidate, Controller, and Communication
compiled with Verilator; the run exited zero and printed
`CUSTOM_CONTROLLER_RESULT completion=00000157 low=00000001 high=00000000`.
The retained run stdout has SHA-256
`f9b8fe6d10237a6da73c8acce80ca889c0a1b5fbe215719fbe054964256120db`.
Tests records one passing custom case, `custom/vex-serial-tohost-1`.

The durable run ID is `107725062ea64e6ba7d3c1f13f8dea6a` under
`/tmp/processorci-exact-vex-custom-20261227/state`. Its final receipt SHA-256
is `3b939eec39daef8d55ec2b7301ef97264af9d5460f79a9c256fa8555f7eb04bf`.
The overall URL run is **failed** because the separately selected ASAP7 ASIC
target rejected VexRiscv's inferred cache memories at its synthesis memory
limit. Both selected FPGA metrics targets were measured. This downstream
failure does not change the passing custom RTL case.

The initial direct API attempt rejected the historical SHA in an empty state
because it was not previously observed. The successful exact run used the
workflow's existing locked-initial selection. The public `add` command now
accepts `--source-revision` without a supplied config or wrapper and forwards
that same selection; a focused CLI forwarding check passed. Reproduction
still requires the reviewed generator and ISA catalogs in the state root.
