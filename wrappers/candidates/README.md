# Versioned corrected Wrapper bundles

These bundles are tracked on ProcessorCI's `refactor/url-only-orchestrator`
branch. The imported RV-Bench correction-5 tree remains byte-for-byte
historical. Use the exact bundle path and current qualification receipt when
selecting a corrected wrapper; an imported bundle's `validated` field records
its state before the later public validation run.

| Core | Current corrected bundle | Public Wrapper qualification |
| --- | --- | --- |
| Hazard3 | [2026-12-28/Hazard3](2026-12-28/Hazard3) | [Qualified on exact bytes](../../docs/evidence/imported-hazard3-versioned-qualification-2026-12-29.md) |
| AUK-V-Aethia | [2026-12-29/AUK-V-Aethia](2026-12-29/AUK-V-Aethia) | [Qualified on exact bytes](../../docs/evidence/imported-dual-candidate-qualifications-2026-12-29.md) |
| neorv32 | [2026-12-29/neorv32](2026-12-29/neorv32) | [Qualified on exact bytes](../../docs/evidence/imported-dual-candidate-qualifications-2026-12-29.md) |
| RPU | [2026-12-29/RPU-hold-ack-v2](2026-12-29/RPU-hold-ack-v2) | [Qualified on exact bytes](../../docs/evidence/imported-rpu-hold-ack-qualification-2026-12-29.md) |
| Risco-5 | [2026-12-29/Risco-5-v2](2026-12-29/Risco-5-v2) | [Qualified on exact bytes](../../docs/evidence/imported-risco5-latched-qualification-2026-12-29.md) |
| riscv-proc | [2026-12-29/riscv-proc](2026-12-29/riscv-proc) | [Baseline corrected; delayed response still fails](../../docs/evidence/imported-riscv-proc-read-replay-2026-12-29.md) |

The earlier [RPU single-top](2026-12-29/RPU-single-top) and
[Risco-5 request](2026-12-29/Risco-5) candidates remain tracked as diagnostic
predecessors. They are not qualified replacements. The final [30-core cohort
receipt](../../components/inspector/docs/evidence/interface/m4_phase7_imported_wrapper_30_final_checkpoint_2026-12-29.md)
pins the five qualified corrected bundles and records 12 qualified, 17 failed,
and one unavailable result overall. It is Wrapper qualification evidence, not
an M4 interface measurement.
