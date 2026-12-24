"""Execute one already reviewed Perf plan through its selected-job service."""

from __future__ import annotations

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
from dataclasses import asdict, dataclass
from typing import Callable, Sequence

from processorci.adapters.perf import PerfReadiness, _revision
from processorci.perf_measurements import normalize_selected_fpga_report


_HEX = re.compile(r"[0-9a-f]{64}\Z")
_TERMINAL = {"succeeded", "failed", "timed_out", "unsupported"}
_GIB = 1024 ** 3
_MAX_CLI_OUTPUT = 2 * 1024 * 1024


@dataclass(frozen=True)
class PerfExecution:
    status: str
    reason: str
    stage: str
    target_id: str
    job_id: str
    plan_digest: str
    start_argv: tuple[str, ...] = ()
    status_argv: tuple[str, ...] = ()
    result_argv: tuple[str, ...] = ()
    start_stdout_path: str | None = None
    start_stderr_path: str | None = None
    status_path: str | None = None
    result_path: str | None = None
    result_stderr_path: str | None = None
    native_receipt_path: str | None = None
    stdout_path: str | None = None
    stderr_path: str | None = None
    artifacts: tuple[tuple[str, str], ...] = ()
    measurement: dict | None = None

    def as_dict(self) -> dict:
        result = asdict(self)
        for key in ("start_argv", "status_argv", "result_argv"):
            result[key] = list(result[key])
        result["artifacts"] = [dict(path=path, sha256=digest)
                               for path, digest in self.artifacts]
        return result


def _sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Perf evidence is missing or nonregular: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_CLI_OUTPUT:
        raise ValueError(f"Perf JSON evidence is missing or oversized: {path}")
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"Perf JSON evidence is not an object: {path}")
    return value


def _available_bytes(path: Path) -> tuple[int, int]:
    meminfo = Path("/proc/meminfo").read_text()
    match = re.search(r"^MemAvailable:\s+(\d+) kB$", meminfo, re.M)
    if match is None:
        raise ValueError("MemAvailable is unavailable for Perf preflight")
    location = path
    while not location.exists():
        if location == location.parent:
            raise ValueError("Perf scratch volume is unavailable")
        location = location.parent
    return int(match.group(1)) * 1024, shutil.disk_usage(location).free


def _invoke(argv: tuple[str, ...], *, component: Path, output: Path,
            name: str, extra_python_paths: Sequence[Path], timeout: float) -> tuple[int, dict | None, Path, Path]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [*(str(Path(path).resolve(strict=True)) for path in extra_python_paths), str(component)]
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(output / "pycache")
    process = subprocess.Popen(argv, cwd=component, env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        code = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        stderr += b"\nPerf CLI timed out\n"
        code = -1
    stdout_path, stderr_path = output / f"{name}.json", output / f"{name}.stderr.log"
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)
    if len(stdout) > _MAX_CLI_OUTPUT or len(stderr) > _MAX_CLI_OUTPUT:
        raise ValueError(f"Perf {name} output exceeded bound")
    try:
        data = json.loads(stdout)
    except (UnicodeError, ValueError):
        data = None
    return code, data if isinstance(data, dict) else None, stdout_path, stderr_path


def _checked_reference(record: object, job_dir: Path) -> tuple[str, str]:
    if not isinstance(record, dict):
        raise ValueError("Perf native evidence reference is invalid")
    name, digest = record.get("path"), record.get("sha256")
    if not isinstance(name, str) or not isinstance(digest, str) or not _HEX.fullmatch(digest):
        raise ValueError("Perf native evidence reference is invalid")
    path = Path(name)
    if not path.is_absolute() or not path.resolve(strict=True).is_relative_to(job_dir):
        raise ValueError("Perf native evidence escaped selected job directory")
    if _sha(path) != digest:
        raise ValueError("Perf native evidence changed")
    return str(path), digest


