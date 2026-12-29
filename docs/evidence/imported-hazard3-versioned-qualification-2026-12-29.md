# Hazard3 versioned wrapper qualification — 2026-12-29

The separately versioned `wrappers/candidates/2026-12-28/Hazard3` bundle passed
Wrapper's public imported validation on its exact bytes. The correction-5
bundle remains unchanged and keeps its failing delayed-response receipt.

The selected neutral config SHA-256 was
`a1f145d8aeeee238be5a6bc497d6ad37d562e3dbd1038187677589cb34dbf98f`;
the checked core HEAD was `5b3a34f6955e50e03bdcb964201c91462f7078c3`.
Candidate HDL SHA-256 was
`88d82a50f482f33744be8107e301bc3d012fd8c7b627a4704903c38548fcbb5f`
and public bundle SHA-256 was
`01aeb29878f4f4b7807eab3c49da214fbfeb350d6e8062e2c25ef7aed4051fc6`.
ProcessorCI was `c72be53` and Wrapper was `5acbfc8` for this run.

The public `inspect-project` and `validate-imported` steps both returned zero.
The exact public attempt JSON is retained at
`/tmp/m4-hazard3-versioned-qual-20261228/attempt.json`, SHA-256
`9297adcbc778e22b3e14f4cd47b08cc8b2dd906c7662f31d63a2c40468e34b9f`.
The validation JSON SHA-256 is
`8c3d423eae1cf582dc10e39a0b47d651c96fe2b28768e7ba69d5096290d78086`.
It reports all four required suites complete: source/bundle integrity, core
compilation, ordered processor load/store/completion, and delayed Wishbone
response. The delayed workload checked eight accepted events and eight paired
completions through the unique completion write, with 24 stalled samples; its
full 4000-cycle trace had 398 accepted events, 390 after completion. The
public attempt took 19.655 seconds, peaked at 358,940 KiB process RSS, and
the Wrapper-reported temporary scratch was 10,796,057 bytes.

This is a current qualification of this exact candidate bundle, not an M3 or
M4 measurement. Its `bundle.json` retains `validated=false` to keep the
prequalification input bytes pinned; the separate public receipt is the
qualification evidence. The amended 30-core M4 intake pins the newly
qualified HDL separately from the immutable correction-5 cohort.
