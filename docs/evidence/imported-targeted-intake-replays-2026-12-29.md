# Targeted imported Wrapper intake replays — 2026-12-29

The complete fixed 30-core run used Wrapper `753eb11` and kept its cohort immutable. Two reviewed source-only changes were integrated afterward and tested only on their affected cores under Wrapper `b8222824c6b952cda7238f748c87c60d1dd695ce`.

| Core | Changed intake boundary | Public attempt SHA-256 | New first boundary | Elapsed / peak RSS |
| --- | --- | --- | --- | --- |
| clarvi | Versioned neutral config selects checked source-root headers via `include_dirs=["."]`; original neutral draft is unchanged. | `abb80cef1ea7ac721999497392d8c0f4270588c82deb87b5944892aeec31cb18` | Compilation and simulator execution complete, but processor completion signature absent. | 7.119 s / 346,820 KiB |
| cv32e40s | Finite pre-module numeric default now passes the Wrapper port-role projection; selected imported HDL bytes are unchanged. | `0ae891cac79acac92486721b25b7bab3ae3f1171eebdde3dd4a4f7257e9eb72e` | Compilation and simulator execution complete, but processor completion signature absent. | 31.165 s / 358,584 KiB |

The raw receipts and public step logs are retained at `/tmp/m4-clarvi-reviewed-includes-20261229` and `/tmp/m4-cv32e40s-numeric-guard-20261229`. Both public `inspect-project` steps passed. Their `validate-imported` steps returned structured incomplete qualification: the source and bundle integrity and core compilation suites completed, while the directed processor result did not qualify. Neither row is a validated Wrapper or an M4 measurement. The frozen M4 checklist and GPR golden cases remain unchanged.
