"""Run one immutable job in a child process and write one atomic attempt receipt."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import time

from .plan import JobSpec
from .storage import atomic_json, file_ref, proc_start_ticks, read_json, work_bytes


_MAX_LOG_BYTES = 64 * 1024 * 1024


def _kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run_worker(manifest_path: Path) -> int:
    manifest = read_json(manifest_path)
    if set(manifest) != {"job", "attempt_id", "attempt_dir", "cpu_ids"}:
        raise ValueError("worker manifest has invalid fields")
    job = JobSpec.from_dict(manifest["job"])
    attempt_id = manifest["attempt_id"]
    attempt = Path(manifest["attempt_dir"]).resolve(strict=True)
    if (not isinstance(attempt_id, str) or not attempt_id
            or not isinstance(manifest["cpu_ids"], list)
            or len(manifest["cpu_ids"]) != job.resources.cpu
            or any(type(cpu) is not int or cpu < 0 for cpu in manifest["cpu_ids"])
            or attempt.name != attempt_id
            or not manifest_path.resolve(strict=True).is_relative_to(attempt)):
        raise ValueError("worker attempt identity is invalid")
    work = attempt / "work"
    if work.is_symlink() or not work.is_dir():
        raise ValueError("worker scratch directory is invalid")
    os.sched_setaffinity(0, set(manifest["cpu_ids"]))
    env = os.environ.copy()
    env.update(dict(job.environment))
    env.update({"OMP_NUM_THREADS": str(job.resources.cpu),
                "OPENBLAS_NUM_THREADS": str(job.resources.cpu),
                "MKL_NUM_THREADS": str(job.resources.cpu),
                "MAKEFLAGS": f"-j{job.resources.cpu}",
                "PROCESSORCI_JOB_ID": job.job_id,
                "PROCESSORCI_ATTEMPT_ID": attempt_id,
                "PROCESSORCI_WORK_ROOT": str(work)})
    stdout = attempt / "stdout.log"
    stderr = attempt / "stderr.log"
    started = time.time_ns()

    def cap_address_space() -> None:
        limit = job.resources.memory_bytes
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))

    with stdout.open("xb") as out, stderr.open("xb") as err:
        command = subprocess.Popen(
            job.argv, cwd=work, env=env, stdin=subprocess.DEVNULL,
            stdout=out, stderr=err, start_new_session=True,
            preexec_fn=cap_address_space)
        atomic_json(attempt / "command.json", {
            "pid": command.pid, "start_ticks": proc_start_ticks(command.pid)})
        deadline = time.monotonic() + job.resources.timeout_seconds
        reason = "exit_zero"
        while True:
            code = command.poll()
            if code is not None:
                if code:
                    reason = "exit_nonzero"
                break
            if time.monotonic() >= deadline:
                reason = "timeout"
            elif work_bytes(work) > job.resources.scratch_bytes:
                reason = "scratch_limit"
            elif stdout.stat().st_size > _MAX_LOG_BYTES or stderr.stat().st_size > _MAX_LOG_BYTES:
                reason = "log_limit"
            if reason != "exit_zero":
                _kill_group(command.pid)
                command.wait()
                break
            time.sleep(0.05)
        out.flush()
        err.flush()
        os.fsync(out.fileno())
        os.fsync(err.fileno())
    receipt = {
        "schema_version": 1, "job_id": job.job_id,
        "attempt_id": attempt_id, "status": "passed" if reason == "exit_zero" else "failed",
        "reason": reason, "exit_code": command.returncode,
        "started_at_ns": started, "finished_at_ns": time.time_ns(),
        "cpu_ids": manifest["cpu_ids"], "resources": job.resources.as_dict(),
        "stdout": file_ref(stdout), "stderr": file_ref(stderr),
        "scratch_bytes": work_bytes(work), "work_dir": str(work),
    }
    atomic_json(attempt / "attempt.json", receipt)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        return run_worker(args.manifest)
    except Exception as exc:
        # A crash is classified by the parent, which retains any partial logs.
        print(f"scheduler worker crashed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
