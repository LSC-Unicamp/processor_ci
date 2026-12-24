# URL-only onboarding checkpoint

Date: 2026-12-23. This records the first executable slice of the
[orchestrator refactor plan](../orchestrator-refactor-gap-analysis.md).

## Implemented

- `python -m processorci add https://github.com/OWNER/REPO` accepts one plain
  GitHub repository URL, resolves the tracked branch to an exact commit, and
  creates an isolated checkout. Tracked submodules are fetched recursively to
  their recorded gitlinks under a bounded operation. Missing Git LFS objects
  or unavailable submodules produce a classified source block. A subsequent
  push keeps the earlier checkout and the admitted config identity.
- Eight hosted components are Git submodules at explicit reviewed gitlinks:
  Discover, Wrapper, Inspector, Perf, Tests, Controller, Communication and
  Infrastructure.
  The command checks gitlink/checkout equality before using a component.
  Infrastructure owns the byte-verified configuration contract package. Every
  new run records its Infrastructure gitlink and package manifest digest.
- Discover runs through its public JSON CLI in an isolated directory. The
  adapter checks its exit/status, report source revision, clean/reusable
  source facts, candidate identity and canonical config digest. A frontend
  pass with no published config cannot advance to Wrapper.
- A later core commit keeps the admitted config bytes and original report.
  The new Discover public `revalidate` command replays their exact selected
  frontend job on the clean new checkout and emits a separate source-pinned
  receipt. ProcessorCI checks the receipt, frontend log hash and both input
  digests before advancing. Unsupported revalidation profiles remain blocked.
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
small local Git remotes and a fake CLI where appropriate. An initial real
Discover run on `https://github.com/YosysHQ/picorv32` at source SHA
`ef203c2b0a3fb793280f5114941416c425c5b461` stopped at
`candidate_limit`: `picorv32_wb` linted successfully, but unavailable FuseSoC
cleared the final validation decision. The isolated Discover correction
`efba484` admits only a plain one-file CAPI default when FuseSoC is absent,
records the actual frontend defines, and keeps the CFG-02 source set proposal
separate. Its real public CLI run and ProcessorCI adapter repeat both return a
validated config with SHA-256
`1f2103078db821976b51b1920b1222e2da6b37143d31e71061f2c48cc6cb63de`.
The correction entered Discover `main` at
`82b0a7eb7cf3908a44de4fac792d0f42255108e1`.
Discover follow-up `cc07a36` adds public unchanged-config revalidation and
`e6ff62d` classifies malformed inputs as input errors. A real
PicoRV32 replay from the pinned SHA above to disposable successor
`8276b5347aa95960145c8949ed3c58eaf40a0c2e` passed; ProcessorCI's adapter
independently accepted its output. This covers one plain CAPI Verilog/SV lint
job and does not establish CFG-02 consumer parity, generated-source replay,
VHDL replay or runtime behavior.

At this earlier checkpoint, the local `processor_ci_configuration_contracts`
repository had no remote. ProcessorCI temporarily carried the tracked package bytes from
upstream commit `385b71ef80456d7bf30145f9d616eb41087da255` under
`processorci/vendor/configuration_contracts`. A hardcoded manifest digest
`b8d026c0035ee450575f65122fe9f53c8f7ccb8f39d5740d13ddb8dbabe6b9a6`
checks all twelve package and schema files before a URL run. Discover and
Wrapper receive only that explicit package root on `PYTHONPATH`; a sibling
checkout or inherited `PYTHONPATH` cannot supply the contracts. The run
receipt records both the upstream revision and vendored manifest digest.
The later Infrastructure migration below supersedes this temporary ownership.
With the seven previously pinned `main` components, a public PicoRV32 URL run
on 2026-12-23 passed source preflight and reached Discover. It then stopped at
`candidate_limit` because the pinned Discover gitlink predates the isolated
publication fix. Its retained run `1658a4fe78944a41af48a79f312b08ac` in
`/tmp/processorci-vendor-url-check-20261223` records both contracts identities.
Discover and Wrapper `main` are now pinned at
`82b0a7eb7cf3908a44de4fac792d0f42255108e1` and
`418d772d13147cdb8ac28eb300db12a8a8dfcbeb`, respectively.

