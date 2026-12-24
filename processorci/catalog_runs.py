"""Plan and execute isolated, named catalog intake jobs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Iterable

from processorci.catalog import Catalog, CatalogEntry
from processorci.contracts import contract_api
from processorci.repository import RepositoryError, fetch_repository
from processorci.results import RunStore
from processorci.scheduler import JobSpec, ResourceNeed, build_plan
from processorci.workflow import onboard


_GIB = 1024 ** 3


def build_catalog_plan(
    entries: Iterable[CatalogEntry], *, state_root: Path,
    component_pins: dict[str, str], processorci_revision: str,
):
    """One immutable, resource-bounded job per named configuration."""
    state = Path(state_root).resolve()
    pins = dict(component_pins)
    pins["processorci"] = processorci_revision
    prefix = (sys.executable, "-m", "processorci.cli", "--state-root", str(state))
    jobs = []
    for entry in entries:
        identity = hashlib.sha256(json.dumps({
            "ref": entry.ref, "config": entry.config_sha256,
            "source": entry.source_revision, "pins": pins,
        }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        jobs.append(JobSpec.create(
            name=f"catalog/{entry.config_key}",
            core_key=entry.core_key or f"unsupported/{entry.config_key}",
            source_sha=entry.source_revision,
            config_digest=entry.config_sha256,
            component_pins=pins,
            stage="catalog_intake", target_id="source_and_config",
            selection_digest=identity,
            argv=(*prefix, "catalog-execute", entry.ref,
                  "--config-sha256", entry.config_sha256,
                  "--source-revision", entry.source_revision),
            resources=ResourceNeed(4, 24 * _GIB, 12 * _GIB, 7200),
            environment={"PROCESSORCI_PLAN_REVISION": processorci_revision},
        ))
    return build_plan(jobs)


def _checked_source_paths(entry: CatalogEntry, source_root: Path) -> dict[str, str]:
    raw = json.loads(entry.config_path.read_bytes())
    legacy = contract_api().load_legacy(
        raw, config_key=entry.config_key, adapter_version=entry.catalog_id)
    paths = legacy.rtl_paths("simulation")
    if not paths or len(paths) != len(set(paths)):
        raise ValueError("selected source list is empty or duplicated")
    includes = raw.get("include_dirs", [])
    if not isinstance(includes, list) or any(not isinstance(item, str) for item in includes):
        raise ValueError("selected include directories are malformed")
    checked: dict[str, str] = {}
    for name in [*paths, *includes]:
        relative = Path(name)
        root_include = name == "." and name in includes and name not in paths
        if (relative.is_absolute() or (not relative.parts and not root_include)
                or ".." in relative.parts
                or relative.as_posix() != name):
            raise ValueError(f"selected source path is unsafe: {name}")
        path = source_root / relative
        if (path.is_symlink() or not path.exists()
                or not path.resolve(strict=True).is_relative_to(source_root)):
            raise ValueError(f"selected source path is unavailable: {name}")
        if name in paths:
            if not path.is_file():
                raise ValueError(f"selected HDL file is not regular: {name}")
            checked[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif not path.is_dir():
            raise ValueError(f"selected include directory is not a directory: {name}")
    return checked


def execute_catalog_entry(
    *, repository_root: Path, state_root: Path, ref: str,
    expected_config_sha256: str, expected_source_revision: str,
    component_pins: dict[str, str],
    fetcher=fetch_repository,
    workflow_runner=onboard,
) -> dict[str, Any]:
    """Preflight one locked profile, then run the checked neutral workflow."""
    catalog_id, separator, key = ref.partition(":")
    if not separator or not key:
        raise ValueError("config ref must be CATALOG:KEY")
    entry = Catalog(repository_root, catalog_id).get(key)
    if (entry.config_sha256 != expected_config_sha256
            or entry.source_revision != expected_source_revision):
        raise ValueError("catalog job differs from pinned config or source")
    state = Path(state_root).resolve() / "catalog-profiles" / catalog_id / key
    store = RunStore(state)
    run_id = store.start_run(
        entry.core_key or f"unsupported/{key}", "catalog-locked",
        entry.source_revision, entry.config_sha256, component_pins,
    )
    store.record_artifact(run_id, "catalog", entry.config_path)
    store.record_stage(run_id, "catalog", "passed", details=entry.as_dict())

    def finish(status: str, reason: str, *, source_status: str = "blocked") -> dict[str, Any]:
        store.record_stage(run_id, "source", source_status, details={"reason": reason})
        for stage in ("discover", "wrapper", "inspector", "tests", "perf"):
            store.record_stage(run_id, stage, "blocked", details={"reason": reason})
        store.finish_run(run_id, status, summary={
            "reason": reason, "catalog_ref": entry.ref,
            "config_sha256": entry.config_sha256,
            "source_revision": entry.source_revision,
        })
        return {"status": status, "reason": reason, "run_id": run_id,
                "catalog_ref": entry.ref, "receipt": str(state / "runs" / run_id / "receipt.json"),
                }

    if entry.core_key is None:
        return finish("unsupported", "catalog repository is outside the GitHub URL intake")
    if entry.patch_required:
        return finish("unsupported", "catalog source requires an unimported reviewed patch recipe")
    try:
        revision = fetcher(entry.repository, Path(state_root) / "repositories",
                           selected_sha=entry.source_revision)
        if revision.sha != entry.source_revision or not revision.assets.complete:
            return finish("blocked", "locked source revision or its assets are unavailable")
        hashes = _checked_source_paths(entry, revision.checkout)
    except (RepositoryError, OSError, ValueError) as exc:
        return finish("blocked", f"catalog source preflight failed: {exc}")
    store.record_stage(run_id, "source", "passed", details={
        "source_revision": revision.sha, "selected_source_sha256": hashes,
    })
    try:
        workflow = workflow_runner(
            entry.repository, state_root=state, repository_root=repository_root,
            source_sha=entry.source_revision, top_module=entry.top_module,
            catalog_config_path=entry.config_path,
            catalog_config_sha256=entry.config_sha256,
            allow_locked_initial=True,
        )
        status = workflow["status"]
        if status not in {"passed", "blocked", "unsupported", "failed", "crashed"}:
            raise ValueError("catalog workflow returned an invalid status")
        workflow_id = workflow["run_id"]
        store.record_stage(run_id, "workflow", status, details={
            "run_id": workflow_id,
            "scope": "fresh neutral workflow; historical wrapper status is provenance",
        })
        store.finish_run(run_id, status, summary={
            "catalog_ref": entry.ref, "config_sha256": entry.config_sha256,
            "source_revision": entry.source_revision,
            "workflow_run_id": workflow_id,
        })
        return {"status": status, "reason": workflow.get("summary", {}).get("reason", ""),
                "run_id": workflow_id, "preflight_run_id": run_id,
                "catalog_ref": entry.ref,
                "receipt": str(state / "runs" / workflow_id / "receipt.json")}
    except (OSError, ValueError, RepositoryError) as exc:
        store.record_stage(run_id, "workflow", "failed", details={"reason": str(exc)})
        store.finish_run(run_id, "failed", summary={"reason": str(exc)})
        return {"status": "failed", "reason": f"catalog workflow failed: {exc}",
                "run_id": run_id, "catalog_ref": entry.ref,
                "receipt": str(state / "runs" / run_id / "receipt.json")}


def summarize_catalog_sweep(sweep, plan, scheduler_root: Path) -> dict[str, Any]:
    """Use nested workflow status, not scheduler exit zero, for batch outcome."""
    jobs: dict[str, dict[str, Any]] = {}
    for job in plan.jobs:
        attempt = sweep.jobs[job.name]
        if attempt["status"] != "passed":
            jobs[job.name] = {"status": attempt["status"],
                              "reason": attempt["reason"], "job_id": job.job_id}
            continue
        output = (scheduler_root / "jobs" / job.job_id / "attempts" /
                  attempt["attempt_id"] / "stdout.log")
        try:
            value = json.loads(output.read_bytes())
            expected_ref = job.argv[job.argv.index("catalog-execute") + 1]
            if (value.get("catalog_ref") != expected_ref
                    or value.get("status") not in {"passed", "blocked", "unsupported", "failed", "crashed"}):
                raise ValueError("catalog job returned a mismatched result")
            jobs[job.name] = {key: value[key] for key in
                              ("status", "reason", "run_id", "catalog_ref", "receipt")}
            jobs[job.name]["job_id"] = job.job_id
        except (OSError, ValueError, KeyError):
            jobs[job.name] = {"status": "crashed", "reason": "catalog job result is invalid",
                              "job_id": job.job_id}
    statuses = {row["status"] for row in jobs.values()}
    status = ("failed" if statuses & {"failed", "crashed", "interrupted"} else
              "blocked" if "blocked" in statuses else
              "unsupported" if "unsupported" in statuses else "passed")
    counts = {name: sum(row["status"] == name for row in jobs.values())
              for name in ("passed", "failed", "blocked", "unsupported", "crashed", "interrupted")}
    return {"schema_version": 1, "batch_id": sweep.sweep_id,
            "plan_id": plan.plan_id, "status": status, "counts": counts,
            "jobs": jobs}
