# Neutral flags and preparation audit, 2026-12-27

This rerun uses the same 202 RV-Bench correction 5 configs and locked core
revisions as the [initial Discover audit](../neutral-config-discover-2026-12-27/README.md).
The earlier receipts are unchanged. The [report](report.json), [CSV](summary.csv),
and [raw Discover logs and receipts](discover-logs.tar.gz) record this run. The
archive SHA-256 is
`bfe04a40d91c52c57e3181c934b2bffe3cf53f01cf8c87e2171aab3418ca4c7f`.

The migration now carries the old compile dialect, Verilator/GHDL validation
flags, defines, and Wrapper-only simulation flags into separate neutral option
stages. It also projects authored ASIC Slang flags and FPGA Slang flags and
defines into their synthesis stages. Discover accepts only the finite lint
options needed by these drafts; it still rejects source-path and output
overrides. GHDL runs from its output directory so elaboration cannot dirty a
checked source tree. The sealed [patch manifest](../../../configs/neutral-preparation/rvbench-v1.0-correction5-8653260/legacy-patches.json)
contains all 79 historical patch byte sequences. Each was independently
compared with RV-Bench Git revision `8653260884c275554f287f755353e64176acb238`.
The 44 generator commands and six submodule-exclusion records remain
source-pinned preparation recipes. Generator execution is still pending.

| Result | Configs | Evidence boundary |
| --- | ---: | --- |
| Neutral schema and source projection | 202 | All drafts load under the pinned Infrastructure contract. |
| Direct selected-source Discover lint passed | 73 | 69 Verilator and 4 GHDL, with the migrated simulation options. |
| Sealed patch replay plus Discover lint passed | 50 | 43 Verilator and 7 GHDL in disposable clean child worktrees. |
| Attempted lint or patch failures | 0 | No failing attempted case in this final run. |
| No qualifying Discover lint yet | 79 | Preparation, checkout, or validator-scope blockers remain. |

The six direct failures from the initial audit—Baby-Risco-5, KianV, ORCA,
airisc_core_complex, drim-s, and riscv_vhdl—now pass with their selected
neutral options. The 50 patch replays use `git apply --binary
--ignore-space-change` on the locked source commit, matching RV-Bench's
historical patch handling. A temporary commit makes each prepared checkout
clean for Discover; the report ties its parent, patch SHA, prepared commit,
temporary config SHA, and lint receipt together. No source checkout in the
RV-Bench corpus was changed.

The remaining blocker counts overlap: 44 selected source sets need generator
output, 29 still need a patch alongside another blocker, 15 local checkouts
are dirty, 15 exceed Discover's direct 128-source limit, 10 need frontend
classification, six lack include directories, and five use a non-`work` VHDL
library. The CSV lists every config and the JSON retains every exact reason.
The remaining unmapped fields are target or consumer policies rather than
ordinary compiler flags, including Inspector simulator selection, FPGA latch
policy, public Verilator depth, and version-specific Wrapper validation.

The 123 passing lint receipts prove selected RTL compilation at the recorded
source revisions and options. ASIC and FPGA stage options were migrated
structurally and were not executed by Discover. Generator recipes, other
blocked configs, wrapper behavior, and full historical job equivalence remain
unqualified.

Reproduce the audit with an RV-Bench correction 5 core checkout tree:

```sh
python scripts/audit_neutral_discover.py \
  --cores-root /path/to/RV-Bench/cores \
  --output-dir /new/audit-directory \
  --max-jobs 2 --timeout 90 --replay-patch-only
```