An isolated VexRiscv integration run exposed a neutral-job handoff error:
retaining Discover's config as `core.json` changed the filename away from its
`config_key`, so Wrapper rejected it before inspection. ProcessorCI now keeps
the admitted Discover filename alongside its byte digest. The subsequent run
reached Wrapper rendering on the current VexRiscv source, but candidate
compilation stopped at Wrapper's 12 GiB available-memory preflight while other
host synthesis jobs were active. This is a resource stop, not behavioral
qualification by the production submodule pins.

A fresh isolated URL run then used the exact feature commits Discover
`82b0a7eb7cf3908a44de4fac792d0f42255108e1` and Wrapper
`418d772d13147cdb8ac28eb300db12a8a8dfcbeb`, with the administrator's
digest-pinned offline Vex generator profile. Its retained receipt is
`/tmp/processorci-url-vex-integration3/state/runs/fc903f8a3caf4de4b4500fb66512b6cc/receipt.json`
at SHA-256 `a3a5dee3c6396b0aac2da20266337b2067e790f524fdebf3ccdaf88a7c1af65d`.
The URL fetch selected VexRiscv `baf7dc82f855eddaf5b0a20a6802c526f127e38a`;
Discover linted its freshly generated RTL, and Wrapper's nine public steps
reached `qualified`. All four selected Wrapper suite elements are complete for
config digest `606bd738dfdf43c11a5b94308085596cbc5e88626089d1de6a1e8c96a7627a0b`
and candidate digest `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`.
ProcessorCI's overall run remains `blocked` at Inspector, Tests and Perf,
which this slice has not integrated. This earlier run used a temporary
component root; the same Discover and Wrapper commits are now on `main` and
selected by the parent gitlinks.

The first rerun through those production gitlinks selected the same VexRiscv
source commit and reproduced the admitted config digest. Its run
`b86fc165575e493fbc11700d41eb88c7` retained receipt is
`/tmp/processorci-url-vex-integration3/state/runs/b86fc165575e493fbc11700d41eb88c7/receipt.json`
at SHA-256 `5db0cd2f2b9b8712c8d24a2bc39d41654f1aa7d8caba64afdd2ef5089e20c3b7`.
The same-revision generated-source retry passed Discover and reproduced the
candidate digest, but Wrapper's `compile-wrapper` returned `input_error` with
`workflow memory preflight failed`. Two unrelated OpenROAD jobs held the host
below Wrapper's existing 12 GiB available-memory threshold. This run does not
replace the earlier successful isolated behavioral receipt; production-gitlink
behavioral qualification remains to be rerun when the resource gate admits it.

After the unrelated routing jobs finished, the same public URL command ran
through the production Discover and Wrapper gitlinks. Run
`cb5781c4604a4573959212a3907ed594` retained receipt is
`/tmp/processorci-url-vex-integration3/state/runs/cb5781c4604a4573959212a3907ed594/receipt.json`
at SHA-256 `ca85db1fee126d25ee3bdeb1072dcb35d675a4aa8b31f70de787a196697659ae`.
Discover republished the same config digest from the same VexRiscv commit;
Wrapper compiled the same candidate and passed all four required suites in
its nine public steps. ProcessorCI records `fully_qualified` for this exact
`vexriscv-wishbone-dual` candidate. The overall receipt is `blocked` only at
Inspector, Tests and Perf, whose execution adapters are not yet integrated.

After a same-revision resource stop, generated RTL left in the isolated source
checkout formerly prevented the next fetch. ProcessorCI now preserves that
checkout and prepares a fresh one for the retry. It reruns Discover only for
the same generated source revision, checks the new config digest and generated
output, lineage, and tool pins against the admitted run, then resumes Wrapper.
A focused retry and output-drift rejection passed. New upstream commits still
need their own reviewed generated-source revalidation path.

