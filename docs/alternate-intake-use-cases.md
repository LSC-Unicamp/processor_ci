# Additional ProcessorCI entry paths — design review

Date: 2026-12-24; updated 2026-12-27 for custom workload intake. Named catalog selection, parallel batch planning, supplied
input snapshots, exact-match neutral config admission, imported HDL bundles,
Wrapper qualification, versioned receipt admission, focused Tests selection,
and custom sparse-package intake are implemented. The other paths remain proposals. This does not
amend the frozen I0–I5 checks.

## Implemented catalog slice

`configs list`, `configs show`, and `catalog-run` (`run-configs`) select exact
keys from the sealed RV-Bench catalog. `catalog-run --config KEY`, `--core URL`
and `--all` produce an immutable plan with one isolated job per config;
`--all-profiles` explicitly selects every config for one core. `--plan` saves
the plan without executing it; `--plan-id ID` executes that same selection.
`--mode serial|parallel`, `--max-jobs`, and memory/scratch budgets use the
existing resource-aware scheduler. `catalog-status ID` reads the saved plan
or aggregate sweep. Existing `add`, `reconcile`, and `run-queue` commands are
unchanged.

Each job checks the catalog bytes, source lock, source paths and current
source assets. A source-backed job runs fresh Discover validation under the
locked revision and named top. Its neutral config must agree with the flat
catalog's selected files, include order, frontend flags and compile dialect
before Wrapper, Tests or Perf can run. Unmapped flat fields, required patches,
unsupported repository origins and mismatches stay blocked or unsupported in
per-config receipts. The imported wrapper validation label is retained as
provenance only. Receipt-backed profile versions are now available for exact
source commits; automatic profile migration to a new commit and arbitrary
flat-to-neutral conversion remain unavailable.

`validate-inputs URL --config FILE [--wrapper-bundle DIR]` also snapshots
bounded user files with hashes and validates a neutral config against the
pinned Infrastructure schema, URL and optional top/revision. It does not run
Discover, Wrapper or Tests. `validate-config URL --config FILE` now checks the
submitted direct source job through Discover frontend lint and retains a
config-only receipt. `validate-wrapper` separately imports the supplied bundle
with `--config-validation RECEIPT --wrapper-bundle DIR` and runs
Wrapper's applicable adapter and processor workloads against that exact
passing config receipt. Neither command registers the core or runs Tests and
Perf. `admit-profile` binds their passing receipts into an immutable numbered
profile; `run-profile` selects that exact source/config/Wrapper version and
replays Wrapper qualification before Tests and Perf. `add URL --config FILE` proceeds through the
ordinary workflow only if Discover freshly publishes byte-identical neutral
config input; a mismatch blocks before Wrapper. The snapshot of a supplied
wrapper bundle is rechecked and imported as one private candidate with one
top-level wrapper source and any required helper HDL. Its candidate goes
through the same compile and behavioral suite as rendered candidates. Its
bus fixture and a selected processor program must both pass before full
qualification. A missing matching program or protocol fixture leaves
`missing_suite` populated; the historical wrapper label does not substitute
for current evidence.

`add --source-revision SHA` is available with supplied inputs to select the
exact reviewed core commit before fresh validation.

`add URL [--family FAMILY] [--extension EXT] [--case-id ID]` filters only the
already pinned, ISA-compatible Tests inventory after Wrapper qualification.
The run records selected and excluded IDs, a selection digest, and whether
coverage was focused or full compatible. Tests not selected by a focused run
are never counted as passed.

## Current boundary

`add URL` fetches a GitHub revision, runs Discover, admits its published neutral
config and same-run report, asks Wrapper to generate and fully qualify a
candidate, then selects ISA-compatible Tests and host Perf targets. `--top`
restricts Discover's choice. The legacy `add` selection holds one immutable
config per tracked core and branch. Versioned receipt profiles are stored
alongside it; a new config digest cannot replace the legacy selection.
The separate `validate-wrapper` command qualifies a supplied bundle after a
passing config validation; it does not register a core or launch Tests and
Perf.

