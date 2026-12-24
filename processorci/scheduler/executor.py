"""Resource-aware serial or parallel executor for one immutable job DAG."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from typing import Callable

from .plan import JobSpec, Plan
from .storage import atomic_json, file_lock, file_ref, proc_start_ticks, read_json


_GIB = 1024 ** 3
_HEX = re.compile(r"[0-9a-f]{32}\Z")
_TERMINAL = {"passed", "failed", "blocked", "crashed", "interrupted"}


@dataclass(frozen=True)
class SweepResult:
    sweep_id: str
    plan_id: str
    mode: str
    status: str
    jobs: dict[str, dict]
    started_at_ns: int
    finished_at_ns: int
    receipt_path: str

    def as_dict(self) -> dict:
        return {"schema_version": 1, "sweep_id": self.sweep_id,
                "plan_id": self.plan_id, "mode": self.mode,
                "status": self.status, "jobs": self.jobs,
                "started_at_ns": self.started_at_ns,
                "finished_at_ns": self.finished_at_ns,
                "receipt_path": self.receipt_path}


@dataclass
class _Active:
    job: JobSpec
    process: subprocess.Popen
    attempt: Path
    attempt_id: str
    cpu_ids: tuple[int, ...]
    deadline: float


def _available(path: Path) -> tuple[int, int]:
    data = Path("/proc/meminfo").read_text()
    match = re.search(r"^MemAvailable:\s+(\d+) kB$", data, re.M)
    if match is None:
        raise ValueError("host memory availability is unavailable")
    location = path
    while not location.exists():
        if location == location.parent:
            raise ValueError("scratch volume is unavailable")
        location = location.parent
    return int(match.group(1)) * 1024, shutil.disk_usage(location).free


def _persist_plan(plan: Plan, root: Path) -> Path:
    path = root / "plans" / f"{plan.plan_id}.json"
    if path.exists():
        if Plan.from_dict(read_json(path)).as_dict() != plan.as_dict():
            raise ValueError("stored plan differs from immutable identity")
    else:
        atomic_json(path, plan.as_dict())
    return path


def _safe_kill(pid: int, ticks: int | None) -> None:
    if ticks is None or proc_start_ticks(pid) != ticks:
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _empty_logs(attempt: Path) -> tuple[dict, dict]:
    for name in ("stdout.log", "stderr.log"):
        path = attempt / name
        if not path.exists():
            path.touch(exist_ok=False)
    return file_ref(attempt / "stdout.log"), file_ref(attempt / "stderr.log")


def _fallback(job: JobSpec, attempt: Path, attempt_id: str,
              status: str, reason: str, started_at_ns: int | None = None) -> dict:
    stdout, stderr = _empty_logs(attempt)
    receipt = {"schema_version": 1, "job_id": job.job_id,
               "attempt_id": attempt_id, "status": status, "reason": reason,
               "exit_code": None, "started_at_ns": started_at_ns or time.time_ns(),
               "finished_at_ns": time.time_ns(), "cpu_ids": [],
               "resources": job.resources.as_dict(), "stdout": stdout, "stderr": stderr,
               "scratch_bytes": None, "work_dir": str(attempt / "work")}
    atomic_json(attempt / "attempt.json", receipt)
    return receipt


def _verify_receipt(job: JobSpec, attempt: Path, attempt_id: str) -> dict:
    receipt = read_json(attempt / "attempt.json")
    if (receipt.get("schema_version") != 1 or receipt.get("job_id") != job.job_id
            or receipt.get("attempt_id") != attempt_id
            or receipt.get("status") not in _TERMINAL):
        raise ValueError("worker receipt identity or status changed")
    for name in ("stdout", "stderr"):
        if receipt.get(name) != file_ref(attempt / f"{name}.log"):
            raise ValueError("worker log differs from its receipt")
    return receipt


def _recover(plan: Plan, root: Path) -> None:
    """Fence orphan workers and preserve their partial logs as interrupted."""
    for job in plan.jobs:
        parent = root / "jobs" / job.job_id / "attempts"
        if not parent.exists():
            continue
        for attempt in sorted(parent.iterdir()):
            if attempt.is_symlink() or not attempt.is_dir() or not _HEX.fullmatch(attempt.name):
                raise ValueError("scheduler attempt directory is malformed")
            if (attempt / "attempt.json").exists():
                _verify_receipt(job, attempt, attempt.name)
                continue
            for name in ("command.json", "launch.json"):
                path = attempt / name
                if path.exists():
                    row = read_json(path)
                    if type(row.get("pid")) is int:
                        _safe_kill(row["pid"], row.get("start_ticks"))
            launched = (read_json(attempt / "launch.json").get("started_at_ns")
                        if (attempt / "launch.json").exists() else None)
            _fallback(job, attempt, attempt.name, "interrupted",
                      "missing_attempt_receipt", launched)


def _make_attempt(root: Path, job: JobSpec) -> tuple[Path, str]:
    attempt_id = uuid.uuid4().hex
    attempt = root / "jobs" / job.job_id / "attempts" / attempt_id
    attempt.mkdir(parents=True, mode=0o700, exist_ok=False)
    (attempt / "work").mkdir(mode=0o700)
    return attempt, attempt_id


def _block(root: Path, job: JobSpec, reason: str) -> dict:
    attempt, attempt_id = _make_attempt(root, job)
    return _fallback(job, attempt, attempt_id, "blocked", reason)


def _launch(root: Path, job: JobSpec, cpu_ids: tuple[int, ...]) -> _Active:
    attempt, attempt_id = _make_attempt(root, job)
    atomic_json(attempt / "manifest.json", {
        "job": job.as_dict(), "attempt_id": attempt_id,
        "attempt_dir": str(attempt), "cpu_ids": list(cpu_ids)})
    package_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(package_root), env.get("PYTHONPATH", "")))
    process = subprocess.Popen(
        [sys.executable, "-m", "processorci.scheduler.worker",
         "--manifest", str(attempt / "manifest.json")],
        cwd=package_root, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)
    started = time.time_ns()
    atomic_json(attempt / "launch.json", {
        "pid": process.pid, "start_ticks": proc_start_ticks(process.pid),
        "started_at_ns": started})
    return _Active(job, process, attempt, attempt_id, cpu_ids,
                   time.monotonic() + job.resources.timeout_seconds + 5)


def _collect(active: _Active) -> dict:
    worker = active.process
    if worker.poll() is None and time.monotonic() >= active.deadline:
        command = active.attempt / "command.json"
        if command.exists():
            row = read_json(command)
            _safe_kill(row["pid"], row.get("start_ticks"))
        launch = read_json(active.attempt / "launch.json")
        _safe_kill(launch["pid"], launch.get("start_ticks"))
        worker.wait(timeout=5)
    if worker.poll() is None:
        raise RuntimeError("attempt is still running")
    receipt_path = active.attempt / "attempt.json"
    if receipt_path.exists():
        receipt = _verify_receipt(active.job, active.attempt, active.attempt_id)
        if worker.returncode != 0 and receipt["status"] == "passed":
            raise ValueError("worker exited with failure after claiming pass")
        return receipt
    command = active.attempt / "command.json"
    if command.exists():
        row = read_json(command)
        _safe_kill(row["pid"], row.get("start_ticks"))
    status = "interrupted" if worker.returncode is not None and worker.returncode < 0 else "crashed"
    return _fallback(active.job, active.attempt, active.attempt_id, status,
                     "worker_left_no_receipt")


def _result_status(results: dict[str, dict], *, complete: bool) -> str:
    if not complete:
        return "running"
    statuses = {row["status"] for row in results.values()}
    return ("failed" if statuses & {"failed", "crashed", "interrupted"} else
            "blocked" if "blocked" in statuses else "passed")


def run_plan(
    plan: Plan, state_root: Path, *, mode: str = "serial", max_jobs: int = 1,
    cpu_budget: int | None = None, memory_budget_bytes: int = 12 * _GIB,
    scratch_budget_bytes: int = 4 * _GIB, admission_timeout_seconds: float = 60,
    resource_probe: Callable[[Path], tuple[int, int]] = _available,
    fail_fast: bool = False,
) -> SweepResult:
    """Run the same pinned DAG in either mode, preserving every attempt.

    A single state-root lock prevents competing sweep coordinators from
    racing recovery and launch. Jobs within one plan still overlap whenever
    their dependencies and declared resource needs permit it.
    """
    Plan.from_dict(plan.as_dict())
    if (mode not in {"serial", "parallel"} or type(max_jobs) is not int or max_jobs < 1
            or any(type(value) is not int or value <= 0 for value in (
                memory_budget_bytes, scratch_budget_bytes))
            or not isinstance(admission_timeout_seconds, (int, float))
            or admission_timeout_seconds <= 0):
        raise ValueError("scheduler mode or budget is invalid")
    allowed_cpus = tuple(sorted(os.sched_getaffinity(0)))
    budget_cpu = len(allowed_cpus) if cpu_budget is None else cpu_budget
    if type(budget_cpu) is not int or not 1 <= budget_cpu <= len(allowed_cpus):
        raise ValueError("CPU budget exceeds available affinity")
    max_active = 1 if mode == "serial" else max_jobs
    root = Path(state_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    with file_lock(root / ".scheduler.lock"):
        _persist_plan(plan, root)
        _recover(plan, root)
        sweep_id = uuid.uuid4().hex
        sweep_path = root / "sweeps" / f"{sweep_id}.json"
        started = time.time_ns()
        results: dict[str, dict] = {}
        pending = {job.name for job in plan.jobs}
        by_name = {job.name: job for job in plan.jobs}
        active: dict[str, _Active] = {}
        cores = sorted({job.core_key for job in plan.jobs})
        core_cursor = 0
        wait_since: dict[str, float] = {}

        def snapshot(complete: bool = False) -> None:
            atomic_json(sweep_path, {
                "schema_version": 1, "sweep_id": sweep_id, "plan_id": plan.plan_id,
                "mode": mode, "status": _result_status(results, complete=complete),
                "jobs": results, "active": {name: row.attempt_id
                                               for name, row in active.items()},
                "pending": sorted(pending), "started_at_ns": started,
                "finished_at_ns": time.time_ns() if complete else None})

        snapshot()
        while pending or active:
            progressed = False
            for name, item in tuple(active.items()):
                if item.process.poll() is None and time.monotonic() < item.deadline:
                    continue
                results[name] = _collect(item)
                del active[name]
                progressed = True
            for name in sorted(tuple(pending)):
                job = by_name[name]
                if any(dep in results and results[dep]["status"] != "passed"
                       for dep in job.dependencies):
                    results[name] = _block(root, job, "dependency_not_passed")
                    pending.remove(name)
                    progressed = True
            if fail_fast and any(row["status"] in {"failed", "crashed", "interrupted"}
                                 for row in results.values()):
                for name in sorted(pending):
                    results[name] = _block(root, by_name[name], "fail_fast")
                pending.clear()
                progressed = True
            ready = [by_name[name] for name in pending
                     if all(dep in results and results[dep]["status"] == "passed"
                            for dep in by_name[name].dependencies)]
            for job in tuple(ready):
                need = job.resources
                if (need.cpu > budget_cpu or need.memory_bytes > memory_budget_bytes
                        or need.scratch_bytes > scratch_budget_bytes):
                    results[job.name] = _block(root, job, "resource_request_exceeds_budget")
                    pending.remove(job.name)
                    progressed = True
            ready = [job for job in ready if job.name in pending]
            while ready and len(active) < max_active:
                occupied_cpu = {cpu for item in active.values() for cpu in item.cpu_ids}
                free_cpu = tuple(cpu for cpu in allowed_cpus[:budget_cpu]
                                 if cpu not in occupied_cpu)
                used_memory = sum(item.job.resources.memory_bytes for item in active.values())
                used_scratch = sum(item.job.resources.scratch_bytes for item in active.values())
                used_exclusive = {name for item in active.values()
                                  for name in item.job.resources.exclusive}
                host_memory, host_scratch = resource_probe(root)
                selected = None
                for offset in range(len(cores)):
                    core = cores[(core_cursor + offset) % len(cores)]
                    for job in sorted(ready, key=lambda item: item.name):
                        need = job.resources
                        if (job.core_key == core and need.cpu <= len(free_cpu)
                                and used_memory + need.memory_bytes <= memory_budget_bytes
                                and used_scratch + need.scratch_bytes <= scratch_budget_bytes
                                and need.memory_bytes <= host_memory
                                and need.scratch_bytes <= host_scratch
                                and not used_exclusive.intersection(need.exclusive)):
                            selected = job
                            core_cursor = (core_cursor + offset + 1) % len(cores)
                            break
                    if selected is not None:
                        break
                if selected is None:
                    break
                ids = free_cpu[:selected.resources.cpu]
                active[selected.name] = _launch(root, selected, ids)
                pending.remove(selected.name)
                ready.remove(selected)
                progressed = True
            if not active and ready:
                now = time.monotonic()
                for job in ready:
                    wait_since.setdefault(job.name, now)
                    if now - wait_since[job.name] >= admission_timeout_seconds:
                        results[job.name] = _block(root, job, "host_resources_unavailable")
                        pending.remove(job.name)
                        progressed = True
            if progressed:
                snapshot()
            elif pending or active:
                time.sleep(0.05)
        snapshot(complete=True)
        result = read_json(sweep_path)
        return SweepResult(sweep_id, plan.plan_id, mode, result["status"],
                           results, started, result["finished_at_ns"], str(sweep_path))