For a generated source that needs offline host tools, the administrator may
place `admin/generator-profiles.json` under the selected state root. This is a
deployment input, not a field in a core repository or a second user command
argument. Each entry names an exact canonical GitHub URL, exact fetched commit,
reviewed top, candidate bound, absolute tool-manifest path, and manifest SHA-256.
For the checked VexRiscv run, the single entry has repository
`https://github.com/SpinalHDL/VexRiscv`, revision
`baf7dc82f855eddaf5b0a20a6802c526f127e38a`, top `VexRiscv`,
`max_candidates=1`, and manifest SHA-256
`a025e74f1a074753c3b4d9b252519566928e8ac672cb4c2db71f9dd5d089f2bd`.
The manifest path is a host provisioned path to the reviewed offline Java,
SBT and Maven bundle. ProcessorCI verifies the manifest bytes and executable
hashes before use, copies the manifest into the isolated Discover attempt,
and records the catalog and manifest digests in the Discover receipt. An
absent catalog keeps the ordinary Discover route; a changed selected profile
fails closed. A generated neutral config passes its admitted Discover report
to Wrapper so the generated RTL digest can be checked independently. Exact
Wrapper qualification and generated-source revalidation remain separate
requirements; this catalog alone supplies neither.

Wrapper's pinned `main` workflow compiles selected candidate wrappers and
admits behavioral qualification only for exact source, config, report,
candidate, and program evidence. It reports the required, completed, and
missing suites and carries checked neutral Verilator defines and warning flags
through port observation and candidate compilation.
ProcessorCI's adapter checks the validation receipt's source, candidate,
compile and profile identity and admits full qualification only with a
complete suite. A direct pinned PicoRV32 handoff passed all nine public steps
and qualified one exact config, source revision, generated candidate and
program: 50 Wishbone responses reconciled with 50 accepted events, with the
checked instruction and masked data accesses. Its validation receipt is
`/tmp/processorci-url-wrapper-behavior-check/state/processorci_steps/08-validate-wrapper.json`.
The original direct PicoRV32 checks used a local, unpinned contracts checkout;
the vendored contracts and selected main gitlinks need their own final URL run.
These exact qualifications do not establish behavior for arbitrary GitHub
cores, which need their own route protocol suite and selected execution target.
Inspector's typed ISA
handoff, all ISA-matching test selection, execution-target construction, Perf
jobs and automatic push reconciliation are further integration work.

At the first downstream handoff checkpoint, the `main` gitlinks still preceded
important component work: Tests at
`38ffbe0d26068639fa54022d84ad854318c27df1` has no packaged directed,
ACT4 or riscv-dv catalog, and Perf at
`ea32516311f9b8905d0432eaaaab95b3cd3a4084` has no selected-job service.
Their later local branches cannot be treated as `main` submodule revisions.
Those capabilities need to reach reviewed component `main` commits before
ProcessorCI can wire the full default workflow under the requested pinning
policy.

## Pinned downstream handoff preflight

ProcessorCI now records separate, source-pinned Inspector, Tests and Perf
handoffs after a fully qualified Wrapper result. Inspector's selected `main`
still emits `isa: Undetected` and has no checked-ISA command; none of its
available remote branches supplies one. The adapter checks the source,
config, generated wrapper and Inspector gitlink and returns `unsupported`
without guessing an ISA. Tests' selected `main` can inventory hash-pinned
directed basic files (43 cases for `rv32i`), but cannot select ISA-matching
cases without a checked ISA, and lacks complete ACT4/riscv-dv catalogs and a
general execution-target API. The newer Tests integration branch has useful
commands but its complete handoff work is not committed or pinned to `main`.
Perf requires a reviewed stage/target profile beyond the neutral core config;
its selected `main` has no neutral selected-job receipt interface. The adapter
records the missing profile and refuses to present a legacy command as a
selected Perf result. No frozen checklist or component gitlink changed.