Discover's current `revalidate` operation needs a prior Discover report. The
new `validate-config` operation checks direct neutral Verilog/SystemVerilog
and VHDL jobs without an earlier report. Its
`--core-config` option is a bounded embedded-patch discovery path for Verilog,
not general admission of an arbitrary neutral config. Wrapper's public
workflow renders its own candidate or imports one HDL bundle and
validates that candidate ID. Test selection inventories all
compatible committed cases. Actual RTL execution is presently tied to pinned
PicoRV32 and VexRiscv target harnesses; other cases remain visibly blocked.
The versioned RV-Bench catalog remains historical reference material; named
catalog jobs and `add --config` never treat its old Wrapper labels as current
qualification.

## Use cases and required outcomes

| User input | Intake and validation | Later workflow |
| --- | --- | --- |
| GitHub URL only | Current Discover publication and Wrapper generation | Default full compatible Tests selection and available Perf targets |
| URL and neutral config | Copy exact input, check schema/repository/top/source paths, run a fresh Discover frontend job for those **specific** bytes and source revision | Generate and fully validate Wrapper; then Tests and Perf |
| URL, neutral config and wrapper | Validate the specific config and supplied Wrapper separately, then admit their passing receipts as a versioned profile | `run-profile` replays the exact imported candidate before Tests and Perf |
| URL and wrapper only | Discover produces and validates a config; bind the supplied wrapper to that exact config and source | Same qualification and downstream gates |
| A config or wrapper from the versioned RV-Bench catalog | Resolve by catalog ID and hash; migrate a flat config to the neutral schema where supported; qualify against the current core checkout | Historical `validated` labels are provenance, never a current pass |
| One named catalog configuration | Select its exact catalog key and display the matched core repository, top, config digest and qualification state before execution | Validate and run that one profile; retain its named identity in every receipt |
| One core with several catalog configurations or admitted profiles | Resolve by canonical repository identity and list every matching config or admitted version | Require an exact choice for a single run, or use `profile-run --core` or `catalog-run --all-profiles` for a batch |
| Every config in a selected catalog | Freeze the catalog selection, selected source revisions, tool pins and per-config input identities in one batch plan | Queue one independent ProcessorCI workflow per config; keep unsupported and failed entries visible |
| The selected catalog or admitted profiles in parallel | Use immutable batch plans with bounded parallel executors | Isolate each workspace and retain one receipt per selected profile plus an aggregate batch summary |
| Existing core, one ISA extension or named case | Reuse the selected source/config/wrapper profile; record the requested Tests subset and its case digests | Run the selected cases only; report partial coverage, without changing default scheduled runs |
| Existing core, custom program | Import a versioned Tests package with program, ISA requirement, loading and result oracle | Preflight against a checked execution target; run or report a precise block |
| New upstream commit | Legacy `reconcile` revalidates its selected config; receipt-backed profiles remain pinned to their exact source commits | Admit a new profile version after fresh config and Wrapper validation; keep older receipts intact |

The ISA a DUT claims to implement and the **test subset** a user requests are
different inputs. An extension filter selects tests from an admitted ISA; it
does not add that extension to the DUT. Until Inspector's checked ISA handoff
is integrated, a user-provided `--march` would be a labeled, source-bound
assumption, not checked ISA evidence. Conflicting or absent evidence must
remain visible. A test failure can then be diagnosed without automatically
changing the admitted ISA.

## Current CLI and pending intake options

The commands below have execution paths:

