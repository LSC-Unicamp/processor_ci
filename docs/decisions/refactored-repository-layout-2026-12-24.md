# Refactored repository layout — 2026-12-24

The URL workflow is the supported ProcessorCI entrypoint. With the user's
authorization, the historical flat-config, local-wrapper, FPGA board and
Jenkins workflow was removed from this checkout. Git history retains the old
files for provenance; the old commands are no longer advertised.

| Role | Location |
| --- | --- |
| URL CLI, coordination MCP, registry, jobs and results | `processorci/` |
| Reviewed specialist and hardware components | `components/` gitlinks |
| Current orchestrator contract checks | `tests/`, `scripts/` |
| Versioned reviewed RV-Bench reference inputs | `configs/`, `wrappers/` |
| Roadmap, limits, decisions and retained run evidence | `docs/` |

Removed tracked inputs and scripts: `config/`, `rtl/`, `internal/`, `core/`,
`constraints/`, `build_scripts/`, `makefiles/`, `main.py`, `simulate.py`,
`config_generator.py`, `jenkins_generator.py`, and the legacy requirements
lock. The earlier cleanup removed generated logs, pipeline copies and batch
utilities. No `processorci/` production import depended on the removed root
modules; Wrapper and Perf invocations use their own component roots.

The initially untracked `config/regfile_interfaces/` directory was removed
under a subsequent explicit user request. The frozen I1–I5 checks and pinned
receipts were not revised.

The later v1.0 correction 5 import places all 202 selected RV-Bench flat
configurations and their wrapper HDL under versioned `configs/` and
`wrappers/` paths. It does not restore the removed root `config/` or `rtl/`
workflow. The catalog records exact source hashes and historical validation
status, while URL runs retain their own generated state and qualification.
