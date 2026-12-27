# Discover audit of the 202 neutral migration drafts

The input is the sealed RV-Bench correction 5 catalog and the 202 neutral v1.2
drafts at `configs/neutral-drafts/rvbench-v1.0-correction5-8653260/`. The
source checkouts are `RV-Bench/cores/<folder>` on this host. All 202 checkout
HEADs match their catalog source revisions. The audit uses the pinned Discover
`validate-config` command on clean, directly supported inputs; its full
[per-config report](report.json), [CSV](summary.csv), and
[raw logs and receipts](discover-logs.tar.gz) are saved here. The archive SHA-256
is `9d367a8a89606605c277025083a1871405b912223c6077c904e2910fa18e112d`.

| Result | Configs | Meaning |
| --- | ---: | --- |
| Neutral schema and source projection checked | 202 | The migrated documents load with the pinned Infrastructure contract. |
| Eligible for current direct Discover lint | 73 | Clean, direct source set within current frontend limits; no pending preparation recipe. |
| Discover lint passed | 67 | The **draft as submitted** compiled; historical option and behavior equivalence is unproved. |
| Discover lint failed | 6 | See the exact first errors and follow-up below. |
| Direct lint not run | 129 | Preflight identified source, preparation, checkout, or validator-scope blockers. |

Preflight reasons overlap. The report lists every reason for each config:

| Reason | Configs | Next work |
| --- | ---: | --- |
| Historical patch requires reviewed preparation | 79 | Publish the byte-pinned patch recipe and validate a prepared, clean source tree. |
| Generator preparation requires review | 44 | Reconstruct and pin generated sources and tool inputs. |
| Selected RTL source unavailable | 44 | Resolve the path after preparation; all 44 also have a preparation blocker. |
| Include directory unavailable | 6 | Restore or generate the selected include tree. |
| Checkout dirty | 15 | Use an isolated clean checkout at the locked revision. |
| Current Discover 128-source direct limit | 15 | Use a reviewed larger/processed job or extend the validator. |
| Mixed or unsupported source suffix | 10 | Classify headers and frontend inputs before lint. |
| Non-`work` VHDL library unsupported | 5 | Use a library-aware GHDL job. |

The 129 not-run configs partition by first actionable category into 79 patch
preparations, 27 other generator preparations, 14 dirty checkouts, 5 source
count limits, 3 VHDL library jobs, and 1 frontend classification. The CSV names
every config; the JSON contains the exact missing paths, original option
values, source pins, receipt hashes, and diagnostic excerpts.

## Six direct-lint failures

| Config | First failure | Disposition |
| --- | --- | --- |
| Baby-Risco-5 | `PROCASSWIRE` on `byte_enable` | Legacy `-Wno-PROCASSWIRE` is absent. An option-only probe passed. |
| KianV | Undefined `NUM_ENTRIES_ITLB` and `NUM_ENTRIES_DTLB` | Legacy defines set both to 64. An option-only probe passed. |
| ORCA | GHDL rejects an `others` aggregate in `sys_call.vhd` | Legacy `-frelaxed` is absent; current Discover direct GHDL lint does not accept flags. Review a GHDL profile or source correction. |
| airisc_core_complex | Missing FPU instance pins | Restoring legacy `ISA_EXT_F` and two warning waivers selected a passing variant in an option-only probe. |
| drim-s | `ASSIGNIN` on `data_out` | Legacy `-Wno-ASSIGNIN` and `-Wno-WIDTHCONCAT` option-only probe passed. |
| riscv_vhdl | Missing `Tracer` module | Legacy `-Gtracer_ena=0` is not represented by the draft or direct validator. Check a source-backed parameter binding or source closure. |

The four passing [option probes](option-probe-report.json) modified only
temporary copies of the drafts. Their exact input JSON, Discover receipts and
logs are in the archive. None changed the committed drafts.

## Legacy fields absent from the drafts

The [per-config report](report.json) preserves every nonempty omitted option.
The most frequent are `language_version` (191), `extra_flags` (48),
`simulation_extra_flags` (16), `defines` (14), and `synth_slang_args` (10).
FPGA/ASIC-specific Slang options, latch controls, metrics defines, frontend
selection and simulator choices are also listed per config. The ordinary
Discover validator hardcodes its own frontend policy and accepts only a narrow
Verilator warning flag subset; simply copying every old flag would not prove
that the old job has been reproduced. All 67 passing drafts still omit their
legacy `language_version`, so none is certified equivalent to the historical
compile command by this audit.

Other unmapped fields include `is_simulable` (202 historical outcomes),
`two_memory` (183 ambiguous request-path claims), `patch` (79), parameter
family/values (28), and interface declarations (24). These require their
respective evidence or a reviewed consumer mapping; they are not Discover
lint flags.

Reproduce the audit with:

```sh
python scripts/audit_neutral_discover.py \
  --cores-root /path/to/RV-Bench/cores \
  --output-dir /new/audit-directory --max-jobs 2 --timeout 90
```

The 67 passing lint receipts prove only that their current neutral source
selection compiled on this host. They do not validate wrapper behavior or
replace source preparation and option review for any of the 202 configs.
