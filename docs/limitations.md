# Current limits

- Discover's frontend pass establishes selected source and tool acceptance,
  not behavioral correctness. Revalidation of an admitted config on a newer
  core commit currently covers a bounded direct Verilog/SystemVerilog CAPI
  default profile; generated RTL and VHDL need separate replay evidence.
- Wrapper qualification is specific to the source, config, candidate, profile
  and completed required suite in its receipt. A compile pass or narrow
  fixed-fixture behavior result is not full qualification; ProcessorCI blocks
  Tests and Perf when that exact qualification is absent. Wrapper's own
  [limitations](../components/wrapper/docs/limitations.md) cover protocol and
  generated-route boundaries.
- The RV-Bench v1.0 correction 5 catalog is a static historical reference.
  Named catalog batches check locked source inputs and attempt a fresh
  Discover-to-Wrapper workflow only after strict flat/neutral compile-input
  alignment. Profiles with unimported patches, unsupported origins, or
  unprojected flat fields remain visibly unsupported or blocked. A historical
  wrapper validation label never qualifies a current run.
- Supplied neutral configs can enter `add` only when a fresh Discover run
  publishes byte-identical config bytes. A supplied HDL wrapper bundle can
  be imported and qualified only through the same exact compile and behavior
  suite as a rendered candidate. Imported SV/VHDL AHB-Lite, AXI4-Lite, simple
  AXI4 and supported direct Wishbone profiles can use checked single or dual
  request protocol replay with helper HDL. That replay alone remains
  `incomplete`: the selected core must also pass an admitted executable
  workload. The exact pinned PicoRV32 and VexRiscv jobs have both workload
  classes; PicoRV32 also runs the common RV32I package's ordered bus-event
  oracle. Other imported profiles retain `selected_core_execution_behavior`
  in `missing_suite`. Other imported profiles remain unsupported without a
  matching reusable protocol suite. Focused
  Tests selection labels the selected subset and does not establish complete
  ISA coverage or a general execution target.
  Of its 202 wrappers, 134 have a positive RV-Bench validation record, four
  have a negative record, and 64 have no record. None receives a ProcessorCI
  `fully_qualified` handoff solely from that archive; its configs may also
  require external source checkouts and preparation.
- `validate-config` checks a submitted direct neutral source job with its
  selected frontend and records a config-only lint result. Prepared generator
  outputs, unresolved parameter catalogs and exceptional VHDL libraries need
  a reviewed job before this command can lint them. `validate-wrapper` uses a
  passing config receipt to qualify a supplied bundle separately. A lint pass
  alone never qualifies a Wrapper; a bus-only pass remains incomplete.
- `admit-profile` preserves passing config and Wrapper receipts as one exact
  source/config/candidate version. `run-profile` replays the pinned Wrapper
  bundle before downstream work. These profiles do not silently move to a new
  upstream commit; each new revision needs fresh validation and admission.
  Legacy `add` and its single-config reconciliation queue retain their
  existing selection until profile-aware update scheduling is implemented.
  `profile-run` batches exact admitted versions and preserves separate run
  receipts; it does not automatically revalidate them for new upstream commits.
- `--workload-package` snapshots and preflights a user sparse package against
  the selected ISA and checked target facts. The Controller/Communication
  serial executor has pinned PicoRV32 unified-memory and VexRiscv dual-memory
  profiles, each with 4096-byte banks and a 256-write load limit. The exact
  selected core and qualified Wrapper bytes must match the reviewed pins.
  Other target profiles remain blocked until their reset PC, memory map,
  wrapper and transport are checked. The exact pinned VexRiscv URL job passed
  one custom RV32I package through the dual-memory Controller UART path;
  other core/config profiles still need their own checked target facts.
  Preflight is never an RTL pass.
- Inspector's checked ISA handoff is deferred. The admitted ISA profile drives
  test selection, and unverified cases remain blocked.
- The execution-target proposal probe covers one pinned VexRiscv direct-memory
  case. Proposals are private until separately reviewed and selected.
- FPGA board execution requires a detected physical board and checked pin and
  serial binding. Host inventory alone does not qualify a board run.
- Perf's VexRiscv ASIC memory replay is unsupported without a reviewed
  candidate catalog. The retained ASIC failure remains a failure; the dated
  [I5 decision](i5-mcp-coordination-plan.md#dated-i5-replay-scope-amendment--2026-12-24)
  allows I5 coordination closure without counting a replay as validated.

The former root flat-config, FPGA and Jenkins workflow has been removed from
the checkout. Its history remains in Git, but it is not a fallback for the URL
workflow. Discover supplies new configurations and Wrapper validates generated
wrappers through the pinned component gitlinks.

The [roadmap](orchestrator-refactor-gap-analysis.md) and
[evidence index](evidence/README.md) give the corresponding scope and pins.
