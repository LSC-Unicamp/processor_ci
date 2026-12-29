# Clarvi neutral include-root candidate — 2026-12-29

The imported correction-5 neutral draft remains at
`configs/neutral-drafts/rvbench-v1.0-correction5-8653260/clarvi.json`, SHA-256
`28f789ff6418dd070eaf8fcab111c3e8380ff6a763067e037aebac58468ee460`.
The separate candidate is
`configs/neutral-candidates/2026-12-29/clarvi-root-include-v1.json`, SHA-256
`c598b46b17a4f781f9e0008d1b80f39413750530f124d2aefb3d2388a71a69e0`.
Its only byte-level change is `source_sets.include_dirs`: `[]` to `["."]`.
The original imported wrapper and catalog selection are unchanged.

The checked Clarvi source root is
`/home/gabcro/Code/Processor_CI/RV-Bench/cores/clarvi` at HEAD
`2b4cb959c98d0b039e1a69cac05b50a8ed8eb89d`, with no tracked changes.
The selected `clarvi.sv` SHA-256 is
`555c7e422059e69a236679a4eed05caa25b49a4dfb97360592686c2549850671`.
It directly includes root files `riscv.svh` (SHA-256
`b3d7d9931beeec0ea472b033adf13b26ea587ad6303fe440ca975cb78dd21505`)
and `clarvi_debug.sv` (SHA-256
`382d5e3c0e9db7831bc643a36f8386aeba84f7a0d8a3b61513f2b8e88cea896e`).
The prior 30-core attempt at
`/tmp/m4-imported-wrapper-30-final-20261228/12-clarvi/attempt.json`, SHA-256
`591d027d6ce2f0e3d11556e12e00d479f534aac310f9b49e22ffca9248869cb9`,
failed to find both includes before meaningful wrapper behavior could run.

Using Wrapper `753eb11aa60ac6963f876e6fced9235afc6b14a5` and Verilator
5.054, a source-only `inspect_project(stage="validation")` admitted project
`97db90bc1d5338729a9b3c1ddab365b4b76119fde6a57d62752b9711a6f7f57f`.
It pinned one selected source and 26 root-include files. A fresh isolated
`_stage_selected_sources` copied the selected source and both required headers
to the checked root include path with matching hashes. This proves the
missing-header staging boundary only. No HDL compile, simulation, processor
workload, or imported-wrapper qualification was run; the candidate remains
unqualified until a new public validation receipt passes.
