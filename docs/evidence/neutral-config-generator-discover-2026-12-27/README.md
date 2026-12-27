# Remaining neutral config preparation and Discover audit, 2026-12-27

This audit follows the [earlier 202-config audit](../neutral-config-flags-preparation-2026-12-27/README.md). Its 123 qualified entries remain unchanged. The [79-row report](report.json), [summary CSV](summary.csv), and [raw Discover receipts, logs, and retry records](discover-logs-and-retries.tar.gz) record this replay. The archive SHA-256 is `4a7294d0861f809ee8e9a4f91bf3545b512f178b652b808f627d17faa287fcc3`.

| Result for the remaining 79 | Count |
| --- | ---: |
| Generator recipes present | 44 |
| Generator recipes executed successfully | 43 |
| Discover selected-job lint validated | 76 |
| Discover selected-job lint failed | 2 |
| Preparation blocked before Discover | 1 |

The combined evidence now validates **199 of 202** selected neutral configs with Discover: 123 from the earlier audit and 76 here. This is selected-source lint evidence. It does not establish wrapper behavior, synthesis, or historical final-job equality.

The three unresolved configs have distinct causes:

| Config | Boundary |
| --- | --- |
| `minerva` | Its generator requires the managed OSS CAD Suite. The installed suite failed RV-Bench's locked installation-receipt verification, and the receipt's supported bytecode repair also failed. The generator was not accepted. |
| `RV12` | Verilator rejected three tristate constructs in `rtl/verilog/core/riscv_if.sv` as unsupported. The selected source and command reached lint. |
| `Vicuna` | Verilator rejected two unmatched array-size assignments in `rtl/vproc_pipeline_wrapper.sv`. Its preparation completed. |

The replay checks each neutral draft against the sealed migration and checks its source commit, flat config, patch bytes, and generator command. Nine parameter catalogs were copied byte-for-byte from RV-Bench revision `8653260884c275554f287f755353e64176acb238`; the runner checks those bytes before use. Preparation runs in disposable clean worktrees with locally checked-out pinned submodules. The selected prepared inputs are committed to a temporary snapshot for Discover, and the report ties that snapshot, preparation stamp, tool receipt hashes, and source revision together. The historical source checkout and its per-config work trees were not used as lint inputs.

Discover revision `9522610` admits the finite larger source sets, explicit Verilog header inputs, and selected per-file VHDL libraries needed by this audit. It still rejects unsupported flags and unselected inputs. The focused submitted-config tests passed `3/3`; the 79-case replay itself is the qualification check. An initial nonqualifying probe found ignored generated files in an existing checkout, so the final replay used clean source worktrees. The archived retry records retain subsequent missing-submodule and nested-ordering setup failures before their correction.

Reproduce with the sealed RV-Bench checkout, its managed generator tools, and the current Discover gitlink:

```sh
python scripts/audit_neutral_remaining.py \
  --rvbench-root /path/to/RV-Bench \
  --output-dir /new/audit-directory \
  --timeout 120
```
