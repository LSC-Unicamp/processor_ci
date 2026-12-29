# Risco-5 latched-request v2 candidate — 2026-12-29

This is a new, **unqualified** imported Wrapper candidate. The correction-5
wrapper and the first versioned candidate remain unchanged. Neither the M4
fixed-30 cohort, frozen checks, nor golden CSV changes here.

The selected source checkout is at
`12a570c7124f5f78f2c9513248f8e6bd85137068`. The imported correction-5
wrapper SHA-256 is
`7d803bf2c61b8617d5d0eded0ba1343de34dbd8d62cea1782349ba90387869f8`;
the first versioned candidate SHA-256 is
`e2e018dac490825e6dd47b67182b8059472a933f89eb9714067cdcf839a2afb1`.
The exact first-candidate public attempt is
`/tmp/m4-risco5-prefix-diagnostic-20261229/attempt.json`, SHA-256
`82bc8a7fe8a264b0bf18ba21def9d45c0c931ea07bb84d39e345dfcf4349209b`.
Its delayed stdout SHA-256 is
`20d69c11724dbf01a1ff48dcbfed36ffc1cb6dfab619f5753e2665f0b35f304a`.

The bounded retained trace gives a specific first mismatch. The first
candidate presents a read at byte address `0x100` at cycle 40, but CORE
address changes to `0x8` at cycle 42 before ACK; the accepted read is `0x8`
at cycle 46. It presents a write at `0x104` at cycle 64, then changes to
`0x11` at cycle 66 before ACK and accepts a write at `0x11` at cycle 70.
The source control waits for `memory_response`, but its externally mapped
address and payload are not guaranteed stable while it waits. The first
candidate's baseline still passed the selected program, while the delayed
accepted sequence failed. This is a Wrapper request-hold defect, not a reason
to relax the workload oracle.

The v2 bundle at `wrappers/candidates/2026-12-29/Risco-5-v2` captures one
raw read/write request into registers, drives external CYC/STB only while
that request is pending, and holds address, write enable, data, and byte
select through its ACK. It gates the response forwarded to Core by pending,
retains returned read data for `VALIDATE_FETCH`, and permits the next request
after the prior operation/address changes or the raw request drops. This
still supports only one outstanding request and the selected 32-bit full-word
workload. The v2 HDL SHA-256 is
`d30e12fac4878c941a8dedb38787d71dbdaea59b3ddd0c95bdf64f0f853088f2`;
the exact three-file bundle digest is
`9788443d94ee8fbd6ca502349b04abc4bd59da92240836938e3b537a635dd61e`.
Its metadata keeps `validated: false`.

Only source and byte-pin checks have been run on v2. A separately coordinated
public validation must compile this exact bundle, execute both baseline and
delayed workloads, and inspect the first mismatch and response monitor before
any qualification or cohort pin change.
