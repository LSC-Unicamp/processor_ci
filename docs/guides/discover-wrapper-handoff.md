# Discover to Wrapper handoff

This guide describes the checked-out component interfaces used by the URL
workflow. It was reviewed against Discover gitlink `82b0a7eb7cf3908a44de4fac792d0f42255108e1`
and Wrapper gitlink `2617fb97348a8b434e15240426c6bc44f5011db5`. For a later
checkout, inspect its gitlinks and the component docs before relying on these
exact capability notes.

## What Discover publishes

ProcessorCI invokes `processor_discover.cli` with the repository URL, exact
local checkout, bounded candidate count and timeout, and JSON result version
1.0. Discover's successful output names a neutral `core-config/v1` document
with schema version `1.1.0` and a same-run report. The config selects the top,
ordered effective HDL files, includes, supported frontend options and any
reviewed source preparation. The report preserves candidate rankings,
invocations, diagnostics and failed alternatives. Frontend validation is
lint, compilation or elaboration evidence, not processor behavior.

ProcessorCI admits this pair only when the JSON status agrees with the exit
code, the report source revision matches the checkout, the config identity
matches the requested repository, and the published hashes match the files.
It copies the selected config and report into its state root before Wrapper
runs. A failed or blocked Discover result never becomes a neutral config.

On a later core commit, ProcessorCI retains the admitted config and asks
Discover to revalidate its prior frontend job. That replay currently covers a
bounded direct Verilog/SystemVerilog CAPI default profile; generated RTL,
VHDL and wider dependency-manager selections need their own replay evidence.
For a same-revision generated-source retry, ProcessorCI instead requires the
new generated lineage and config bytes to match the admitted identity.

Discover's `request_path_candidate` is only a source-backed early clue about
instruction and data request paths. Wrapper observes the selected top and
decides the effective binding and second-path compile setting. Two request
paths do not by themselves prove two physical memories.

## What Wrapper must prove

ProcessorCI invokes `core.workflow_cli` inside the pinned Wrapper component
with the admitted config, source checkout, frontend and optional Discover
report. The deterministic sequence is:

`inspect-project` → `inspect-interface` → `detect-bus` → `list-adapters` →
`select-adapter` → `propose-connections` → `render-wrapper` →
`compile-wrapper` → `validate-wrapper`.

The selected source revision, config hash, candidate hash, profile, compile
lineage and validation suite are checked at the handoff. Wrapper chooses an
adapter fixture from the admitted adapter, bus profile and frontend. Its
processor workload runs only when a checked execution target can load and
observe the common fetch, load, store and completion intent. The receipt names
both workloads. An ambiguous or unsupported adapter is reported as unsupported.
A compiled candidate is
`compiled_only`. A passing narrow fixture can be `behavior_only`; it does not
advance the URL workflow. ProcessorCI accepts `qualified` only when the
Wrapper receipt says `qualification_status: fully_qualified`, the required
suite is complete, and `qualification_scope` matches this exact source,
config, candidate and profile. The source-specific directed harness is not a
general proof of all bus traffic or processor instructions.

## Standard Wrapper validation procedure

For each exact source, config, wrapper bundle and bus profile, enumerate the
applicable Wrapper workloads before running them. Run source-plus-wrapper
compilation, the selected adapter transaction workload, and the common
processor load/store workload when a checked execution target exists. Retain
one verdict per workload: `pass`, `fail`, or `unsupported`, with the first
blocking step and raw receipt. A synthetic fixture tied to a different core
or memory topology is `not applicable`; it is not an attempted pass or fail.

The public `validate-wrapper` receipt names its required, completed and
missing suite items and identifies the adapter and processor workloads.
ProcessorCI accepts full qualification only when all required items passed
for the exact candidate. A compiler success, signature, partial event prefix,
historical validation label, or unsupported workload never fills a missing
item. A preflight failure before HDL execution is recorded separately from a
wrapper behavioral failure. For an archived bundle outside public admission,
direct pinned harnesses may supply diagnostic results, but their results must
remain separate from a public qualification receipt.

## Ownership and further reading

Discover owns source selection and frontend evidence. Wrapper owns interface
observation, deterministic connection binding, generated HDL and its
behavioral qualification. ProcessorCI owns exact handoff checks, stage
classification and run history. The neutral schema is supplied by the
Infrastructure submodule.

- [Discover workflow](../../components/discover/docs/how-it-works.md),
  [configuration](../../components/discover/docs/configuration.md), and
  [request-path hint](../../components/discover/docs/dual-request-path-handoff.md)
- [Wrapper workflow](../../components/wrapper/docs/how-it-works.md),
  [commands](../../components/wrapper/docs/commands.md), and
  [qualification limits](../../components/wrapper/docs/limitations.md)
