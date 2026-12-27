# ProcessorCI

The URL-only orchestrator coordinates the pinned Discover, Wrapper, Tests,
Perf, Controller and Communication components. Discover selects and checks
the effective source inputs; Wrapper builds and qualifies a candidate for the
exact source and config. See the [architecture](docs/architecture.md) and
[Discover to Wrapper handoff](docs/guides/discover-wrapper-handoff.md).

Clone with submodules and install the orchestrator package:

```bash
git clone --recurse-submodules https://github.com/LSC-Unicamp/processor_ci.git
cd processor_ci
python -m pip install -e .
```

## URL workflow and coordination

Run the deterministic workflow with `python -m processorci.cli add URL`:

```bash
python -m processorci.cli --state-root .processorci-state add https://github.com/OWNER/CORE.git
python -m processorci.cli --state-root .processorci-state status RUN_ID
```

`--branch` selects the tracked branch; `--top` requests a specific top.
Without `--top`, Discover selects one and the run records other candidates.
Use `--state-root STATE` on every command when the state is outside the
default `.processorci-state` directory. The command does not require an MCP
client or the optional FastMCP package.

The saved `run_id` can be used with `status`, `inspect-run`, `unresolved`,
`plan-work`, `evidence`, and `compare`. `cores`, `reconcile`, `queue`,
`plan-queue`, `run-queue`, and `recover-queue` manage tracked moving-core
work. `plan-work` pages every selected Tests case and keeps blocked cases
visible. Each run records the host's selected FPGA and ASIC target inventory;
board execution requires a detected board and its checked binding.

The versioned [configuration](configs/README.md) and
[wrapper](wrappers/README.md) catalogs preserve RV-Bench v1.0 correction 5's
202 selected cases. They are reference inputs with explicit validation
labels; URL runs continue to generate and qualify their own artifacts. Named
catalog intake has its own commands:

```bash
python -m processorci.cli configs list --core https://github.com/YosysHQ/picorv32
python -m processorci.cli configs show rvbench-v1.0-correction5-8653260:picorv32
python -m processorci.cli --state-root STATE catalog-run --config picorv32 --plan
python -m processorci.cli --state-root STATE catalog-run --core https://github.com/SpinalHDL/VexRiscv --all-profiles --mode parallel --max-jobs 2
python -m processorci.cli --state-root STATE catalog-run --all --plan
python -m processorci.cli --state-root STATE catalog-status PLAN_OR_BATCH_ID
```

`run-configs` is an alias for `catalog-run`. Each selected config gets a
separate pinned job, source preflight, and workflow receipt. Flat catalog
inputs advance to Wrapper only when a fresh Discover neutral config matches
their checked compile inputs. Historical wrapper validation labels do not
qualify a current run. Parallel jobs use isolated workspaces and the same
resource-aware scheduler as `run-queue`; the host may run fewer jobs than
`--max-jobs` when memory or scratch is low.

## Supplied inputs and focused Tests selection

`validate-inputs` copies a neutral config or wrapper bundle into an immutable
input snapshot and checks its structure without running HDL tools:

```bash
python -m processorci.cli --state-root STATE validate-inputs https://github.com/OWNER/CORE.git --config core.json --wrapper-bundle wrapper-files/
python -m processorci.cli --state-root STATE validate-config https://github.com/OWNER/CORE.git --config core.json
python -m processorci.cli --state-root STATE validate-config --config core.json
python -m processorci.cli --state-root STATE validate-wrapper --config-validation STATE/validation-runs/CONFIG_RUN_ID/receipt.json --wrapper-bundle wrapper-files/
python -m processorci.cli --state-root STATE admit-profile --wrapper-validation STATE/validation-runs/WRAPPER_RUN_ID/receipt.json
python -m processorci.cli --state-root STATE profiles owner/core
python -m processorci.cli --state-root STATE run-profile owner/core PROFILE_ID
python -m processorci.cli --state-root STATE run owner/core --profile-id PROFILE_ID --extension M
python -m processorci.cli --state-root STATE run owner/core --legacy --case-id RV32I/basic/CASE
python -m processorci.cli --state-root STATE run owner/core --profile-id PROFILE_ID --workload-package workload.json
python -m processorci.cli --state-root STATE profile-run --core owner/core --plan
python -m processorci.cli --state-root STATE profile-run --all --mode parallel --max-jobs 2
python -m processorci.cli --state-root STATE profile-status PLAN_OR_BATCH_ID
python -m processorci.cli --state-root STATE add https://github.com/OWNER/CORE.git --config core.json
python -m processorci.cli --state-root STATE add https://github.com/OWNER/CORE.git --wrapper-bundle wrapper-files/
python -m processorci.cli --state-root STATE add https://github.com/OWNER/CORE.git --extension M
python -m processorci.cli --state-root STATE add https://github.com/OWNER/CORE.git --case-id RV32I/basic/CASE
```

