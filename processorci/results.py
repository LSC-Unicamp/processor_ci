"""Immutable attempt logs and a bounded raw-log window for core revisions."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}\Z")
_ID = re.compile(r"[0-9a-f]{32}\Z")
_STAGE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
_TERMINAL = {"passed", "failed", "blocked", "unsupported", "crashed"}
_MAX_ARTIFACT_BYTES = 64 * 1024 * 1024


def _atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    _atomic_bytes(path, (json.dumps(value, sort_keys=True, indent=2) + "\n").encode())


def _outcome_change(old: str | None, new: str | None) -> str:
    passes = {"passed", "validated", "success"}
    if new is None:
        return "not_run"
    if old is None:
        return "new_pass" if new in passes else "new_failure"
    if old in passes and new not in passes:
        return "new_failure"
    if old not in passes and new in passes:
        return "fixed_failure"
    if old == new:
        return "unchanged_pass" if new in passes else "unchanged_failure"
    return "changed_failure"


def _case_status(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("status"), str):
        return value["status"]
    return None


@contextmanager
def _lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


class RunStore:
    """Store one receipt per run and never reuse a log or attempt identifier.

    `root/runs/<run_id>/receipt.json` is the durable index for each run.
    Stage logs live below that run and are pruned after three newer tested
    source SHAs for the same core and tracked branch reach a terminal state.
    The compact receipt remains available for older revisions.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.runs = self.root / "runs"
        self.locks = self.root / ".locks"
        self.runs.mkdir(parents=True, exist_ok=True)

    def _path(self, run_id: str) -> Path:
        if not _ID.fullmatch(run_id):
            raise ValueError("invalid run ID")
        return self.runs / run_id

    def _receipt(self, run_id: str) -> dict[str, Any]:
        return json.loads((self._path(run_id) / "receipt.json").read_text())

    def _run_lock(self, run_id: str) -> Path:
        return self.locks / f"run-{run_id}.lock"

    def _group_lock(self, core_key: str, branch: str) -> Path:
        key = hashlib.sha256(f"{core_key}\0{branch}".encode()).hexdigest()
        return self.locks / f"group-{key}.lock"

    def start_run(
        self,
        core_key: str,
        branch: str,
        source_sha: str,
        config_digest: str | None,
        component_pins: dict[str, str],
        *,
        target_digest: str | None = None,
        package_digests: dict[str, str] | None = None,
    ) -> str:
        if not core_key or not branch or "\x00" in core_key + branch:
            raise ValueError("core key and branch must be nonempty")
        if not _SHA.fullmatch(source_sha):
            raise ValueError("source SHA must be a full Git SHA")
        if config_digest is not None and not _SHA.fullmatch(config_digest):
            raise ValueError("invalid config digest")
        if target_digest is not None and not _SHA.fullmatch(target_digest):
            raise ValueError("invalid target digest")
        if not isinstance(component_pins, dict) or any(
            not name or not _SHA.fullmatch(pin)
            for name, pin in component_pins.items()
        ):
            raise ValueError("component pins must be full Git SHAs")
        if package_digests is not None and (
            not isinstance(package_digests, dict) or any(
                not name or not _SHA.fullmatch(digest)
                for name, digest in package_digests.items()
            )
        ):
            raise ValueError("package digests must be full hashes")
        run_id = uuid.uuid4().hex
        directory = self._path(run_id)
        directory.mkdir()
        receipt: dict[str, Any] = {
            "schema_version": 1,
            "run_id": run_id,
            "core_key": core_key,
            "branch": branch,
            "source_sha": source_sha,
            "config_digest": config_digest,
            "component_pins": dict(sorted(component_pins.items())),
            "target_digest": target_digest,
            "package_digests": dict(sorted((package_digests or {}).items())),
            "started_at_ns": time.time_ns(),
            "finished_at_ns": None,
            "status": "running",
            "summary": {},
            "attempts": [],
            "artifacts": [],
            "raw_logs_available": True,
            "raw_artifacts_available": True,
        }
        _atomic_json(directory / "receipt.json", receipt)
        return run_id

    def bind_config(self, run_id: str, config_digest: str) -> None:
        """Attach the Discover-produced config identity before run completion."""
        if not _SHA.fullmatch(config_digest):
            raise ValueError("invalid config digest")
        with _lock(self._run_lock(run_id)):
            receipt = self._receipt(run_id)
            if receipt["status"] != "running":
                raise ValueError("cannot change a completed run")
            previous = receipt["config_digest"]
            if previous is not None and previous != config_digest:
                raise ValueError("config identity is already bound")
            receipt["config_digest"] = config_digest
            _atomic_json(self._path(run_id) / "receipt.json", receipt)

    def bind_target(self, run_id: str, target_digest: str) -> None:
        if not _SHA.fullmatch(target_digest):
            raise ValueError("invalid target digest")
        with _lock(self._run_lock(run_id)):
            receipt = self._receipt(run_id)
            if receipt["status"] != "running":
                raise ValueError("cannot change a completed run")
            previous = receipt["target_digest"]
            if previous is not None and previous != target_digest:
                raise ValueError("target identity is already bound")
            receipt["target_digest"] = target_digest
            _atomic_json(self._path(run_id) / "receipt.json", receipt)

    def bind_packages(self, run_id: str, package_digests: dict[str, str]) -> None:
        if not isinstance(package_digests, dict) or any(
            not name or not _SHA.fullmatch(digest)
            for name, digest in package_digests.items()
        ):
            raise ValueError("package digests must be full hashes")
        with _lock(self._run_lock(run_id)):
            receipt = self._receipt(run_id)
            if receipt["status"] != "running":
                raise ValueError("cannot change a completed run")
            previous = receipt["package_digests"]
            if previous and previous != package_digests:
                raise ValueError("package identities are already bound")
            receipt["package_digests"] = dict(sorted(package_digests.items()))
            _atomic_json(self._path(run_id) / "receipt.json", receipt)

    def record_stage(
        self,
        run_id: str,
        stage: str,
        status: str,
        stdout: str | bytes = b"",
        stderr: str | bytes = b"",
        *,
        details: dict[str, Any] | None = None,
    ) -> str:
        if not _STAGE.fullmatch(stage):
            raise ValueError("invalid stage name")
        if not status or not isinstance(status, str):
            raise ValueError("invalid stage status")
        stdout_bytes = stdout.encode() if isinstance(stdout, str) else bytes(stdout)
        stderr_bytes = stderr.encode() if isinstance(stderr, str) else bytes(stderr)
        attempt_id = uuid.uuid4().hex
        with _lock(self._run_lock(run_id)):
            receipt = self._receipt(run_id)
            if receipt["status"] != "running":
                raise ValueError("cannot append to a completed run")
            log_dir = self._path(run_id) / "logs" / attempt_id
            _atomic_bytes(log_dir / "stdout.log", stdout_bytes)
            _atomic_bytes(log_dir / "stderr.log", stderr_bytes)
            attempt = {
                "attempt_id": attempt_id,
                "stage": stage,
                "status": status,
                "finished_at_ns": time.time_ns(),
                "details": details or {},
                "stdout": {"path": f"logs/{attempt_id}/stdout.log",
                           "sha256": hashlib.sha256(stdout_bytes).hexdigest(),
                           "bytes": len(stdout_bytes)},
                "stderr": {"path": f"logs/{attempt_id}/stderr.log",
                           "sha256": hashlib.sha256(stderr_bytes).hexdigest(),
                           "bytes": len(stderr_bytes)},
            }
            receipt["attempts"].append(attempt)
            _atomic_json(self._path(run_id) / "receipt.json", receipt)
        return attempt_id

    def record_artifact(self, run_id: str, stage: str, source_path: str | Path) -> str:
        """Copy a bounded regular file before its producer's scratch is cleaned."""
        if not _STAGE.fullmatch(stage):
            raise ValueError("invalid stage name")
        source = Path(source_path)
        info = source.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_ARTIFACT_BYTES:
            raise ValueError("artifact must be a bounded regular file")
        data = source.read_bytes()
        if len(data) != info.st_size:
            raise ValueError("artifact changed while copying")
        artifact_id = uuid.uuid4().hex
        with _lock(self._run_lock(run_id)):
            receipt = self._receipt(run_id)
            if receipt["status"] != "running":
                raise ValueError("cannot append to a completed run")
            relative = f"artifacts/{artifact_id}/data"
            _atomic_bytes(self._path(run_id) / relative, data)
            receipt["artifacts"].append({
                "artifact_id": artifact_id,
                "stage": stage,
                "name": source.name,
                "path": relative,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            })
            _atomic_json(self._path(run_id) / "receipt.json", receipt)
        return artifact_id

    def finish_run(
        self, run_id: str, status: str, *, summary: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if status not in _TERMINAL:
            raise ValueError("invalid terminal status")
        current = self._receipt(run_id)
        with _lock(self._group_lock(current["core_key"], current["branch"])):
            with _lock(self._run_lock(run_id)):
                receipt = self._receipt(run_id)
                if receipt["status"] != "running":
                    raise ValueError("run already completed")
                receipt["status"] = status
                receipt["summary"] = summary or {}
                receipt["finished_at_ns"] = time.time_ns()
                _atomic_json(self._path(run_id) / "receipt.json", receipt)
            self._prune_group(receipt["core_key"], receipt["branch"])
        return self._receipt(run_id)

    def _prune_group(self, core_key: str, branch: str) -> None:
        terminal = []
        for path in self.runs.glob("*/receipt.json"):
            try:
                receipt = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if (receipt.get("core_key"), receipt.get("branch")) != (core_key, branch):
                continue
            if receipt.get("status") not in _TERMINAL:
                continue
            terminal.append(receipt)
        terminal.sort(key=lambda r: (r["finished_at_ns"], r["run_id"]), reverse=True)
        newest: set[str] = set()
        for receipt in terminal:
            if len(newest) >= 3:
                break
            newest.add(receipt["source_sha"])
        for receipt in terminal:
            if receipt["source_sha"] in newest or (
                not receipt["raw_logs_available"]
                and not receipt.get("raw_artifacts_available", True)
            ):
                continue
            run_id = receipt["run_id"]
            with _lock(self._run_lock(run_id)):
                current = self._receipt(run_id)
                shutil.rmtree(self._path(run_id) / "logs", ignore_errors=True)
                shutil.rmtree(self._path(run_id) / "artifacts", ignore_errors=True)
                current["raw_logs_available"] = False
                current["raw_artifacts_available"] = False
                _atomic_json(self._path(run_id) / "receipt.json", current)

    def get_run(self, run_id: str) -> dict[str, Any]:
        return self._receipt(run_id)

    def compare_runs(self, old_id: str, new_id: str) -> dict[str, Any]:
        """Classify stage/case outcome drift only for equivalent pinned inputs."""
        old = self._receipt(old_id)
        new = self._receipt(new_id)
        if old["status"] not in _TERMINAL or new["status"] not in _TERMINAL:
            raise ValueError("both runs must be complete")
        reasons = []
        for field in ("core_key", "branch", "config_digest", "component_pins",
                      "target_digest", "package_digests"):
            if old.get(field) != new.get(field):
                reasons.append(f"{field}_mismatch")
        if old.get("config_digest") is None:
            reasons.append("config_digest_missing")
        if old.get("target_digest") is None:
            reasons.append("target_digest_missing")
        if (old.get("summary", {}).get("cases") or new.get("summary", {}).get("cases")) \
                and not old.get("package_digests"):
            reasons.append("package_digests_missing")
        result: dict[str, Any] = {
            "old_run_id": old_id,
            "new_run_id": new_id,
            "status": "non_equivalent" if reasons else "comparable",
            "reasons": reasons,
            "stages": [],
            "cases": [],
        }
        if reasons:
            return result

        def latest_attempts(receipt: dict[str, Any]) -> dict[str, dict[str, Any]]:
            selected = {}
            for attempt in receipt["attempts"]:
                selected[attempt["stage"]] = attempt
            return selected

        old_stages = latest_attempts(old)
        new_stages = latest_attempts(new)
        raw_available = old["raw_logs_available"] and new["raw_logs_available"]
        if not raw_available:
            result["status"] = "raw_comparison_unavailable"
            result["reasons"] = ["one_or_both_raw_log_sets_pruned"]
        for stage in sorted(old_stages.keys() | new_stages.keys()):
            old_attempt = old_stages.get(stage)
            new_attempt = new_stages.get(stage)
            stage_result: dict[str, Any] = {
                "stage": stage,
                "old_status": old_attempt["status"] if old_attempt else None,
                "new_status": new_attempt["status"] if new_attempt else None,
                "change": _outcome_change(
                    old_attempt["status"] if old_attempt else None,
                    new_attempt["status"] if new_attempt else None,
                ),
            }
            if raw_available:
                stage_result["logs"] = {
                    label: {
                        stream: f"runs/{run_id}/{attempt[stream]['path']}"
                        for stream in ("stdout", "stderr")
                    }
                    for label, run_id, attempt in (
                        ("old", old_id, old_attempt), ("new", new_id, new_attempt)
                    ) if attempt is not None
                }
            result["stages"].append(stage_result)

        old_cases = old.get("summary", {}).get("cases", {})
        new_cases = new.get("summary", {}).get("cases", {})
        if not isinstance(old_cases, dict) or not isinstance(new_cases, dict):
            raise ValueError("case summaries must be mappings")
        for name in sorted(old_cases.keys() | new_cases.keys()):
            old_status = _case_status(old_cases.get(name))
            new_status = _case_status(new_cases.get(name))
            result["cases"].append({
                "case": name,
                "old_status": old_status,
                "new_status": new_status,
                "change": _outcome_change(old_status, new_status),
            })
        return result
