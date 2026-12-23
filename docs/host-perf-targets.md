# Automatic Perf targets for URL jobs

ProcessorCI derives the core top and stage source files from the admitted Discover config and its immutable source revision. The selected Perf gitlink resolves those inputs again at planning and launch. A generated RTL file additionally needs the exact reusable Discover lineage receipt. The core URL does not select a board or PDK.

For each URL run, `processorci/host_perf.py` probes the supported targets on this host, verifies the selected top declares the target clock input, hashes the target constraint, and writes a run-specific Perf profile, catalog and selection receipt. The current built-in candidates are:

| Stage | Target | Availability proof |
| --- | --- | --- |
| FPGA metrics | Colorlight i9, ECP5 45F, 25 MHz | installed Yosys and nextpnr-ecp5; pinned LPF; detected Yosys version |
| FPGA metrics | Nexys4 DDR, Vivado 2024.2, 100 MHz | accessible Vivado binary at the profile version; pinned XDC |
| ASIC | ASAP7 through the pinned ORFS Docker image | Docker and exact image digest; pinned SDC |

Every compatible target with an available, supported toolchain is selected and run in turn, subject to the existing resource preflight. Missing tools or an undeclared clock produce a target-specific unavailable reason. A platform may add further target profiles to `admin/perf-host-targets.json` with schema `{"schema_version":1,"targets":[{"stage":"fpga_metrics","target_id":"...","profile":"profiles/...json"}]}`. Profiles are paths within the selected Perf component. The current command builders support Perf's `colorlight_i9` Yosys, Vivado FPGA metrics, and ASAP7 ORFS backends. Unsupported platforms are recorded as unavailable. Core-only FPGA metrics are out-of-context and do not require a physically connected board. A future board-level run still needs a board top and pin binding; a core-only source is not silently treated as a hardware image.

ProcessorCI records each target's `plan`, native job receipt, raw stdout/stderr, bounded artifacts and normalized result. A successful tool command may still yield a `partial` normalized result when the stronger Perf measurement inspection is unavailable. Failed synthesis remains a failure with the raw first error retained. The URL run can remain blocked by Tests target facts independently of Perf.

The earlier per-core `admin/perf-targets.json` selection remains accepted as an explicit additional target. It is no longer required for the default FPGA metrics and ASIC stages.
