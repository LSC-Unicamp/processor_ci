# I5 specialist handoff and target proposal checkpoint

Date: 2026-12-24. The frozen I5 check identities in
`orchestrator-refactor-gap-analysis.md` remain unchanged. The dated Perf
replay acceptance amendment in `i5-mcp-coordination-plan.md` applies.

The central CLI and optional MCP now share the retained work view, private
specialist session and attachment APIs, and isolated execution-target
proposal API. `plan-work` pages the full saved Tests selection without
removing blocked cases. Each specialist session is bound to its parent run,
source/config digest and component gitlink; attachment re-reads the
specialist's own result. Nothing attached is promoted into the ordinary run.

On VexRiscv URL run `ad57a0e4ca6b4f38b63f16a3e6544a52`, Wrapper commit
`2617fb97348a8b434e15240426c6bc44f5011db5` accepted the pinned Discover
publication report through its MCP. A real MCP client called inspect,
interface observation, bus detection, adapter listing and selection before
render. The private candidate then rendered, compiled, and passed the fixed
behavior oracle. ProcessorCI independently attached validation
`adb46153b191391d1404be9398b8a72b4a9d88d57d63218559fea1ef75287475`
as attachment `9abd711daed285cdf4fcdf1452868868246a673aee7cb1a343d26c72388c0aed`.
The candidate bytes match the selected run's SHA-256
`af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`.
The Wrapper gitlink changed only its MCP argument forwarding; the generated
RTL and renderer did not change. PicoRV32's finite Wrapper revision allowlist
was extended to that reviewed commit while its exact candidate-byte check
remains in force.

The exact Vex direct-memory target proposal
`1d9fd0fd3d401f6254c74112c0e4d1aefada8ad175cff77b6ec78e113dfba33a`
passed its one bounded RTL probe with checked reset PC `0x80000000` and
retained target identity
`cf954efea191543fe0433af5d495366857fbaf0ee816684072eba7dcb0f267a1`.
Conflicting reset-PC proposal
`a9a8ae8529baa622047a05ebc1d802beca187a5c53b3f4f4fb14331c88d8fe69`
was rejected before compilation. Reading a proposal rechecks the full target
fact digest, identity digest, probe report and saved compile/run log hashes.
This is an isolated requalification of one directed case, not general target
discovery or an automatic replacement of the selected run.

The retained earlier Vex ASIC job
`47b6c1d8f55d697182aa4b48a26febb24292111e6b68812ef7ebcd9c6b25deee`
classified the first ASIC synthesis failure as `memory_size_limit` at
`SYNTH_MEMORY_MAX_BITS`. Its normalized failed result was attached as
evidence only. A real Perf MCP replay request against the unchanged catalog
returned typed `unreviewed_replay`; no memory candidate catalog has been
reviewed for this Vex job. No replay was launched or counted as validated.
The retained Vex Perf selection records no `memory_profile_digest`; Perf's
reviewed memory replay gate requires a pinned nonempty before digest. A
candidate would require specialist-owned catalog and gate work before this
run can supply an admitted memory replay.
The new URL run selected both available FPGA metrics targets and the ASIC
target; its ASIC stage also failed, with a separately recorded execution
resource diagnosis. This is a target outcome, not a change to the selected
source or Wrapper candidate.

The coordinator also has an `attach-perf-replay` boundary for a separately
catalogued ASIC replay. It rechecks the parent job, candidate catalog, Perf
plan and result, and Perf's saved reviewed replay admission before retaining
an attachment. A focused mutation control rejects catalog drift. This adapter
has no real Vex replay receipt to attach yet; its passing synthetic contract
test is not a substitute for a specialist execution.

An in-process central MCP client read `inspect_run`, paginated `plan_work`,
`list_unresolved`, and the target candidate with exactly the same JSON as the
service for the new Vex run. Focused coordination, target, scheduler, result,
and onboarding checks passed. Historical run comparison is
`non_equivalent` because the Wrapper component pin changed. The old root
scripts and README examples were inventoried as compatibility commands: they had
different config and output contracts from the URL CLI, and their documented
callers have not been replaced by an equivalent entry point.
At I5 closure, the inventory found `config_generator.py` called by
`utils/run_all.py` and `utils/run_experiments.py`; the root `main.py` was the
documented manual FPGA command, `jenkins_generator.py` retained its Jenkins
output contract, and `simulate.py` and the other `utils/` scripts were manual
tools. The later [artifact cleanup](../decisions/repository-artifact-cleanup-2026-12-24.md)
removed the development `utils/` scripts and generated outputs. It retained
the root entrypoints where URL caller/output parity was absent. The subsequent
[repository layout decision](../decisions/refactored-repository-layout-2026-12-24.md)
removed those entrypoints under explicit user direction.

A second full Vex URL run `a63956b9cae947d8a7fa133bb0c6765f` completed
with `fastmcp` deliberately absent from Python imports. Its selected source,
config, target digest, Wrapper candidate, two FPGA targets, one ASIC target,
Tests status and overall failed status matched the MCP-available run. Both
retained the ASIC failure rather than selecting the private target proposal.
The existing scheduler tests verify interrupted attempts remain separate and
recoverable; CLI `status` and attachment reads work after a new process starts.

Closure review: the two Vex URL runs are `comparable` with no identity reasons
for mismatch; a fresh CLI process read the terminal run, validated Wrapper
attachment and target proposal. `plan-work` retained all 131 selected Tests
cases across pages. The scoped coordination, result and scheduler suite passed
22 tests and 13 subtests, including an interrupted worker whose next attempt
passed without overwriting the earlier receipt. The ordinary run still
reports its ASIC failure.

Under the dated amendment, the real Perf MCP `unreviewed_replay` response and
attached classified original job satisfy I5's bounded replay disposition.
The central CLI and MCP both return `status: unsupported`, reason
`reviewed_candidate_catalog_required`, and Perf diagnosis
`memory_size_limit` for that exact original job; they returned identical
records in the final parity check.
The Vex memory candidate remains unsupported until a specialist catalog is
reviewed. No replay result was represented as validated. Both frozen I5
checks are closed for the current URL integration scope.

The later [repository layout decision](../decisions/refactored-repository-layout-2026-12-24.md)
removes the historical root workflow under explicit user direction. That
cleanup does not change this I5 run evidence.
