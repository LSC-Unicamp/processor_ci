# Additional ProcessorCI entry paths — design review

Date: 2026-12-24. This is a proposal for extending the current URL workflow;
it does not amend the frozen I0–I5 checks or claim these paths are implemented.

## Current boundary

`add URL` fetches a GitHub revision, runs Discover, admits its published neutral
config and same-run report, asks Wrapper to generate and fully qualify a
candidate, then selects ISA-compatible Tests and host Perf targets. `--top`
restricts Discover's choice. The registry holds one immutable config per
tracked core and branch. The CLI has no supplied-config, supplied-wrapper or
test-filter options. A new config digest cannot replace the admitted one.

Discover's current `revalidate` operation needs a prior Discover report. Its
`--core-config` option is a bounded embedded-patch discovery path for Verilog,
not general admission of an arbitrary neutral config. Wrapper's public
workflow renders its own candidate and validates that candidate ID. It has no
public operation for a supplied wrapper file. Test selection inventories all
compatible committed cases. Actual RTL execution is presently tied to pinned
PicoRV32 and VexRiscv target harnesses; other cases remain visibly blocked.
The versioned RV-Bench catalog is static reference material, not an automatic
input to `add` or a source of current Wrapper qualification.

## Use cases and required outcomes

| User input | Intake and validation | Later workflow |
| --- | --- | --- |
| GitHub URL only | Current Discover publication and Wrapper generation | Default full compatible Tests selection and available Perf targets |
| URL and neutral config | Copy exact input, check schema/repository/top/source paths, run a fresh Discover frontend job for those **specific** bytes and source revision | Generate and fully validate Wrapper; then Tests and Perf |
| URL, neutral config and wrapper | Validate the specific config; import the exact wrapper and helper HDL as a candidate; compile and run its complete applicable Wrapper suite | Tests and Perf only on a fully qualified imported candidate |
| URL and wrapper only | Discover produces and validates a config; bind the supplied wrapper to that exact config and source | Same qualification and downstream gates |
| A config or wrapper from the versioned RV-Bench catalog | Resolve by catalog ID and hash; migrate a flat config to the neutral schema where supported; qualify against the current core checkout | Historical `validated` labels are provenance, never a current pass |
| Existing core, one ISA extension or named case | Reuse the selected source/config/wrapper profile; record the requested Tests subset and its case digests | Run the selected cases only; report partial coverage, without changing default scheduled runs |
| Existing core, custom program | Import a versioned Tests package with program, ISA requirement, loading and result oracle | Preflight against a checked execution target; run or report a precise block |
| New upstream commit | Revalidate each active config profile against the new source revision | Keep older profiles, receipts and comparisons intact; never silently rewrite inputs |

The ISA a DUT claims to implement and the **test subset** a user requests are
different inputs. An extension filter selects tests from an admitted ISA; it
does not add that extension to the DUT. Until Inspector's checked ISA handoff
is integrated, a user-provided `--march` would be a labeled, source-bound
assumption, not checked ISA evidence. Conflicting or absent evidence must
remain visible. A test failure can then be diagnosed without automatically
changing the admitted ISA.

## Proposed CLI

Keep `add URL` unchanged. Extend it with optional, explicit candidate inputs:

```text
processorci add URL [--branch BRANCH] [--top TOP]
                    [--config FILE | --config-ref CATALOG:KEY]
                    [--wrapper-bundle DIR | --wrapper-ref CATALOG:KEY]
processorci run CORE_KEY [--config-version ID] [--source-revision SHA]
                         [--family FAMILY] [--extension EXT] [--case-id ID]
                         [--stages tests,fpga,asic]
processorci run CORE_KEY --workload-package FILE [--stages tests]
processorci profiles CORE_KEY
processorci validate-inputs URL --config FILE [--wrapper-bundle DIR]
```

`validate-inputs` is a dry admission check with receipts, useful before a
long run. `add` registers a core/profile and starts its first run; `run`
reuses one admitted profile for an ad hoc or selected workload. `reconcile`
continues to schedule the full default run for every active profile. Explicit
`--stages` does not turn a selected-test run into full pipeline coverage.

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
3. **Supplied Wrapper admission.** Wrapper needs an import-candidate operation
   that checks the ProcessorCI top interface, source/config/adapter profile,
   helper HDL closure and candidate hash. Compilation and the complete
   required behavioral suite must run on those exact bytes. Generation and
   supplied-candidate validation may share the later steps, while failed or
   repaired candidates retain separate lineage.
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
