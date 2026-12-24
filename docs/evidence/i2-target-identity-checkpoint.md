# I2 comparable execution-target identity

Date: 2026-12-23. The version 1 target-fact receipt now has two digests:

- `digest` checks the complete receipt, including exact core revision and
  source bytes, Discover report, and absolute run-local evidence paths.
- `identity_digest` hashes the embedded `identity_payload`, a stable
  execution-target contract. It includes config SHA-256, generated Wrapper
  candidate SHA-256, Wrapper/Controller/Communication revisions, selected
  source and artifact roles, target fact status/value, and checked non-core
  evidence. It normalizes run-local paths to artifact roles. The two reviewed
  profile files have only their `source_revision` and `source_sha256` metadata
  removed before their semantic hash is included.

The comparable identity excludes the core commit and checked core-source byte
hashes. Those remain in the full receipt and the run's `source_sha`. This lets
two core commits share a target identity when their external binding, target
facts and execution environment remain the same. A changed generated Wrapper
candidate remains **non-equivalent**, even if a reviewer suspects that its
new bytes are functionally similar. A separate review would be needed to
establish that equivalence.

`target_identity_digest(receipt)` checks the full receipt and independently
rehashes the embedded projection without the disposable simulator workspace.
For receipts made before the projection existed, it can reconstruct identity
with a retained profile artifact supplied by role. A source-only replay of the
two completed Pico URL runs did this without compiling or running RTL:

| Public run | Old full target receipt digest | Comparable identity |
| --- | --- | --- |
| `60379dd5a079463ab08a6a663382e951` | `932fbb91fed64f55d54159d4caff566a8fd0bb7b2de0a359932399e11dc890e3` | `1b95947eba68c0e882413c9ed324beedc73ea5f827f1ad59e88fda91c763dedc` |
| `841f89bcc0f14e7c9d3f0dc5baf3161a` | `75afba67c33d1c487ac8b037aac095a3b1b053db21289565d3aef69d3676d909` | `1b95947eba68c0e882413c9ed324beedc73ea5f827f1ad59e88fda91c763dedc` |

The focused tests construct two different checked core revisions and two run
roots with the same target contract. Their full digests differ and comparable
identities agree, including after one run's scratch artifacts are deleted.
Changed timeout facts or generated Wrapper bytes change identity; a modified
embedded projection fails the full-receipt integrity check. This checkpoint
covers target identity only. Per-case package binding, comparison and retention
remain separate I2 work.
