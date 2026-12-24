# I3 selected FPGA report normalization checkpoint

The selected Perf job runner now turns a successful, SHA-checked native FPGA
metrics report into a typed `processorci-fpga-measurement` record. The record
pins the source revision, stage-config hash, target ID and digest, profile
hash, job ID and plan digest, and raw report path and hash. The native Perf
receipt, CLI output, and artifact references remain independently inspectable.

The parser accepts exactly the selected ECP5 CSV or Vivado CSV schema and
checks clock, units, duplicate rows, target profile, and report identity.
Unknown report formats remain partial. A malformed selected report raises
`ValueError`; a failed ASIC or FPGA native run cannot become `measured`.
The CSV FMAX is explicitly `report_only_not_board_qualified`: ECP5 has no
retained place-and-route JSON in this selected job, and Vivado's selected
receipt retains its CSV rather than the underlying timing and power reports.

Source-backed pure replay used the two retained VexRiscv jobs from
`/tmp/processorci-url-vex-integration3/state/perf-jobs`:

| Target | Job ID | Raw report SHA-256 | Parsed report |
| --- | --- | --- | --- |
| colorlight-i9-ecp5 | `d64a0587d28ef4f86def082f339c384780ce37e0017ceadede17b093281e1baa` | `8859fc10d6d1f1e4e97c797a5862e3635b15da1252d37e300d106ed3bf2ddd87` | 25 MHz requested, 79.69 MHz reported, 29 resource rows |
| nexys4-vivado | `fca62072a040c81f99f6b455be42899c5326bd4096295c3ec9018874fab5552f` | `9ff3198e30a8ff44889666eddd8502db09a474975f4b6870310b4dce40dcdba9` | 100 MHz requested, 105.90 MHz reported, eight resource rows, two vectorless power values |

The existing selected-job test and two focused schema/negative cases passed
(`python -m pytest tests/test_perf_execution.py -q`: 3 passed). No new HDL,
synthesis, or simulator job was launched. No ASIC result was normalized here.
