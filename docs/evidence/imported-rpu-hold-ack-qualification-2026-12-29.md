# RPU versioned Wrapper qualification — 2026-12-29

The correction-5 RPU bundle remains unchanged and ambiguous because it contains two `processorci_top` declarations. A first byte-identical single-top candidate passed compilation and the baseline processor workload but failed delayed Wishbone request stability at 55 ns; its public attempt is `/tmp/m4-rpu-single-top-20261229/attempt.json`, SHA-256 `9942a8c0c6e4570a090f7857adbb2fa7a7f73b12bab39574d00f7518f31974f5`.

The separately versioned `wrappers/candidates/2026-12-29/RPU-hold-ack-v2` buffers the core's one-cycle command and holds Wishbone CYC/STB, address, write data and direction through external ACK. The candidate HDL SHA-256 is `bf3de6ce159df2b80368e4236aa74327452b7438b291567a1aff717c465cbd84`; its public bundle SHA-256 is `609b943d1bf859636022ee2f1d5b959483e883bd40c3637148a77afce0d3f3d9`. The selected core HEAD is `200284e361c667f21fb571809050ba4e0343d7ce` and Wrapper revision is `18a9dd604eecdcb775ac00bafacada654dc3f68c`.

One fresh public GHDL `inspect-project` and `validate-imported` run qualified all four suites under `wishbone-classic-external32-single`. The exact attempt `/tmp/m4-rpu-hold-ack-v2-20261229/attempt.json` has SHA-256 `940e71bb6b7650639fbc735ad40a1bbb95408bd7f6429819a5c7daf8cca8e885`. It reports seven checked accepted events, 21 stalled samples and passing ordered processor and delayed protocol workloads. The attempt took 1.333 seconds and its largest public step used 40,940 KiB RSS.

The candidate input metadata retains `validated=false`; the separate public receipt establishes current qualification for the exact bundle. This is supplemental to the immutable nine-of-30 cohort and is not an M3/M4 measurement. Frozen checks and golden cases are unchanged.