```text
processorci add URL [--branch BRANCH] [--top TOP]
                    [--config FILE] [--wrapper-bundle DIR]
                    [--workload-package FILE]
processorci configs list [--catalog CATALOG] [--core URL_OR_CORE_KEY]
processorci configs show CATALOG:KEY
processorci run CORE_KEY [--profile-id ID | --legacy] [--source-revision SHA]
                         [--family FAMILY] [--extension EXT] [--case-id ID]
                         [--workload-package FILE]
processorci catalog-run --config-ref CATALOG:KEY [--plan]
processorci run-queue --mode parallel --max-jobs N
processorci profiles CORE_KEY
processorci validate-inputs URL --config FILE [--wrapper-bundle DIR]
processorci validate-config [URL] --config FILE
processorci validate-wrapper --config-validation RECEIPT --wrapper-bundle DIR
processorci admit-profile --wrapper-validation RECEIPT
processorci run-profile CORE_KEY PROFILE_ID [--workload-package FILE]
processorci profile-run (--core CORE_KEY | --all | --plan-id ID)
                         [--plan] [--mode serial|parallel] [--max-jobs N]
processorci profile-status PLAN_OR_BATCH_ID
```

Catalog references on `add`, catalog wrapper imports, a separate `enqueue`
interface, general custom-package DUT execution, and moving-commit revalidation for
receipt-backed profiles remain proposals. Existing `catalog-run` and
`profile-run` provide the current named batch paths.

`validate-inputs` is a dry admission check with receipts. `validate-config`
runs frontend lint; `validate-wrapper` qualifies a supplied bundle against a
passing config-validation receipt. Both run without registration.
`admit-profile` registers their reviewed pair, and `run-profile` selects an
exact version for a fresh Wrapper replay and downstream workflow. `add`
registers a core and starts its first run; `run` reruns one tracked core with
an explicit profile selection when legacy and admitted versions coexist.
`profile-run` batches exact admitted versions, while `reconcile` continues to
schedule the legacy single-config selection. Focused Tests filters retain
partial coverage in their run receipts.
`--workload-package FILE` selects one user sparse-package manifest, copied into
content addressed state and checked against the selected ISA and target facts.
The current reviewed RTL executors do not accept arbitrary package images;
an unmatched custom package remains blocked with its exact preflight reasons.

`configs list --core` resolves by canonical repository identity and shows all
matching names. A unique match may be selected automatically; multiple matches
require an exact key or explicit `--all-profiles`. `catalog-run --config-ref`
selects one exact catalog entry. `catalog-run --all` means all configuration
keys in that sealed catalog selection, not all GitHub repositories or RV-Bench
tool jobs. `--plan` reports the exact jobs without launching work.
`catalog-status` and `profile-status` retain failed and blocked entries.
`--all-profiles` is explicit because one core may have several config variants
and tops. General custom-package execution and profile-aware moving-commit
revalidation remain planned use cases.

The selectors must be unambiguous: `--case-id` names an exact committed case,
`--extension` filters by a package's declared ISA requirement, and `--family`
limits directed, ACT4 or riscv-dv packages. Unknown IDs, empty selections and
an ISA requirement outside the admitted profile are errors or blocked
decisions, never silent skips. A user supplied program belongs in one package
manifest with byte hashes, ISA, reset/load requirements, completion observer,
timeout and pass/fail oracle; a raw ELF alone is insufficient for a comparable
result. The default remains every compatible Tests case and all available
Perf targets.

## Required implementation changes

1. **Input snapshot and identity.** Copy user files into an owner-controlled,
   content-addressed state directory before validation. Reject unsafe paths,
   symlinks, missing helpers and file changes. Record origin, original bytes,
   hashes, source revision, top and tool gitlinks. Keep submitted candidates
   separate from admitted versions.
2. **Neutral config admission.** Infrastructure validates schema. Discover
   needs a public `validate-config` operation that runs frontend validation for
   the supplied source closure and emits a same-run report tied to the exact
   config hash. It must cover the intended Verilog/VHDL and generated-source
   profiles; existing `revalidate` remains for a previously admitted report.
   A flat RV-Bench config needs an explicit, checked migration first.