`add --config` proceeds only when a fresh Discover validation publishes the
exact submitted neutral config bytes. A different config is retained and
blocked before Wrapper. `validate-config` checks the submitted neutral config,
its selected source set, and frontend lint without registering the core or
running Wrapper, Tests, or Perf. `validate-wrapper` takes a passing config
validation receipt and a supplied wrapper bundle, then runs the applicable
adapter and processor workloads. Each command saves its own receipt under
`STATE/validation-runs/`.
Direct Verilog/SystemVerilog and VHDL source jobs are supported; generated
sources and unresolved parameter catalogs need a reviewed preparation job.
Config validation passes only when frontend lint passes. Wrapper validation
passes only when the supplied bundle qualifies; protocol-only results remain
incomplete.
`admit-profile` rechecks both passing receipts, the source and candidate
bytes, and current component pins. Each admitted profile has an immutable ID
and version; another validated config or wrapper creates another version
without replacing the legacy `add` selection. `run-profile` selects one exact
version, replays Wrapper qualification for its pinned source and bundle, then
proceeds to Tests and Perf when that replay qualifies. A new upstream commit
requires fresh validation and admission.
`run` selects one tracked core. When both a legacy config and admitted versions
exist, choose `--legacy` or `--profile-id ID` explicitly. Its Tests filters
select a focused run and retain a separate receipt.
`--workload-package FILE` on `add`, `run`, or `run-profile` selects one user
Tests sparse-package manifest instead of the default Tests inventory. The
package must contain its LOAD bytes, ISA, entry, bounded tohost completion,
and oracle. ProcessorCI snapshots and rehashes the manifest, checks it against
the selected ISA and verified execution-target facts, and retains a separate
custom case receipt. A target without a compatible package executor reports
`target:no_selected_executor`. The pinned PicoRV32 unified-memory and
VexRiscv dual-memory profiles use the same Controller/Communication serial
commands to load and execute compatible packages; package preflight alone is
not an RTL pass.
See the [custom workload contract](docs/custom-workload-packages.md) for the
manifest fields and limits.
`profile-run` freezes one job per admitted version and can execute one core's
versions or all admitted profiles serially or in parallel. `--plan-id ID`
replays a saved exact selection; each profile keeps a separate run receipt
and batch status. It does not migrate a profile to a new source commit.
A supplied wrapper bundle is currently a snapshot for
review and an input to Wrapper's HDL bundle import. Qualification requires
the imported wrapper and every helper source to compile and pass an applicable
behavioral suite. A missing helper-aware oracle leaves the imported candidate
unqualified. `--family`,
`--extension`, and `--case-id` select from the pinned, ISA-compatible Tests
inventory after Wrapper qualifies. The receipt identifies focused coverage
separately from the default full compatible selection.

Use `add URL --source-revision SHA` to pin an initial URL job or replay an
already observed commit, with or without a supplied config or wrapper. The
ordinary URL-only command continues to follow the current branch head.

For an interactive workflow, start
`python -m processorci.mcp_server --state-root STATE`. It exposes the same
read-only run views plus `open_specialist_session`,
`attach_specialist_receipt`, `attach_perf_replay`, `propose_target_profile`,
`validate_target_profile`, and `target_candidate_result`. The matching CLI
commands are `open-specialist`, `attach-specialist`, `attach-perf-replay`,
`perf-replay-disposition`, `propose-target`,
`validate-target`, and `target-candidate`. Discover, Wrapper, and Perf keep
their own MCPs and validation rules. A proposal remains private until a
separate review selects it for a later ordinary run.

Raw logs are retained for the latest three tested core commits; older runs
keep their normalized summaries and evidence digests. Inspector's checked
ISA handoff is deferred, so test selection uses the admitted ISA profile and
reports unverified cases as blocked. The current target proposal probe covers
one pinned VexRiscv direct-memory case. The former root FPGA/Jenkins workflow
has been removed; the [limitations](docs/limitations.md) describe the current
qualification boundary.

[![Pylint](https://github.com/LSC-Unicamp/processor_ci/actions/workflows/pylint.yml/badge.svg)](https://github.com/LSC-Unicamp/processor_ci/actions/workflows/pylint.yml)  
[![Python Code Format Check](https://github.com/LSC-Unicamp/processor_ci/actions/workflows/blue.yml/badge.svg)](https://github.com/LSC-Unicamp/processor_ci/actions/workflows/blue.yml)  

- **Não fala Inglês? [clique aqui](./README.pt.md)**


See the [documentation index](docs/README.md) for the roadmap, current guides
and retained evidence.
