# Hazard3 imported-wrapper request-hold candidate — 2026-12-28

The correction-5 imported bundle remains unchanged at
`wrappers/rvbench-v1.0-correction5-8653260/cores/Hazard3` (HDL SHA-256
`fff7fdc7d07b51bec203cd0baabbd5c9740ec7957924b979c53f839359f14ac5`).
This separately versioned candidate is
`wrappers/candidates/2026-12-28/Hazard3`; its only HDL change selects the
existing AHB adapter `HOLD_SINGLE_REQUEST=1` option. The new HDL is byte-for-byte
the previously tested temporary candidate, SHA-256
`88d82a50f482f33744be8107e301bc3d012fd8c7b627a4704903c38548fcbb5f`.
The candidate `bundle.json` explicitly says `validated=false` and has SHA-256
`5f4d67a27dc4a3371e3504b438acacfe95124dfbf6ac3cb138db5f61992bbe8f`.
The HDL retains five pre-existing trailing-space lines from correction-5 so
that its exact tested byte hash is preserved; the only semantic edit is the
adapter parameter selection.
The public Wrapper bundle reader selects one SV top and computes an exact
bundle SHA-256 of
`01aeb29878f4f4b7807eab3c49da214fbfeb350d6e8062e2c25ef7aed4051fc6`.

The selected neutral Hazard3 config SHA-256 is
`a1f145d8aeeee238be5a6bc497d6ad37d562e3dbd1038187677589cb34dbf98f`,
and the public project ID is
`6528491a9092b9249e25834fc0f93a4f4114df0795266f59f0468020e2a616f7`.
One earlier public check of the **temporary** bundle on corrected Wrapper
`3608376` passed all four selected suites, with validation JSON SHA-256
`64a4affdb0132c3a95791e6e211b9ac79b172168020f3f70a30c442aed673d8e`,
18.82 seconds, 359,732 KiB peak RSS and 10,796,057 scratch bytes. Its HDL
SHA matches this candidate, but its metadata and exact bundle SHA differ.
That result supports the HDL correction; it is **not** a qualification receipt
for this versioned bundle. The earlier Wrapper result also counted 398 full
trace events as `accepted_events` while checking eight completions through
the workload cutoff. A source-only follow-up distinguishes those counts; the
versioned rerun should use that corrected receipt code.

Next, run public `inspect-project` on the same selected neutral config/source
and `validate-imported --bundle-dir wrappers/candidates/2026-12-28/Hazard3`
under the corrected Wrapper revision. Pin the source HEAD, config bytes,
candidate HDL and bundle SHA before and after the run. Only after all four
public suites pass for this exact bundle should a separate amended M4 cohort
row select its path and SHA. Do not replace or rewrite the original 30-core
receipt or the correction-5 catalog. No M3 or M4 observation is admitted here.
