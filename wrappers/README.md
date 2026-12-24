# Reviewed wrapper catalog

`rvbench-v1.0-correction5-8653260/` contains the wrapper HDL and review
metadata for all 202 configurations selected in RV-Bench v1.0 correction 5.
It has 210 per-core HDL files and five shared hardware support files. The
[configuration catalog](../configs/rvbench-v1.0-correction5-8653260/catalog.json)
pins every imported file to the sealed RV-Bench source edition.

The catalog labels each core using its historical `bundle.json` record:

| RV-Bench record | Cores | ProcessorCI treatment |
| --- | ---: | --- |
| `validated` | 134 | Historical RV-Bench validation only |
| `unvalidated` | 4 | Unqualified |
| `unrecorded` | 64 | Unqualified |

Even a historical `validated` record does not establish ProcessorCI's current
`fully_qualified` Wrapper handoff. The 68 wrappers without a positive record
are explicitly unqualified. All archived wrappers require a fresh, exact
source/config/profile validation before use in a URL run. Signature images,
simulator fixtures, and source patches are outside this HDL catalog.
The imported HDL keeps its exact source bytes, including original whitespace,
so its recorded SHA-256 values remain valid.