The real URL rerun after these handoffs used VexRiscv source
`baf7dc82f855eddaf5b0a20a6802c526f127e38a` and the same admitted config
and candidate digests. Its run `434c8c53f0ee4151aef8bfe1af35eef2` retained
receipt is `/tmp/processorci-url-vex-integration3/state/runs/434c8c53f0ee4151aef8bfe1af35eef2/receipt.json`
at SHA-256 `52c30308b086f68815b5e9271eb29ab0967df7141b3f3f3fac617c56f18a353f`.
Discover and Wrapper passed; Wrapper remained `fully_qualified`. Inspector is
`unsupported`, Tests is `blocked` with missing ISA, package and target facts,
and Perf is `blocked` for its missing selected profile. The aggregate result
remains `blocked`, with each boundary visible in its own stage receipt.

## Latest committed Tests and Perf integration branches

The next URL integration pins the latest **committed** Tests
`riscv-dv_integration` revision
`adb5029e0a8be5593b0080f5aebb9f50f54ce089` and Perf
`refactor/perf-neutral-mcp-roadmap` revision
`8207ddfb3e2b839d11d3e3f3f8909f8d7450fd62`. These are branch gitlinks,
not `main` claims. The two local Tests commits were pushed so the selected
gitlink can be fetched; its separate, extensive uncommitted worktree was not
copied into the submodule. Tests' five nested submodules were initialized at
their recorded gitlinks. Inspector stays at its earlier `main` pin and is
explicitly deferred in this integration.

Tests now requires a checked ISA or an explicit source-backed assumption with
an exact evidence-file digest. An optional host catalog under
`admin/test-isa-profiles.json` selects the latter only for an exact repository
URL, source revision and admitted config digest. It is labeled
`source_backed_assumption`; changing the selected source file or config fails
closed. The branch adapter hashes committed directed basics and published
riscv-dv example manifests and exposes ISA-matching source cases requiring
build. It reports missing generated ACT4/full riscv-dv catalogs, unconfigured
extension groups and target facts instead of treating that inventory as an
executed test suite. A VexRiscv pilot catalog uses the selected generator's
byte-pinned Scala source to assume `rv32im_zicsr` for selection only; no ISA
behavior is claimed.

Perf's new selected-job CLI can plan an administrator-chosen ASIC, FPGA metrics
or FPGA hardware job. ProcessorCI publishes a separate immutable Perf view of
the admitted neutral config with the exact fetched `source_revision` added;
the original Discover config bytes and digest stay unchanged. An optional
selection under `admin/perf-selections/<owner>/<repo>.json` must pin the URL,
source/config/Perf revisions, derived config digest, stage, target and Perf
catalog bytes. The adapter invokes only the public bounded `plan` command,
checks its returned input receipt and retains the argv, stdout, stderr and
plan. Without a reviewed target selection, Perf remains blocked; no board or
PDK is guessed and no synthesis starts.

The public VexRiscv URL command was rerun against these gitlinks after the
host's unrelated routing load released the memory needed by Wrapper. Run
`500b4273694c4e20ba73f8904bc31f91` retained receipt is
`/tmp/processorci-url-vex-integration3/state/runs/500b4273694c4e20ba73f8904bc31f91/receipt.json`
at SHA-256 `28c793a3bda128051b19546411f775612ba87ad58b0adb1f0531687edfad79b8`.
Discover passed and Wrapper remained `fully_qualified` for the exact source,
config and candidate. Inspector is `deferred`. The source-backed ISA assumption
`rv32im_zicsr` selected 57 hash-pinned directed basic cases, 27 advanced source
cases that still require build and zero of the two saved riscv-dv manifests.
The Tests stage is `blocked` because the branch lacks a complete committed
ACT4/riscv-dv package catalog and checked execution target. Perf is `blocked`
because no reviewed stage target was selected. Its derived source-revision
config was retained separately; no Perf synthesis ran. The aggregate remains
`blocked` with each missing capability and exact component pin in its receipt.

## Finite Tests catalog and default Perf stage matrix

