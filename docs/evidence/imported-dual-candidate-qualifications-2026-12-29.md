# Versioned dual-bus Wrapper qualifications — 2026-12-29

Two separately versioned imported bundles passed the public Wrapper validator on their exact selected bytes. The correction-5 bundles remain unchanged; their historical `validated` labels are not these qualification receipts.

| Core | Source HEAD | Candidate HDL SHA-256 | Public bundle SHA-256 | Attempt receipt SHA-256 | ProcessorCI / Wrapper revision |
| --- | --- | --- | --- | --- | --- |
| AUK-V-Aethia | `3d54f827367b11d6d53fa45d998af3fdb5a11341` | `a4f9d7514dc8b5517ec4b91ec7fc9dacb980072ba47eebc4970362b93c003d46` | `56fcbe6329c88dbc1ae0a1c11354dc96f8532e5c368d553e1826c00ea032f180` | `30b7fbf3b1e7641f82f032bad04f9149b43767969740219c9d79da90d7486123` | `79532ec5d744101dbb9a09e15cc1d75f1376e191` / `273b856d7e8372cc595c65d03526baa8eeff5cef` |
| neorv32 | `352535060d629fe2d268020e85b7959b83774581` | `8551053ff29653fa43b950db246f3398db4e5f7312d04dc612de147e8c21f4b5` | `4b30b6bd2bfd1c354c52b89a6959fe22f95386586ad337bde7360ccd6d4fa38f` | `480d47e506228c2202188abfd25219a85d391bbc6295f1efd70c5e900b2b7a8b` | `36283c0c7d2c5370116166297d40c5f09be40a2b6` / `273b856d7e8372cc595c65d03526baa8eeff5cef` |

The AUK receipt is `/tmp/m4-auk-versioned-qual-after-oracle-20261229/attempt.json`. It reports `wishbone-classic-external32-dual`, the RV32I processor load/store/completion workload and delayed-response workload both passing, three checked DATA accepted events, nine delayed DATA samples, and eight monitored completions across both ports. `inspect-project` and `validate-imported` returned zero. The attempt took 12.841 seconds and its largest step used 347,432 KiB RSS. The prior dual-port reconciliation failure is retained separately in the Wrapper checkpoint; this run uses the corrected selected-DATA oracle and still monitors CORE request stability.

The neorv32 receipt is `/tmp/m4-neorv32-versioned-qual-20261229/attempt.json`. It reports the same dual backing profile and both workloads passing, three ordered external events and nine stalled request samples. Its candidate holds NEORV32's single-shot instruction and data requests through independent external ACKs. `inspect-project` and `validate-imported` returned zero. The attempt took 1.498 seconds and its largest step used 49,112 KiB RSS.

Both candidates' `bundle.json` input metadata retains `validated=false`; the public receipts establish their exact current qualification. This is Wrapper qualification, not an M3 or M4 measurement or a claim about other programs and buses. The frozen Inspector checks and golden cases are unchanged.