3. **Supplied Wrapper admission.** The import checks the selected
   source/config/adapter binding, one `processorci_top` source, and every
   bounded HDL helper byte. It compiles the complete source bundle and shares
   behavioral validation with rendering. The pinned PicoRV32 replay includes
   supplied helper sources in its behavioral command. Other bundles still need
   a matching helper-aware oracle before full qualification.
4. **Multiple immutable profiles.** Replace the registry's single `config`
   field with versioned profiles keyed by source identity, top and config
   version. Extend queue items, run receipts and history to name the selected
   profile and wrapper candidate. A new candidate never overwrites a previous
   admitted version. Scheduled new-commit runs replay every active profile
   for which its source revalidation is supported.
5. **Test selection and identity.** Apply requested family/extension/case
   filters after the pinned Tests catalog and ISA matching, before target
   preflight. Save eligible, selected, excluded and blocked cases plus a
   selection digest. Archive and bind exact package bytes. Compare results
   across commits only for the same selected profile, test set, target and
   component pins; label other comparisons non-equivalent.
6. **General execution target.** Replace the two core-specific RTL launch
   branches with a capability-based target builder using the qualified
   Wrapper, checked Controller/Communication facts and each package's reset,
   memory, loading and completion needs. A missing fact blocks that case
   explicitly. A custom package must pass the Tests package validator and
   target preflight before execution.
7. **Scheduling and reporting.** Carry profile, wrapper and test-selection
   identities through the parallel job key, resource plan, retention and
   `status`/`compare` views. Distinguish full default runs from focused runs,
   so a passing subset is not reported as complete ISA or pipeline coverage.
   Preserve the latest-three-commit raw-log policy per comparable profile.
8. **Catalog selection and batch planning.** Index exact catalog IDs and
   config keys alongside canonical repository URLs. Reject a missing or
   ambiguous name. Freeze one batch selection manifest before launch: ordered
   config refs and hashes, resolved source commits, component pins, stage and
   test filters, and a batch ID. The imported correction 5 `config_keys` list
   has 202 entries; its RV-Bench `jobs` list is a different set of tool jobs
   and must not be used as ProcessorCI workflow count. One config may be
   unsupported or lack source assets without suppressing the other entries.
9. **Profile-aware queue.** The current queue identifies a job by core key and
   source SHA, so two configurations of the same core at the same commit
   collide. Include profile ID, config digest, wrapper choice, test-selection
   digest, stage set and component pins in a stable job key. Use separate
   scratch and retained receipts per job, allow resume and bounded retry,
   and aggregate counts by passed, failed, blocked and unsupported. Limit
   concurrency by CPU, available memory and scratch, with stage-specific
   resource estimates; do not reserve the current whole-workflow 24 GiB for
   a lightweight stage. A parallel batch is still one independently
   validated workflow per selected configuration.

Discover, Wrapper and Perf keep their specialist MCP repair operations. The
central coordinator may route a failed candidate and attach the returned
receipt, but a proposal must be revalidated through the same ordinary stage
before admission. Tests owns program/package validation; the coordinator owns
the combined target requirement view and scheduling. MCP access remains
optional for every CLI path.

For a future multi-user service, `FILE` and `DIR` above represent uploaded,
owner-scoped snapshots rather than arbitrary host paths. Keep per-user
artifact access, bounded input sizes, GitHub credentials, simulator resource
limits and retained-log ownership at the service boundary. Untrusted core or
wrapper HDL executes only in the isolated, resource-bounded job environment.

## Order

First add input snapshots, profile identity and a dry admission receipt.
Then add fresh Discover config validation and imported Wrapper qualification.
Next add pinned Tests selection and custom package admission. Generalize the
execution target before claiming that arbitrary user inputs reach Tests.
Finally extend scheduled replay, comparisons and parallel job identities.
Each slice can be checked with one exact positive input and one material
rejection; routine metadata-only changes need no new simulator tests.

The ordinary URL-only command and its current receipts remain valid throughout
the migration. No supplied config, wrapper or test filter can bypass its
respective validation boundary.