The selected Tests gitlink now points to reviewed branch
`codex/url-finite-catalog` at `e03aa577e36dfb1b441f32a608553561eeff8e84`.
Its committed catalog contains 47 ACT4 RV32 I/M packages and two saved
riscv-dv packages. The catalog validator checked all 49 package digests,
target facts and saved companion artifacts; the ACT4 producer also completed
47 Sail reference executions and host checks. These are available test
packages, not DUT results. ProcessorCI matches package ISA to the selected
source-backed ISA assumption and retains each manifest digest. A reset PC,
memory loader, tohost observer and time bound still have to match an admitted
execution target before ProcessorCI may execute a package.

The selected Perf gitlink now points to reviewed branch
`codex/perf-generated-lineage` at
`f1311f87a4e86b2f00aae7e70f47d52c23c47a75`. Its input resolver admits
generated Verilog only when a selected job pins Discover's reusable report,
canonical config digest, source revision, generator provenance and exact
generated-file hashes. Ordinary tracked-source receipts retain their previous
format and digest.

Every qualified URL job now expects both `fpga_metrics` and `asic`. The host
inventory `admin/perf-targets.json` lists reviewed selections for an exact
core, stage and target; each selection pins the URL, source revision, admitted
and derived config hashes, Perf gitlink and selected Perf catalog. ProcessorCI
plans and runs each selected target through Perf's public `plan`, `start`,
`status` and `result` commands, preserving the native receipt and raw logs.
The inventory may also list multiple `fpga_hardware` targets; when the future
platform publishes available boards, each listed board is a separate job.
No board is inferred from the core URL. If either required default stage has
no reviewed target, its own receipt says `blocked` rather than reporting an
unrun measurement.

VexRiscv's Discover source and generated RTL pass the new Perf input-admission
check. The current Perf profiles and catalogs are PicoRV32 specific; they do
not select an FPGA metrics board/clock or ASIC platform/constraint for VexRiscv.
Those two target selections remain to be reviewed and published before its
Perf jobs can execute. Inspector remains deferred by the integration scope.

The first URL rerun with these two gitlinks is
`5a24ee9d328b48acb58138bf7e4eaad1` under
`/tmp/processorci-url-vex-integration3/state/runs/`. Discover and Wrapper
passed, and the wrapper qualification was `fully_qualified`. The pinned
`rv32im_zicsr` source assumption selected 47 ACT4 packages from the finite
catalog; the two saved riscv-dv packages require Zifencei and were not selected.
Tests remains blocked on target execution facts. Both `perf_fpga_metrics` and
`perf_asic` have separate blocked receipts because no reviewed Vex target is in
the host inventory. No synthesis was represented as a pass. The exported
receipt `/tmp/processorci-url-vex-catalog-run.json` has SHA-256
`e7e30b201d083d06553ebc4481539fd6acff5bd0d4ce23a61aa989ad9989bec1`.

## Automatic host target selection and VexRiscv rerun (2026-12-23)

ProcessorCI now derives candidate Perf jobs from its admitted neutral config and
the compatible target profiles whose tools are present on the host. It records a
run-specific inventory, the selected profile and catalog hashes, unavailable
reasons, exact tool commands, native Perf receipts, and bounded artifacts. The
supported built-in targets on this host were Colorlight i9 ECP5 through
Yosys/nextpnr, Nexys4 DDR through Vivado 2024.2, and ASAP7 through the pinned
ORFS Docker image. Optional host inventory rows can add supported profiles;
unavailable targets do not block targets that can run. FPGA hardware still needs
a board-level top and pin binding.

The resource-gated VexRiscv URL run `2a1b1feb8e9a4840b30851b539709f3a`
has its retained receipt at
`/tmp/processorci-url-vex-integration3/state/runs/2a1b1feb8e9a4840b30851b539709f3a/receipt.json`
(SHA-256 `3038a6cfc09b80914ff814cbb24bf78b042c722696b51e2c9a58d1778e55caa3`).
Discover and Wrapper passed. Tests selected its finite packages but stayed
blocked on execution-target facts; Inspector was deferred. All three host Perf
targets were planned and executed. The ECP5 report recorded 3,390 logic cells,
1,688 flip flops, eight block RAMs, and 79.69 MHz available FMAX against a
25 MHz target. The Vivado report recorded 1,516 total LUTs, 1,139 flip flops,
one RAMB36, eight RAMB18, four DSP blocks, and 105.90 MHz FMAX against a
100 MHz target. Both tool commands completed, but their generic Perf results
are `partial` because the stronger typed metric inspection is not wired into
this route. These numbers are raw target reports, not a qualified cross-target
comparison.

