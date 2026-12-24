# Current limits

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
