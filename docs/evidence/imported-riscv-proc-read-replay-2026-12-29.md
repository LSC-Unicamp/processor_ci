# riscv-proc read-path public replay — 2026-12-29

The separately versioned simulation candidate `wrappers/candidates/2026-12-29/riscv-proc` adds the source-backed M-stage data-read request that the imported correction-5 wrapper omitted. Its HDL SHA-256 is `9db75943248b60a566983b3ecb80680c1c2adb73e55314132cdf61388c3e1064`; the original bundle remains unchanged.

One public `inspect-project` and `validate-imported` replay at `/tmp/m4-riscv-proc-read-candidate-20261229/attempt.json`, SHA-256 `66066bbec39172602716c9f06ea427cab56e03c014a5f63356d7c0360ab4bcce`, completed compilation and the baseline program. It accepted DATA read `0x100=5` at cycle 18, write `0x104=5` at 22, and completion write `0x3c=5` at 24. This confirms that the selected M-stage read gate corrected the first baseline mismatch.

The delayed-response run still missed the completion signature, so the public Wrapper status remains incomplete and the adapter protocol suite did not pass. The candidate uses an internal hierarchical controller signal and has no demonstrated external stall path or synthesis support. It is not a qualified Wrapper or an M3/M4 measurement. The frozen M4 checks and golden CSV remain unchanged.