The ASAP7 job reached synthesis and failed with `Synthesized memory size 4096
exceeds SYNTH_MEMORY_MAX_BITS`. Its raw stdout and stage receipt are under the
retained Perf job `e880fff89a7f4e52e313c9440fc2ad2bc05ae6babcfc21042c686b5ef5fec413`.
The aggregate URL result is `failed` because a selected ASIC job failed; target
discovery and both FPGA tool runs completed. The exported result is
`/tmp/processorci-url-vex-auto-perf-final.json` (SHA-256
`bab3cd4a0c83ae7a4a1194232abc62684910ad9f895a114de5b1f955aa354f06`).

## Infrastructure owns the neutral contracts (2026-12-23)

The neutral package and its 12 source/schema files moved without API changes
from standalone revision `385b71ef80456d7bf30145f9d616eb41087da255`
into `processor_ci_infrastructure` commit
`92bab5f2548ef77c9fc1b2388801e39218958332`. ProcessorCI pins that
hosted Infrastructure commit as its eighth gitlink and checks package manifest
SHA-256 `334e3b2239122b213e6c159b7fadf18c198d1c4e1edb1c7daca3a39814cbad63`
and every package file before a handoff. It no longer carries a private
package copy. Infrastructure `main` now points to this commit, and the
ProcessorCI submodule follows `main`.

The Infrastructure package's 45 contract tests passed, and an isolated wheel
build contained all seven Python modules and five schemas. ProcessorCI's full
27-test suite passed, and a direct gitlink/package import probe resolved the
API from `components/infrastructure/src`.
The earlier VexRiscv Perf run above predates this ownership change; no new
full URL result is claimed by this checkpoint.

## Discover top selection at the URL boundary (2026-12-23)

`processorci add URL` leaves top selection to Discover and records its chosen
top together with the attempted and untried candidate tops from the retained
Discover report. `processorci add URL --top MODULE` forwards one requested top.
Discover may try another top after that request fails; ProcessorCI blocks config
promotion if the selected top differs from the request and retains the report
for diagnosis. A later request for a different top cannot silently replace an
already admitted config; it needs a separate reviewed config version. A pinned
offline generator profile still constrains the generated top it can prepare.

## Infrastructure main and URL rerun (2026-12-23)

Infrastructure `main` was fast-forwarded and pushed to
`92bab5f2548ef77c9fc1b2388801e39218958332`. ProcessorCI now follows
`main` for its Infrastructure submodule at that same gitlink. The no-`--top`
VexRiscv URL run `2e63010946124626b83385dbb5f5cc28` selected `VexRiscv`
automatically and retained `candidate_top_modules=["VexRiscv"]` in its Discover
stage. This pinned Vex generator profile limits Discover to that one candidate;
ordinary unpinned discovery retains its attempted and untried top candidates
within the configured candidate limit. An explicit `--top` request is checked
against the selected result before config promotion.

The retained receipt is
`/tmp/processorci-url-vex-integration3/state/runs/2e63010946124626b83385dbb5f5cc28/receipt.json`
(SHA-256 `312e9b7a2e60b09f65df3476df69ed7daf4b8b95273e49df619ca5ed5fc40166`).
Discover and Wrapper passed; Wrapper was fully qualified for the selected
candidate. Inspector remained deferred and Tests blocked on execution-target
facts. ECP5 and Vivado each produced a target report but their native Perf
results remain `partial`; ASAP7 failed synthesis at `Synthesized memory size
4096 exceeds SYNTH_MEMORY_MAX_BITS`. Therefore the aggregate URL result is
`failed`, not a qualified all-stage pass. The exported JSON at
`/tmp/processorci-url-vex-infrastructure-main.json` has SHA-256
`ab752a88275f7766d64fd00b3c550ed881a55c2023319dab503ee90291fdc3a9`.
