# riscv-proc imported data-read candidate — 2026-12-29

This separately versioned candidate is
`wrappers/candidates/2026-12-29/riscv-proc`. The correction-5 imported
wrapper remains byte-for-byte unchanged at
`wrappers/rvbench-v1.0-correction5-8653260/cores/riscv-proc/riscv-proc.sv`
(SHA-256 `1ca7831584f14b6f64dce106cf3fb020b2200d7fe783d1b73f3413bd354f96b3`).
The candidate HDL SHA-256 is
`9db75943248b60a566983b3ecb80680c1c2adb73e55314132cdf61388c3e1064`.
Its `bundle.json` deliberately sets `validated=false`.

The selected source checkout is `riscv-proc` at
`a6bb3f68cb9072944d748c3113d94028b95ddaef`. Pinned source bytes are:

| Source | SHA-256 | Relevant evidence |
| --- | --- | --- |
| `source/riscv_pip_27.sv` | `1390748baec53483422d3a0baee725f096ed6207b1148ef15407b4779019ccae` | Exposes `MemWriteM`, `ALUResultM` and `ReadDataM`, but no read enable; instantiates controller `c`. |
| `source/maindec.sv` | `c6cd1b09bb308af9ac4b8ad37bc40edfec2924c2d5991a9acc2a8bfa85b57159` | Decodes `lw` with `ResultSrc=2'b01` and `sw` with `ResultSrc=2'b00`. |
| `source/controller.sv` | `bfd8ae26086c0a48c7af052a0030d38a9bce0c19bf21123f534060bab92f11fe` | Sends `ResultSrcE` to the M-stage register and retains `ResultSrcM` as an internal control. |
| `source/c_IEx_IM.sv` | `5285054f843a73d0b043fc0c3e447309ad7025f709f44cca3c0020f2090684d2` | Registers `ResultSrcE` into `ResultSrcM` alongside `MemWriteM`. |

The fixed-30 public receipt at
`/tmp/m4-imported-wrapper-30-qualified-candidates-20261229/26-riscv-proc`
accepted `DATA W@0x104=0` at cycle 22 and `DATA W@0x3c=0` at cycle 24,
with no data read. The imported wrapper ties DATA CYC/STB to `MemWriteM`, so
it cannot present a load request even when the core reaches its M stage.

The candidate changes only that request gate: it asserts DATA CYC/STB when
`Processor.c.ResultSrcM == 2'b01` or `MemWriteM` is high. DATA address,
payload, byte lanes and response wiring remain as imported. This uses a
hierarchical reference because the selected core does not expose a read
enable at its module boundary. It is a source-backed **simulation candidate**;
hierarchical-reference synthesis support and response timing are unproved.
The core has no external stall input, so a delayed-response workload may
still fail even if the zero-delay load/store sequence passes.
Five inherited whitespace-only lines were normalized in the new file; the
original imported file was not edited.

The next bounded check is a fresh public `inspect-project` and
`validate-imported --bundle-dir wrappers/candidates/2026-12-29/riscv-proc`
run, with the source revision, neutral config, candidate bundle and exact
commands pinned before and after execution. Verify the first DATA read at
`0x100` returns 5, followed by the two expected writes, and retain any
first mismatch. No runtime result or M4 admission is claimed here.
