#!/usr/bin/env python3
"""Replay sealed RV-Bench preparation and try Discover on the remaining drafts.

This audit uses an installed RV-Bench checkout as a preparation engine. Each
config gets private scratch; the upstream core checkout and saved RV-Bench
work trees are never altered. Results are written after every config so a long
run can be resumed with the same output directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processorci.catalog import Catalog  # noqa: E402
from processorci.config_migration import migrate_entry  # noqa: E402
from processorci.contracts import contract_api, infrastructure_contracts  # noqa: E402
from audit_neutral_discover import _bad_path, _lint, _sha  # noqa: E402

CATALOG = "rvbench-v1.0-correction5-8653260"
SEALED_BENCH_REVISION = "8653260884c275554f287f755353e64176acb238"
BASE_AUDIT = ROOT / "docs/evidence/neutral-config-flags-preparation-2026-12-27/report.json"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, timeout=60, check=True).stdout.strip()


def _project_source(source: Path, target: Path, files: list[str], includes: list[str]) -> str:
    target.mkdir()
    for name in includes:
        problem = _bad_path(source, name, directory=True)
        if problem:
            raise ValueError(f"include_dir_{problem}:{name}")
        shutil.copytree(source / name, target / name, dirs_exist_ok=True,
                        symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    for name in files:
        problem = _bad_path(source, name)
        if problem == "symlink":
            link = source / name
            resolved = link.resolve(strict=True)
            if resolved.is_relative_to(source.resolve()) and resolved.is_file():
                problem = None
        if problem:
            raise ValueError(f"selected_source_{problem}:{name}")
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, destination)
    subprocess.run(["git", "init", "-q", str(target)], check=True, timeout=60)
    subprocess.run(["git", "-C", str(target), "add", "-f", "-A"],
                   check=True, capture_output=True, timeout=180)
    environment = dict(os.environ, GIT_AUTHOR_DATE="2000-01-01T00:00:00+0000",
                       GIT_COMMITTER_DATE="2000-01-01T00:00:00+0000")
    subprocess.run(["git", "-C", str(target), "-c", "user.name=ProcessorCI",
                    "-c", "user.email=processorci@example.invalid", "commit", "-qm",
                    "Selected prepared source snapshot"],
                   check=True, capture_output=True, timeout=180, env=environment)
    if _git(target, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("projected source is not clean")
    for name in files:
        subprocess.run(["git", "-C", str(target), "ls-files", "--error-unmatch", "--", name],
                       check=True, capture_output=True, timeout=30)
    return _git(target, "rev-parse", "HEAD")


def _needed_submodules(source: Path, worktree: Path, selected: dict,
                       registrations: list[tuple[Path, Path]],
                       *, for_preparation: bool) -> list[str]:
    """Populate pinned selected submodules and generator dependencies."""
    checked = subprocess.run(["git", "-C", str(source), "submodule", "status", "--recursive"],
                             capture_output=True, text=True, timeout=60)
    if checked.returncode:
        gitlinks = subprocess.run(["git", "-C", str(source), "ls-files", "--stage"],
                                  capture_output=True, text=True, timeout=60, check=True).stdout
        selected_paths = (*selected["rtl_files"], *selected["include_dirs"])
        used_link = any(line.startswith("160000 ") and
                        any(name == line.split("\t", 1)[1] or
                            name.startswith(line.split("\t", 1)[1] + "/")
                            for name in selected_paths)
                        for line in gitlinks.splitlines())
        if not for_preparation and not used_link:
            return []
        raise ValueError(f"submodule inventory unavailable: {checked.stderr.strip()[:350]}")
    status = checked.stdout
    needed = []
    names = (*selected["rtl_files"], *selected["include_dirs"])
    for line in sorted(status.splitlines(), key=lambda item: item[1:].split()[1].count("/")):
        fields = line[1:].split()
        if len(fields) < 2:
            continue
        commit, relative = fields[:2]
        selected_path = any(name == relative or name.startswith(relative + "/")
                            for name in names)
        if not (for_preparation or selected_path):
            continue
        # These large nested tool/test subtrees are outside the selected
        # generator; the NVDLA Scala parent is still required to compile.
        if (for_preparation and not selected_path and source.name == "SiFive_Freedom_E310"
                and (relative.startswith("nvidia-dla-blocks/hw/")
                     or relative == "nvidia-dla-blocks/hw"
                     or relative.startswith("rocket-chip/riscv-tools/")
                     or relative == "rocket-chip/riscv-tools")):
            continue
        original = source / relative
        if not (original / ".git").exists() and not selected_path:
            continue
        if not original.is_dir() or _git(original, "rev-parse", "HEAD") != commit:
            raise ValueError(f"selected submodule is unavailable at pinned commit: {relative}")
        # A local worktree uses the already checked, pinned Git object store.
        # `git submodule update --reference` still contacts the remote URL.
        target = worktree / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.rmdir()
        command = ["git", "-C", str(original), "worktree", "add", "--detach", "--quiet",
                   str(target), commit]
        updated = subprocess.run(command, capture_output=True, text=True, timeout=180)
        if updated.returncode:
            raise ValueError(f"pinned submodule checkout failed: {relative}: "
                             f"{updated.stderr.strip()[:350]}")
        registrations.append((original, target))
        needed.append(relative)
    return needed


def _run_one(row: dict, entry, draft_root: Path, output: Path, bench: Path,
             bench_paths_type, core_type, materialise, timeout: int) -> dict:
    key = row["config_key"]
    draft_path = draft_root / f"{key}.json"
    draft = json.loads(draft_path.read_bytes())
    expected, _ = migrate_entry(entry)
    if draft != expected:
        raise ValueError("neutral draft differs from sealed migration")
    raw = entry.config_path.read_bytes()
    flat = json.loads(raw)
    source = bench / "cores" / flat["folder"]
    if not source.is_dir() or _git(source, "rev-parse", "HEAD") != entry.source_revision:
        raise ValueError("locked source checkout is unavailable")
    preparation = draft.get("preparation", {})
    generator = preparation.get("generator")
    patch = preparation.get("reviewed_patches", [])
    if generator and (generator["command_sha256"] != hashlib.sha256(flat["pre_script"].encode()).hexdigest()
                      or generator["base_revision"] != entry.source_revision):
        raise ValueError("generator command differs from sealed input")
    if patch:
        recipe = patch[0]
        actual = bench / recipe["source_path"]
        if (not actual.is_file() or _sha(actual) != recipe["diff_sha256"]
                or actual.read_bytes() != recipe["diff"].encode()):
            raise ValueError("RV-Bench patch differs from sealed bytes")
    selected = contract_api().load_core(draft, config_key=key).sources("validation")
    result = {"config_key": key, "flat_sha256": entry.config_sha256,
              "draft_sha256": _sha(draft_path), "source_revision": entry.source_revision,
              "generator_command_sha256": generator["command_sha256"] if generator else None,
              "patch_sha256": patch[0]["diff_sha256"] if patch else None,
              "selected_source_count": len(selected["rtl_files"]),
              "frontend": row["frontend"], "preflight_blocks": row["preflight_blocks"]}
    with tempfile.TemporaryDirectory(prefix=f"processorci-neutral-{key}-") as temporary:
        scratch = Path(temporary)
        sealed_config = scratch / "sealed" / "cores" / f"{key}.json"
        sealed_config.parent.mkdir(parents=True)
        sealed_config.write_bytes(raw)
        if flat.get("param_family"):
            family = flat["param_family"]
            source_catalog = (ROOT / "configs/neutral-preparation" / CATALOG /
                              "params" / f"{family}.params.json")
            if not source_catalog.is_file():
                raise ValueError(f"sealed parameter catalog is unavailable: {family}")
            sealed_bytes = subprocess.run(
                ["git", "-C", str(bench), "show",
                 f"{SEALED_BENCH_REVISION}:config/cores/params/{source_catalog.name}"],
                capture_output=True, timeout=60, check=True).stdout
            if sealed_bytes != source_catalog.read_bytes():
                raise ValueError(f"parameter catalog differs from sealed RV-Bench: {family}")
            parameter_catalog = sealed_config.parent / "params" / source_catalog.name
            parameter_catalog.parent.mkdir()
            shutil.copy2(source_catalog, parameter_catalog)
            result["parameter_catalog_sha256"] = _sha(source_catalog)
            result["selected_parameters"] = flat.get("parameters", {})
        prepared = source
        worktree = scratch / "locked-source"
        registered_submodules: list[tuple[Path, Path]] = []
        try:
            subprocess.run(["git", "-C", str(source), "worktree", "add", "--detach", "--quiet",
                            str(worktree), entry.source_revision], check=True,
                           capture_output=True, timeout=180)
            result["selected_submodules"] = _needed_submodules(
                source, worktree, selected, registered_submodules,
                for_preparation=bool(generator))
            if generator or patch:
                class PrivatePaths(bench_paths_type):
                    @property
                    def work_dir(self) -> Path:
                        return scratch / "materialized"

                    @property
                    def cores_repo_dir(self) -> Path:
                        return scratch / "cores"

                private_source = scratch / "cores" / flat["folder"]
                private_source.parent.mkdir(parents=True, exist_ok=True)
                private_source.symlink_to(worktree, target_is_directory=True)

                core = core_type(flat["name"], flat["folder"], flat["top_module"],
                                 [item if isinstance(item, str) else item["file"]
                                  for item in flat["files"]], flat, sealed_config)
                start = time.monotonic()
                try:
                    materialized = materialise(PrivatePaths(bench), core, force=True)
                except Exception as exc:
                    result.update(preparation_status="failed", preparation_seconds=round(time.monotonic()-start, 3),
                                  preparation_error=f"{type(exc).__name__}: {exc}"[-6000:])
                    return result
                prepared = materialized.path
                stamp = json.loads((prepared.parent / ".rvbench-materialised.json").read_bytes())
                if (stamp.get("config_sha256") != entry.config_sha256
                        or stamp.get("source_commit") != entry.source_revision
                        or stamp.get("pre_script_sha256", "") != (generator or {}).get("command_sha256", "")
                        or stamp.get("patch_sha256", "") != (patch[0]["diff_sha256"] if patch else "")):
                    raise ValueError("preparation stamp differs from sealed recipe")
                result.update(preparation_status="prepared", preparation_seconds=round(time.monotonic()-start, 3),
                              prepared_tree_sha256=stamp["output_sha256"],
                              preparation_generated=materialized.generated)
            elif "dirty_checkout" in row["preflight_blocks"]:
                prepared = worktree
                result["preparation_status"] = "clean_locked_worktree"
            else:
                prepared = worktree
                result["preparation_status"] = "clean_locked_worktree"

            projected = scratch / "selected"
            try:
                revision = _project_source(prepared, projected, selected["rtl_files"],
                                           selected["include_dirs"])
            except Exception as exc:
                result.update(discover_status="not_run", source_projection_error=f"{type(exc).__name__}: {exc}"[:1000])
                return result
            result["selected_snapshot_revision"] = revision
            candidate = dict(draft)
            candidate["source_revision"] = revision
            candidate.pop("preparation", None)
            config_dir = scratch / "config"
            config_dir.mkdir()
            (config_dir / f"{key}.json").write_text(json.dumps(candidate, indent=2) + "\n")
            result["selected_config_sha256"] = _sha(config_dir / f"{key}.json")
            frontend = row["frontend"]
            if frontend is None and all(Path(name).suffix.lower() in
                                        {".v", ".sv", ".vh", ".svh", ".h"}
                                        for name in selected["rtl_files"]):
                frontend = "verilator"
            result["frontend"] = frontend
            if frontend is None:
                result.update(discover_status="unsupported_frontend",
                              discover_reason="mixed or unsupported selected source suffixes")
                return result
            lint_row = dict(row, source_root=str(projected), frontend=frontend)
            lint = _lint(lint_row, config_dir, output, ROOT / "components/discover",
                         infrastructure_contracts().root, timeout)
            result.update(discover_status=lint["status"], discover=lint)
            return result
        finally:
            for original, target in reversed(registered_submodules):
                subprocess.run(["git", "-C", str(original), "worktree", "remove", "--force",
                                str(target)], capture_output=True, timeout=180)
            if worktree.exists():
                subprocess.run(["git", "-C", str(source), "worktree", "remove", "--force",
                                str(worktree)], capture_output=True, timeout=180)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rvbench-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--keys", nargs="*", help="Only replay these sealed config keys")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 900:
        parser.error("timeout must be 1..900 seconds")
    bench = args.rvbench_root.resolve(strict=True)
    output = args.output_dir.absolute()
    output.mkdir(parents=True, exist_ok=True)
    os.environ["RVBENCH_ROOT"] = str(bench)
    sys.path.insert(0, str(bench / "src"))
    from rv_bench.core.materialize import materialise  # noqa: PLC0415
    from rv_bench.core.models import CoreConfig  # noqa: PLC0415
    from rv_bench.core.paths import BenchPaths  # noqa: PLC0415

    catalog = Catalog(ROOT, CATALOG)
    old = json.loads(BASE_AUDIT.read_bytes())
    if old["catalog_sha256"] != catalog.manifest_sha256:
        raise ValueError("initial audit differs from the sealed catalog")
    remaining = [row for row in old["entries"] if row["lint"]["status"] != "validated"
                 and row.get("prepared_patch_lint", {}).get("status") != "validated"]
    if args.keys:
        unknown = set(args.keys) - {row["config_key"] for row in remaining}
        if unknown:
            parser.error(f"keys are not in remaining corpus: {sorted(unknown)}")
        remaining = [row for row in remaining if row["config_key"] in args.keys]
    draft_root = ROOT / "configs/neutral-drafts" / CATALOG
    records = output / "entries"
    records.mkdir(exist_ok=True)
    for index, row in enumerate(remaining, 1):
        path = records / f"{row['config_key']}.json"
        if path.exists():
            print(f"{index}/{len(remaining)} {row['config_key']}: saved", flush=True)
            continue
        try:
            result = _run_one(row, catalog.get(row["config_key"]), draft_root, output,
                              bench, BenchPaths, CoreConfig, materialise, args.timeout)
        except Exception as exc:
            result = {"config_key": row["config_key"], "discover_status": "runner_error",
                      "reason": f"{type(exc).__name__}: {exc}"[:1000]}
        path.write_text(json.dumps(result, indent=2) + "\n")
        print(f"{index}/{len(remaining)} {row['config_key']}: "
              f"{result.get('preparation_status', 'n/a')} / {result.get('discover_status', 'not_run')}",
              flush=True)
    entries = [json.loads((records / f"{row['config_key']}.json").read_bytes()) for row in remaining]
    counts = {"selected": len(entries), "generator_recipes": sum(
        bool(json.loads((draft_root / f"{e['config_key']}.json").read_bytes()).get("preparation", {}).get("generator"))
        for e in entries), "prepared": sum(e.get("preparation_status") == "prepared" for e in entries),
        "generators_executed": sum(e.get("preparation_generated") is True for e in entries),
        "preparation_failed": sum(e.get("preparation_status") == "failed" for e in entries),
        "discover_validated": sum(e.get("discover_status") == "validated" for e in entries),
        "discover_failed": sum(e.get("discover_status") == "failed" for e in entries),
        "discover_not_run": sum(e.get("discover_status") in {"not_run", None} for e in entries),
        "runner_error": sum(e.get("discover_status") == "runner_error" for e in entries)}
    (output / "report.json").write_text(json.dumps({
        "schema_version": 1, "catalog": CATALOG, "catalog_sha256": catalog.manifest_sha256,
        "baseline_audit_sha256": _sha(BASE_AUDIT), "rvbench_revision": _git(bench, "rev-parse", "HEAD"),
        "discover_revision": _git(ROOT / "components/discover", "rev-parse", "HEAD"),
        "counts": counts, "entries": entries}, indent=2) + "\n")
    print(json.dumps(counts, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
