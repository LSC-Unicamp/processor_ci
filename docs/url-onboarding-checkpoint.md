# URL-only onboarding checkpoint

Date: 2026-12-23. This records the first executable slice of the
[orchestrator refactor plan](orchestrator-refactor-gap-analysis.md).

## Implemented

- `python -m processorci add https://github.com/OWNER/REPO` accepts one plain
  GitHub repository URL, resolves the tracked branch to an exact commit, and
  creates an isolated checkout. Tracked submodules are fetched recursively to
  their recorded gitlinks under a bounded operation. Missing Git LFS objects
  or unavailable submodules produce a classified source block. A subsequent
  push keeps the earlier checkout and the admitted config identity.
- Seven hosted components are Git submodules at explicit `main` gitlinks:
  Discover, Wrapper, Inspector, Perf, Tests, Controller and Communication.
  The command checks gitlink/checkout equality before using a component.
- Discover runs through its public JSON CLI in an isolated directory. The
  adapter checks its exit/status, report source revision, clean/reusable
  source facts, candidate identity and canonical config digest. A frontend
  pass with no published config cannot advance to Wrapper.
- The registry records observed/tested commits separately. Each attempted
  revision gets stage receipts and raw stdout/stderr; the result store keeps
  raw logs for the newest three tested source SHAs per core branch and compact
  summaries for older revisions. `status` reads a saved receipt and `compare`
  checks input-equivalent receipts and case outcomes without inventing a raw
  comparison after logs are pruned.
- A frontend-validated config is handed to Wrapper's public deterministic
  workflow. Its inspect, bus detect, bind, render, compile and validate steps
  retain their own raw output and records. The current fixed-fixture oracle
  is labeled behavior-only evidence; it never becomes full qualification.
  Inspector, Tests and Perf have explicit `blocked` receipts until their
  prerequisites and adapters are available.

## Evidence and current blockers

Focused repository, Discover-adapter, result-store and onboarding tests use
small local Git remotes and a fake CLI where appropriate. One real Discover
smoke on `https://github.com/YosysHQ/picorv32` resolved exact source SHA
`ef203c2b0a3fb793280f5114941416c425c5b461`. At both one and three
candidate attempts, the saved report stopped at `candidate_limit` with no
canonical config. The first `picorv32_wb` candidate linted successfully, but
its source set remained `proposed` at the CFG-02 effective-job comparison
gate. No Wrapper, Inspector, Tests or Perf claim follows from that report.

The local `processor_ci_configuration_contracts` repository has no remote,
and the expected LSC-Unicamp GitHub URL does not exist. Its portable `main`
gitlink is therefore missing. The user will provide its URL later. The
production `add` command fails preflight with `component
configuration_contracts has no pinned gitlink` instead of using an unpinned
ambient Python install.

Wrapper's pinned `main` workflow can compile candidate wrappers, but its
`validate-wrapper` behavioral oracle only recognizes exact selected source
and candidate hashes. Arbitrary new GitHub revisions do not yet have a full
applicable validation suite. The URL path must preserve that unsupported
result rather than call such a wrapper qualified. Inspector's typed ISA
handoff, all ISA-matching test selection, execution-target construction, Perf
jobs and automatic push reconciliation are further integration work.

The current `main` gitlinks also precede important component work: Tests at
`38ffbe0d26068639fa54022d84ad854318c27df1` has no packaged directed,
ACT4 or riscv-dv catalog, and Perf at
`ea32516311f9b8905d0432eaaaab95b3cd3a4084` has no selected-job service.
Their later local branches cannot be treated as `main` submodule revisions.
Those capabilities need to reach reviewed component `main` commits before
ProcessorCI can wire the full default workflow under the requested pinning
policy.
