#!/usr/bin/env python3
"""Audit migrated neutral drafts against pinned sources and Discover lint.

The output directory contains raw Discover receipts and logs plus a JSON and
CSV summary. A passing lint applies to the submitted draft only; unmigrated
legacy options are reported separately and are never treated as qualified.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processorci.adapters.discover import validate_submitted_config  # noqa: E402
from processorci.catalog import Catalog, DEFAULT_CATALOG  # noqa: E402
from processorci.config_migration import migrate_entry  # noqa: E402
from processorci.contracts import contract_api, infrastructure_contracts  # noqa: E402


_OLD_OPTIONS = frozenset({
    "language_version", "extra_flags", "simulation_extra_flags", "defines",
    "synth_slang_args", "synth_fpga_slang_args", "synth_fpga_metrics_defines",
    "synth_fpga_latches", "synth_fpga_slang_top_interface_ports",
    "synth_fpga_slang_multi_unit", "synth_hardware_frontend",
    "verilator_public_depth", "inspector_simulator", "wrapper_validation_ghdl",
})


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(root: Path, *args: str) -> tuple[int, str]:
    run = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                         text=True, timeout=15, check=False)
    return run.returncode, run.stdout.strip()


def _bad_path(root: Path, name: str, *, directory: bool = False) -> str | None:
    part = PurePosixPath(name)
    if (not name or "\\" in name or part.is_absolute() or ".." in part.parts
            or part.as_posix() != name or any(ord(c) < 32 for c in name)):
        return "unsafe"
    path = root
    for component in part.parts:
        path = path / component
        if path.is_symlink():
            return "symlink"
    if not (path.is_dir() if directory else path.is_file()):
        return "missing"
    return None


def _frontend(files: list[str]) -> str | None:
    suffixes = {Path(path).suffix.lower() for path in files}
    if files and suffixes <= {".v", ".sv"}:
        return "verilator"
    if files and suffixes <= {".vhd", ".vhdl"}:
        return "ghdl"
    return None


def _preflight(entry, cores_root: Path, draft_root: Path, migration_row: dict,
               contract) -> dict:
    config_path = draft_root / f"{entry.config_key}.json"
    draft = json.loads(config_path.read_bytes())
    expected, _ = migrate_entry(entry)
    if draft != expected:
        raise ValueError(f"neutral draft differs from sealed migration: {entry.config_key}")
    core = contract.load_core(draft, config_key=entry.config_key)
    flat = json.loads(entry.config_path.read_bytes())
    source = cores_root / flat["folder"]
    if source.is_symlink() or not source.resolve().is_relative_to(cores_root):
        raise ValueError(f"source checkout path is unsafe: {entry.config_key}")
    normal = core.sources("normal")
    selected = core.sources("validation")
    files = selected["rtl_files"]
    includes = selected["include_dirs"]
    frontend = _frontend(files)
    blocks: list[str] = []
    if not source.is_dir():
        blocks.append("source_checkout_missing")
        revision = None
        dirty = []
    else:
        rc, revision = _git(source, "rev-parse", "HEAD")
        if rc or revision != entry.source_revision:
            blocks.append("source_revision_mismatch")
        rc, status = _git(source, "status", "--porcelain", "--untracked-files=all")
        dirty = status.splitlines() if rc == 0 else ["git_status_failed"]
        if dirty:
            blocks.append("dirty_checkout")
    missing_normal = {name: _bad_path(source, name)
                      for name in normal["rtl_files"]} if source.is_dir() else {}
    missing_selected = {name: _bad_path(source, name)
                        for name in files} if source.is_dir() else {}
    missing_includes = {name: _bad_path(source, name, directory=True)
                        for name in includes} if source.is_dir() else {}
    missing_normal = {k: v for k, v in missing_normal.items() if v}
    missing_selected = {k: v for k, v in missing_selected.items() if v}
    missing_includes = {k: v for k, v in missing_includes.items() if v}
    if missing_selected:
        blocks.append("selected_sources_unavailable")
    if missing_includes:
        blocks.append("include_dirs_unavailable")
    if draft.get("preparation", {}).get("generator"):
        blocks.append("generator_preparation_requires_review")
    if draft.get("preparation", {}).get("reviewed_patches"):
        blocks.append("patch_preparation_requires_review")
    if frontend is None:
        blocks.append("frontend_unsupported")
    if len(files) > 128:
        blocks.append("discover_source_count_limit")
    if frontend == "ghdl" and any(value != "work" for value in
                                  selected["vhdl_libraries"].values()):
        blocks.append("nonwork_vhdl_library_unsupported")
    old_options = {key: flat[key] for key in sorted(_OLD_OPTIONS & set(migration_row["unmapped_fields"]))
                   if flat[key] not in (None, [], {}, "")}
    return {
        "config_key": entry.config_key,
        "draft_sha256": _sha(config_path),
        "flat_sha256": entry.config_sha256,
        "source_revision": entry.source_revision,
        "checkout_revision": revision,
        "source_root": str(source),
        "checkout_dirty_count": len(dirty),
        "checkout_dirty_examples": dirty[:10],
        "frontend": frontend,
        "normal_source_count": len(normal["rtl_files"]),
        "selected_source_count": len(files),
        "missing_normal_sources": missing_normal,
        "missing_selected_sources": missing_selected,
        "missing_include_dirs": missing_includes,
        "submodule_exclusions_recorded": len(draft.get("preparation", {}).get("submodules", [])),
        "preflight_blocks": blocks,
        "unmigrated_legacy_options": old_options,
        "other_unmapped_legacy_fields": sorted(
            set(migration_row["unmapped_fields"]) - _OLD_OPTIONS),
        "lint": {"status": "not_run", "reason": "preflight blocked" if blocks else "pending"},
    }


def _diagnostic(output: Path) -> str | None:
    for path in (output / "lint" / "step-0.stderr.log",
                 output / "discover.stdout.log", output / "discover.stderr.log"):
        if path.is_file():
            lines = [line.strip() for line in path.read_text(errors="replace").splitlines()
                     if line.strip()]
            if lines:
                errors = [line for line in lines if "%Error" in line or ":error:" in line]
                return " | ".join((errors or lines)[:3])[:700]
    return None


def _lint(row: dict, draft_root: Path, output: Path, discover_root: Path,
          contracts_root: Path, timeout: int) -> dict:
    key = row["config_key"]
    target = output / "logs" / key
    result = validate_submitted_config(
        config_path=draft_root / f"{key}.json",
        source_root=Path(row["source_root"]), output_root=target,
        component_root=discover_root, frontend=row["frontend"],
        timeout_seconds=timeout, extra_python_paths=(contracts_root,))
    receipt = Path(result.receipt_path) if result.receipt_path else None
    return {
        "status": result.status,
        "reason": result.reason,
        "return_code": result.return_code,
        "receipt_sha256": _sha(receipt) if receipt and receipt.is_file() else None,
        "stdout_sha256": _sha(Path(result.stdout_path)),
        "stderr_sha256": _sha(Path(result.stderr_path)),
        "diagnostic": _diagnostic(target) if result.status != "validated" else None,
        "log_dir": f"logs/{key}",
    }


def _replay_patch(row: dict, draft_root: Path, output: Path,
                  discover_root: Path, contracts_root: Path, timeout: int) -> dict:
    """Lint one sealed patch in a disposable, clean child of its locked HEAD."""
    key = row["config_key"]
    draft = json.loads((draft_root / f"{key}.json").read_bytes())
    recipe = draft["preparation"]["reviewed_patches"][0]
    patch = recipe["diff"].encode()
    if (recipe["base_revision"] != row["source_revision"]
            or hashlib.sha256(patch).hexdigest() != recipe["diff_sha256"]
            or recipe.get("patch_subdir") is not None
            or recipe.get("apply_options") != ["--binary", "--ignore-space-change"]):
        raise ValueError(f"patch recipe is not the direct, sealed recipe for {key}")
    source = Path(row["source_root"])
    target = output / "patch-logs" / key
    target.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="processorci-patch-") as temporary:
        worktree = Path(temporary) / "source"
        added = subprocess.run(
            ["git", "-C", str(source), "worktree", "add", "--detach", "--quiet",
             str(worktree), row["source_revision"]],
            capture_output=True, timeout=180)
        (target / "checkout.stderr.log").write_bytes(added.stderr)
        if added.returncode:
            return {"status": "preparation_failed", "step": "checkout",
                    "return_code": added.returncode, "diagnostic": added.stderr.decode(errors="replace")[:700]}
        try:
            applied = subprocess.run(
                ["git", "-C", str(worktree), "apply", "--index",
                 *recipe["apply_options"], "-"],
                input=patch, capture_output=True, timeout=60)
            (target / "patch.stderr.log").write_bytes(applied.stderr)
            if applied.returncode:
                return {"status": "preparation_failed", "step": "patch",
                        "return_code": applied.returncode,
                        "diagnostic": applied.stderr.decode(errors="replace")[:700]}
            environment = dict(os.environ, GIT_AUTHOR_DATE="2000-01-01T00:00:00+0000",
                               GIT_COMMITTER_DATE="2000-01-01T00:00:00+0000")
            committed = subprocess.run(
                ["git", "-C", str(worktree), "-c", "user.name=ProcessorCI",
                 "-c", "user.email=processorci@example.invalid", "commit", "--quiet",
                 "-m", f"Apply sealed RV-Bench patch {recipe['diff_sha256']}"],
                capture_output=True, timeout=60, env=environment)
            (target / "commit.stderr.log").write_bytes(committed.stderr)
            if committed.returncode:
                return {"status": "preparation_failed", "step": "commit",
                        "return_code": committed.returncode,
                        "diagnostic": committed.stderr.decode(errors="replace")[:700]}
            _, prepared_revision = _git(worktree, "rev-parse", "HEAD")
            _, parent = _git(worktree, "rev-parse", "HEAD^")
            _, dirty = _git(worktree, "status", "--porcelain", "--untracked-files=all")
            if parent != row["source_revision"] or dirty:
                raise ValueError(f"prepared patch tree differs from locked parent: {key}")
            prepared = dict(draft)
            prepared["source_revision"] = prepared_revision
            prepared.pop("preparation")
            config = Path(temporary) / "prepared.json"
            config.write_text(json.dumps(prepared, indent=2) + "\n")
            result = validate_submitted_config(
                config_path=config, source_root=worktree,
                output_root=target / "lint", component_root=discover_root,
                frontend=row["frontend"], timeout_seconds=timeout,
                extra_python_paths=(contracts_root,))
            receipt = Path(result.receipt_path) if result.receipt_path else None
            return {"status": result.status, "reason": result.reason,
                    "return_code": result.return_code,
                    "patch_sha256": recipe["diff_sha256"],
                    "prepared_revision": prepared_revision,
                    "prepared_config_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
                    "receipt_sha256": _sha(receipt) if receipt and receipt.is_file() else None,
                    "diagnostic": _diagnostic(target / "lint") if result.status != "validated" else None,
                    "log_dir": f"patch-logs/{key}"}
        finally:
            subprocess.run(["git", "-C", str(source), "worktree", "remove",
                            "--force", str(worktree)], capture_output=True, timeout=180)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=DEFAULT_CATALOG)
    parser.add_argument("--cores-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--replay-patch-only", action="store_true",
                        help="also lint direct patch recipes in disposable clean worktrees")
    args = parser.parse_args(argv)
    if not 1 <= args.max_jobs <= 4 or not 1 <= args.timeout <= 900:
        parser.error("max-jobs must be 1..4 and timeout 1..900")
    catalog = Catalog(ROOT, args.catalog)
    cores_root = args.cores_root.resolve(strict=True)
    draft_root = ROOT / "configs" / "neutral-drafts" / catalog.catalog_id
    migration_path = draft_root / "migration-report.json"
    migration = json.loads(migration_path.read_bytes())
    if migration["catalog_sha256"] != catalog.manifest_sha256:
        raise ValueError("migration report differs from sealed catalog")
    migration_rows = {row["config_key"]: row for row in migration["entries"]}
    if len(migration_rows) != len(catalog.entries):
        raise ValueError("migration report does not cover the catalog")
    output = args.output_dir.absolute()
    if output.exists():
        raise ValueError("output directory already exists")
    output.mkdir(parents=True, mode=0o700)
    contract = contract_api()
    rows = [_preflight(entry, cores_root, draft_root,
                       migration_rows[entry.config_key], contract)
            for entry in catalog.entries]
    eligible = [row for row in rows if not row["preflight_blocks"]]
    print(f"Preflight: {len(rows)} drafts, {len(eligible)} eligible for Discover lint", flush=True)
    if not args.preflight_only:
        contracts_root = infrastructure_contracts().root
        with ThreadPoolExecutor(max_workers=args.max_jobs) as pool:
            pending = {pool.submit(_lint, row, draft_root, output,
                                   ROOT / "components/discover", contracts_root,
                                   args.timeout): row for row in eligible}
            for index, future in enumerate(as_completed(pending), 1):
                row = pending[future]
                try:
                    row["lint"] = future.result()
                except Exception as exc:
                    row["lint"] = {"status": "runner_error", "reason": str(exc)}
                if index % 10 == 0 or index == len(eligible):
                    print(f"Discover lint: {index}/{len(eligible)} complete", flush=True)
    patch_rows = [row for row in rows if row["preflight_blocks"] ==
                  ["patch_preparation_requires_review"]]
    if args.replay_patch_only and not args.preflight_only:
        for index, row in enumerate(patch_rows, 1):
            try:
                row["prepared_patch_lint"] = _replay_patch(
                    row, draft_root, output, ROOT / "components/discover",
                    infrastructure_contracts().root, args.timeout)
            except Exception as exc:
                row["prepared_patch_lint"] = {"status": "runner_error", "reason": str(exc)}
            if index % 10 == 0 or index == len(patch_rows):
                print(f"Prepared patch lint: {index}/{len(patch_rows)} complete", flush=True)
    counts = {
        "selected": len(rows),
        "preflight_eligible": len(eligible),
        "discover_validated": sum(row["lint"]["status"] == "validated" for row in rows),
        "discover_failed": sum(row["lint"]["status"] == "failed" for row in rows),
        "discover_runner_error": sum(row["lint"]["status"] == "runner_error" for row in rows),
        "not_run": sum(row["lint"]["status"] == "not_run" for row in rows),
    }
    if args.replay_patch_only:
        counts.update({
            "patch_only_eligible": len(patch_rows),
            "patch_lint_validated": sum(row.get("prepared_patch_lint", {}).get("status") == "validated"
                                        for row in patch_rows),
            "patch_lint_failed": sum(row.get("prepared_patch_lint", {}).get("status") == "failed"
                                     for row in patch_rows),
            "patch_preparation_failed": sum(row.get("prepared_patch_lint", {}).get("status") == "preparation_failed"
                                            for row in patch_rows),
            "patch_runner_error": sum(row.get("prepared_patch_lint", {}).get("status") == "runner_error"
                                      for row in patch_rows),
        })
    report = {
        "schema_version": 1, "catalog": catalog.catalog_id,
        "catalog_sha256": catalog.manifest_sha256,
        "migration_report_sha256": _sha(migration_path),
        "discover_revision": _git(ROOT / "components/discover", "rev-parse", "HEAD")[1],
        "infrastructure_revision": _git(ROOT / "components/infrastructure", "rev-parse", "HEAD")[1],
        "meaning": "Discover lint covers current neutral draft flags only; pending preparation and unmapped legacy options remain unqualified",
        "cores_root": str(cores_root), "counts": counts, "entries": rows,
    }
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    with (output / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("config_key", "frontend", "lint_status", "prepared_patch_lint_status",
                         "preflight_blocks",
                         "missing_selected_sources", "missing_include_dirs",
                         "unmigrated_legacy_options", "diagnostic"))
        for row in rows:
            writer.writerow((row["config_key"], row["frontend"], row["lint"]["status"],
                             row.get("prepared_patch_lint", {}).get("status", ""),
                             ";".join(row["preflight_blocks"]),
                             ";".join(row["missing_selected_sources"]),
                             ";".join(row["missing_include_dirs"]),
                             ";".join(row["unmigrated_legacy_options"]),
                             row["lint"].get("diagnostic", "")))
    print(json.dumps(counts, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
