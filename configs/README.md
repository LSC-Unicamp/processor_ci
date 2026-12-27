# Reviewed configuration catalog

`rvbench-v1.0-correction5-8653260/` contains the 202 selected RV-Bench v1.0
correction 5 configurations. The source is RV-Bench commit
`8653260884c275554f287f755353e64176acb238`, identified by its sealed
`config/edition.json` identity
`006fc38e1640029b7435d7c4bffa247bfea2f1019f36befcb308686a368051bb`.
The [catalog](rvbench-v1.0-correction5-8653260/catalog.json) records the
source path and SHA-256 of every imported file. The copied
[selection](rvbench-v1.0-correction5-8653260/selection.json) fixes membership.

These are historical RV-Bench flat configurations. They may refer to external
core checkouts and source preparation. They are a versioned reference corpus,
not neutral jobs or inputs automatically selected by ProcessorCI's URL
workflow. New URL runs still use Discover's checked configuration in their
state root.

## Neutral migration drafts

Run `python scripts/migrate_catalog_configs.py --output-dir /path/to/new-directory`
from the repository root to project the sealed catalog into neutral
`core-config/v1.2` drafts. Add `--config picorv32` for one exact key. The command
checks the catalog's saved hashes and source lock, validates each draft with
the pinned Infrastructure contract, and writes `migration-report.json` beside
the drafts. It refuses to overwrite an existing output directory or alter the
sealed import.

The complete run is saved under
[`neutral-drafts/rvbench-v1.0-correction5-8653260/`](neutral-drafts/rvbench-v1.0-correction5-8653260/),
with its [migration report](neutral-drafts/rvbench-v1.0-correction5-8653260/migration-report.json).

The report lists every flat field without a direct neutral mapping. The 21
different simulation source lists are reproduced with exact stage deltas and
order metadata tied to the sealed flat config SHA. Sargantana's identical
repeated source entry is collapsed, with both original positions recorded in
the report. This changes the source occurrence count and requires a fresh
compile check before qualification. All 202 catalog entries produce drafts.
Drafts retain the locked
upstream revision, but do not reconstruct historical
patches, run source preparation, validate HDL, or qualify a wrapper. Review
those gaps and obtain a Discover validation receipt before using a draft as an
operational core configuration.

The [Discover audit](../docs/evidence/neutral-config-discover-2026-12-27/README.md)
checks all 202 drafts against the locked RV-Bench checkouts, runs direct lint
where supported, and lists missing sources, preparation work, and old options
not represented in the drafts.