def execute_perf_job(
    *, planned: PerfReadiness, component_root: Path, catalog_path: Path,
    output_root: Path, extra_python_paths: Sequence[Path] = (),
    resource_probe: Callable[[Path], tuple[int, int]] = _available_bytes,
    poll_seconds: float = 0.5,
) -> PerfExecution:
    """Start and collect a selected Perf job, without accepting a new plan.

    A resource shortage returns ``blocked`` before the start command. All other
    identity and evidence mismatches fail closed with ``ValueError``.
    """
    if (planned.status != "planned" or planned.stage not in {"asic", "fpga_metrics", "fpga_hardware"}
            or not planned.target_id or not planned.plan_path or not planned.plan_digest
            or not planned.catalog_sha256):
        raise ValueError("Perf execution requires a selected FPGA or ASIC plan")
    component = Path(component_root).resolve(strict=True)
    catalog = Path(catalog_path).resolve(strict=True)
    if (_revision(component) != planned.component_revision
            or _sha(catalog) != planned.catalog_sha256):
        raise ValueError("Perf component or catalog changed after planning")
    plan = _json(Path(planned.plan_path))
    job_id, digest = plan.get("job_id"), plan.get("plan_digest")
    if (not isinstance(job_id, str) or not _HEX.fullmatch(job_id)
            or digest != planned.plan_digest or not _HEX.fullmatch(digest)
            or plan.get("stage") != planned.stage
            or plan.get("input_receipt", {}).get("config_sha256") != planned.stage_config_sha256):
        raise ValueError("Perf plan identity changed before launch")
    encoded = json.dumps({key: value for key, value in plan.items()
                          if key != "plan_digest"}, sort_keys=True,
                         separators=(",", ":"), ensure_ascii=False,
                         allow_nan=False).encode()
    if hashlib.sha256(encoded).hexdigest() != digest:
        raise ValueError("Perf planned digest is invalid")
    expected = (sys.executable, "-m", "scripts.job_cli", "--catalog", str(catalog),
                "plan", "--stage", planned.stage, "--target", planned.target_id)
    if planned.argv != expected:
        raise ValueError("Perf planned public command changed")
    limits = plan.get("limits")
    if (not isinstance(limits, dict) or type(limits.get("wall_seconds")) is not int
            or not 0 < limits["wall_seconds"] <= 24 * 3600
            or not isinstance(plan.get("state_root"), str)):
        raise ValueError("Perf plan has invalid execution limits")
    state_root = Path(plan["state_root"])
    if not state_root.is_absolute():
        raise ValueError("Perf plan has relative state root")
    output = Path(output_root)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    available_memory, available_scratch = resource_probe(state_root)
    if available_memory < 12 * _GIB or available_scratch < 4 * _GIB:
        return PerfExecution("blocked", "Perf launch resource preflight failed",
                             planned.stage, planned.target_id, job_id, digest)
    prefix = expected[:5]
    start_argv = (*prefix, "start", "--stage", planned.stage, "--target", planned.target_id)
    code, started, start_out, start_err = _invoke(
        start_argv, component=component, output=output, name="start",
        extra_python_paths=extra_python_paths, timeout=90)
    if code or not started or started.get("job_id") != job_id or started.get("plan_digest") != digest:
        raise ValueError("Perf start rejected or changed selected job identity")
    status_argv = (*prefix, "status", "--job-id", job_id)
    result_argv = (*prefix, "result", "--job-id", job_id)
    deadline = time.monotonic() + limits["wall_seconds"] + 45
    latest = started
    status_path = start_out
    while latest.get("status") not in _TERMINAL:
        if time.monotonic() >= deadline:
            return PerfExecution("running", "Perf worker exceeded collection deadline",
                                 planned.stage, planned.target_id, job_id, digest,
                                 start_argv, status_argv, result_argv,
                                 str(start_out), str(start_err), str(status_path))
        time.sleep(min(max(poll_seconds, 0.01), max(0.01, deadline - time.monotonic())))
        code, latest, status_path, _ = _invoke(
            status_argv, component=component, output=output, name="status",
            extra_python_paths=extra_python_paths, timeout=30)
        if code or not latest or latest.get("job_id") != job_id or latest.get("plan_digest") != digest:
            raise ValueError("Perf status rejected or changed selected job identity")
    job_dir = state_root / job_id
    receipt_path = job_dir / "receipt.json"
    receipt = _json(receipt_path)
    if (receipt.get("job_id") != job_id or receipt.get("plan_digest") != digest
            or receipt.get("status") != latest["status"]):
        raise ValueError("Perf native receipt changed selected job identity")
    stdout_path, _ = _checked_reference(receipt.get("stdout"), job_dir)
    stderr_path, _ = _checked_reference(receipt.get("stderr"), job_dir)
    artifacts = tuple(_checked_reference(row, job_dir)
                      for row in receipt.get("artifacts", []))
    code, result, result_path, result_err = _invoke(
        result_argv, component=component, output=output, name="result",
        extra_python_paths=extra_python_paths, timeout=90)
    if (code == 0 and result is not None
            and (result.get("job_id") != job_id or result.get("plan_digest") != digest
                 or result.get("stage") != planned.stage)):
        raise ValueError("Perf result changed selected job identity")
    status = result.get("status") if code == 0 and result else latest["status"]
    reason = ("Perf selected job completed" if code == 0 and result
              else "Perf execution ended; result normalization was unavailable")
    measurement = None
    if (code == 0 and result is not None and status in {"partial", "measured"}
            and latest["status"] == "succeeded" and planned.stage == "fpga_metrics"):
        measurement = normalize_selected_fpga_report(
            plan=plan, receipt=receipt, artifacts=artifacts,
            target_id=planned.target_id, source_revision=planned.source_revision,
            stage_config_sha256=planned.stage_config_sha256)
        if measurement is not None:
            status = "measured"
            reason = "Perf selected FPGA report normalized from pinned native evidence"
    return PerfExecution(status, reason, planned.stage, planned.target_id,
                         job_id, digest, start_argv, status_argv, result_argv,
                         str(start_out), str(start_err), str(status_path),
                         str(result_path), str(result_err), str(receipt_path),
                         stdout_path, stderr_path, artifacts, measurement)
