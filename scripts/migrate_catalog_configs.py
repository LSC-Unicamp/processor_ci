#!/usr/bin/env python3
"""Write neutral drafts and an audit report for a sealed flat config catalog."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processorci.catalog import Catalog, DEFAULT_CATALOG  # noqa: E402
from processorci.config_migration import json_bytes, migrate_entry  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=DEFAULT_CATALOG)
    parser.add_argument("--config", help="migrate one exact catalog key; default: all")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new directory for neutral drafts and report")
    args = parser.parse_args(argv)
    try:
        catalog = Catalog(ROOT, args.catalog)
        entries = (catalog.get(args.config),) if args.config else catalog.entries
        output = args.output_dir.resolve()
        if output.exists():
            raise ValueError("output directory already exists")
        if output.is_relative_to(catalog.directory) or output.is_relative_to(catalog.wrapper_root):
            raise ValueError("output cannot modify the sealed catalog")
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f".{output.name}-", dir=output.parent) as temporary:
            staging = Path(temporary)
            rows = []
            for entry in entries:
                draft, row = migrate_entry(entry)
                if draft is not None:
                    name = f"{entry.config_key}.json"
                    (staging / name).write_bytes(json_bytes(draft))
                    row["output"] = name
                else:
                    row["output"] = None
                rows.append(row)
            report = {
                "schema_version": 1,
                "catalog": catalog.catalog_id,
                "catalog_sha256": catalog.manifest_sha256,
                "neutral_schema_version": "1.2.0",
                "meaning": "Structural drafts only; no source preparation, HDL validation, wrapper qualification, or job admission",
                "counts": {"selected": len(rows),
                           "draft": sum(row["status"] == "draft" for row in rows),
                           "blocked": sum(row["status"] == "blocked" for row in rows)},
                "entries": rows,
            }
            (staging / "migration-report.json").write_bytes(json_bytes(report))
            os.replace(staging, output)
        print(json.dumps({"output_dir": str(output), **report["counts"]}, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"migration failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
