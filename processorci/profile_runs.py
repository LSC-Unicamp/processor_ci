"""Plan independent runs for exact admitted profile versions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from typing import Iterable

from processorci.profile_admission import load_admitted_profile
from processorci.registry import CoreRegistry
from processorci.scheduler import JobSpec, ResourceNeed, build_plan


_GIB = 1024 ** 3


def select_profiles(*, state_root: Path, repository_root: Path,
                    component_pins: dict[str, str], core_key: str | None = None
                    ) -> tuple[tuple[str, dict], ...]:
    """Freeze every selected, still-valid admission before constructing a plan."""
    state = Path(state_root).resolve()
    cores = CoreRegistry(state / "registry.json")._read()["cores"]
    if core_key is not None and core_key not in cores:
        raise ValueError("selected core is not tracked")
    selected = []
    for key in sorted((core_key,) if core_key is not None else cores):
        entry = cores[key]
        for profile_id in sorted(entry.get("profiles", {})):
            profile = load_admitted_profile(
                core_key=key, profile_id=profile_id, state_root=state,
                repository_root=repository_root, pins=component_pins)
            selected.append((key, profile))
    if not selected:
        raise ValueError("no admitted profiles match this selection")
    return tuple(selected)


def build_profile_plan(profiles: Iterable[tuple[str, dict]], *, state_root: Path,
                       component_pins: dict[str, str], processorci_revision: str):
    """One source/config/Wrapper pinned scheduler job per profile version."""
    state = Path(state_root).resolve()
    pins = dict(component_pins)
    pins["processorci"] = processorci_revision
    prefix = (sys.executable, "-m", "processorci.cli", "--state-root", str(state))
    jobs = []
    for core_key, profile in profiles:
        if profile["core_key"] != core_key:
            raise ValueError("selected profile core differs")
        identity = hashlib.sha256(json.dumps({
            "core_key": core_key, "profile_id": profile["profile_id"],
            "version": profile["version"],
            "source": profile["source_revision"],
            "config": profile["config_sha256"],
            "wrapper": profile["wrapper_candidate_sha256"],
            "pins": pins,
        }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        jobs.append(JobSpec.create(
            name=f"profile/{identity}",
            core_key=core_key, source_sha=profile["source_revision"],
            config_digest=profile["config_sha256"], component_pins=pins,
            stage="admitted_profile", target_id="host_inventory",
            selection_digest=identity,
            argv=(*prefix, "profile-execute", core_key, profile["profile_id"]),
            resources=ResourceNeed(4, 24 * _GIB, 12 * _GIB, 7200),
            environment={"PROCESSORCI_PLAN_REVISION": processorci_revision},
        ))
    if not jobs:
        raise ValueError("profile plan has no jobs")
    return build_plan(jobs)


def summarize_profile_sweep(sweep, plan, scheduler_root: Path) -> dict:
    """Use the selected run receipt status, not the scheduler exit alone."""
    jobs = {}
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
            selected_core, selected_profile = job.argv[-2:]
            if (not isinstance(value, dict)
                    or not isinstance(value.get("summary"), dict)
                    or value.get("core_key") != selected_core
                    or value.get("profile_id") != selected_profile
                    or value.get("source_sha") != job.source_sha
                    or value.get("config_digest") != job.config_digest
                    or value.get("status") not in {
                        "passed", "blocked", "unsupported", "failed", "crashed"}):
                raise ValueError("profile job returned a mismatched result")
            jobs[job.name] = {"status": value["status"],
                              "reason": value.get("summary", {}).get("reason", ""),
                              "run_id": value["run_id"],
                              "profile_id": value["profile_id"],
                              "job_id": job.job_id}
        except (OSError, ValueError, KeyError, TypeError):
            jobs[job.name] = {"status": "crashed", "reason": "profile job result is invalid",
                              "job_id": job.job_id}
    statuses = {row["status"] for row in jobs.values()}
    status = ("failed" if statuses & {"failed", "crashed", "interrupted"} else
              "blocked" if "blocked" in statuses else
              "unsupported" if "unsupported" in statuses else "passed")
    return {"schema_version": 1, "batch_id": sweep.sweep_id,
            "plan_id": plan.plan_id, "status": status,
            "counts": {name: sum(row["status"] == name for row in jobs.values())
                       for name in ("passed", "failed", "blocked", "unsupported",
                                    "crashed", "interrupted")},
            "jobs": jobs}
