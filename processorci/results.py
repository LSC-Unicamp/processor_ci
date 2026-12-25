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
    failures = {"failed", "crashed"}
    not_executed = {"blocked", "unsupported", "deferred", "skipped"}
    if new is None:
        return "not_run"
    if new in not_executed:
        return f"unchanged_{new}" if old == new else f"new_{new}"
    if new in passes:
        if old in failures:
            return "fixed_failure"
        return "unchanged_pass" if old in passes else "new_pass"
    if new in failures:
        if old in failures:
            return "unchanged_failure" if old == new else "changed_failure"
        return "new_failure"
    return "unchanged_status" if old == new else "changed_status"


def _case_status(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("status"), str):
        return value["status"]
    return None


def _attempt_target(attempt: dict[str, Any]) -> str | None:
    """Keep separate Perf targets even when their stage names are identical."""
    if not attempt.get("stage", "").startswith("perf_"):
        return None
    details = attempt.get("details")
    target = details.get("target_id") if isinstance(details, dict) else None
    return target if isinstance(target, str) and target else None


def _compact_attempt(attempt: dict[str, Any]) -> dict[str, Any]:
    details = attempt.get("details")
    keep = {key: details[key] for key in ("target_id", "case_id", "reason",
                                          "first_diagnostic")
            if isinstance(details, dict) and key in details}
    return {
        "attempt_id": attempt["attempt_id"], "stage": attempt["stage"],
        "status": attempt["status"], "finished_at_ns": attempt["finished_at_ns"],
        "details": keep,
        "stdout": {key: attempt["stdout"][key] for key in ("sha256", "bytes")},
        "stderr": {key: attempt["stderr"][key] for key in ("sha256", "bytes")},
    }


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
        profile_id: str | None = None,
        target_digest: str | None = None,
        package_digests: dict[str, str] | None = None,
    ) -> str:
        if not core_key or not branch or "\x00" in core_key + branch:
            raise ValueError("core key and branch must be nonempty")
        if not _SHA.fullmatch(source_sha):
            raise ValueError("source SHA must be a full Git SHA")
        if config_digest is not None and not _SHA.fullmatch(config_digest):
            raise ValueError("invalid config digest")
        if profile_id is not None and not _SHA.fullmatch(profile_id):
            raise ValueError("invalid profile ID")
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
            "profile_id": profile_id,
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
        registry_path = self.root / "registry.json"
        if registry_path.exists():
            try:
                registry = json.loads(registry_path.read_text())
                tracked = registry["cores"][core_key]
                history = tracked["observed_history"]
                if (tracked["branch"] != branch or not isinstance(history, list)
                        or len(history) != len(set(history))
                        or any(not isinstance(sha, str) or not _SHA.fullmatch(sha)
                               for sha in history)
                        or any(row["source_sha"] not in history for row in terminal)):
                    return  # Unknown ordering must never delete raw evidence.
            except (OSError, ValueError, KeyError, TypeError):
                return
            rank = {sha: index for index, sha in enumerate(history)}
            terminal.sort(key=lambda row: (rank[row["source_sha"]],
                                           row["finished_at_ns"], row["run_id"]), reverse=True)
        else:
            terminal.sort(key=lambda row: (row["finished_at_ns"], row["run_id"]), reverse=True)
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
                current["attempts"] = [_compact_attempt(item) for item in current["attempts"]]
                current["artifacts"] = [
                    {key: item[key] for key in ("artifact_id", "stage", "name", "sha256", "bytes")}
                    for item in current["artifacts"]
                ]
                current["raw_logs_available"] = False
                current["raw_artifacts_available"] = False
                _atomic_json(self._path(run_id) / "receipt.json", current)

    def get_run(self, run_id: str) -> dict[str, Any]:
        return self._receipt(run_id)

    def _log_links(self, run_id: str, attempt: dict[str, Any]) -> dict[str, str] | None:
        links: dict[str, str] = {}
        for stream in ("stdout", "stderr"):
            item = attempt.get(stream)
            relative = Path(item.get("path", "")) if isinstance(item, dict) else Path()
            if (relative.is_absolute() or len(relative.parts) != 3
                    or relative.parts[0] != "logs" or relative.parts[1] != attempt["attempt_id"]
                    or relative.parts[2] != f"{stream}.log"):
                return None
            path = self._path(run_id) / relative
            if (not path.is_file() or path.is_symlink()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != item.get("sha256")):
                return None
            links[stream] = f"runs/{run_id}/{relative.as_posix()}"
        return links

    def compare_runs(self, old_id: str, new_id: str) -> dict[str, Any]:
        """Classify stage/case outcome drift only for equivalent pinned inputs."""
        old = self._receipt(old_id)
        new = self._receipt(new_id)
        if old["status"] not in _TERMINAL or new["status"] not in _TERMINAL:
            raise ValueError("both runs must be complete")
        reasons = []
        for field in ("core_key", "branch", "config_digest", "profile_id", "component_pins",
                      "target_digest", "package_digests"):
            if old.get(field) != new.get(field):
                reasons.append(f"{field}_mismatch")
        if old.get("config_digest") is None:
            reasons.append("config_digest_missing")
        if old.get("target_digest") is None:
            reasons.append("target_digest_missing")
        def case_summaries(receipt: dict[str, Any]) -> dict[str, Any]:
            cases = receipt.get("summary", {}).get("cases", {})
            if not isinstance(cases, dict):
                raise ValueError("case summaries must be mappings")
            if cases:
                return cases
            for attempt in reversed(receipt["attempts"]):
                if attempt["stage"] != "tests":
                    continue
                rows = attempt.get("details", {}).get("case_outcomes")
                if isinstance(rows, list):
                    return {row["case_id"]: row for row in rows
                            if isinstance(row, dict) and isinstance(row.get("case_id"), str)}
            return {}

        old_cases = case_summaries(old)
        new_cases = case_summaries(new)
        if ((set(old_cases) - set(old.get("package_digests", {})))
                or (set(new_cases) - set(new.get("package_digests", {})))):
            reasons.append("package_digests_missing")
        result: dict[str, Any] = {
            "old_run_id": old_id,
            "new_run_id": new_id,
            "old_source_sha": old["source_sha"],
            "new_source_sha": new["source_sha"],
            "status": "non_equivalent" if reasons else "comparable",
            "reasons": reasons,
            "stages": [],
            "cases": [],
        }

        def attempt_key(attempt: dict[str, Any]) -> tuple[str, str | None, str | None]:
            details = attempt.get("details")
            case_id = details.get("case_id") if (attempt["stage"] == "tests_case"
                                                   and isinstance(details, dict)) else None
            return (attempt["stage"], _attempt_target(attempt),
                    case_id if isinstance(case_id, str) and case_id else None)

        def latest_attempts(receipt: dict[str, Any]) -> dict[tuple[str, str | None,
                                                                   str | None], dict[str, Any]]:
            selected: dict[tuple[str, str | None, str | None], dict[str, Any]] = {}
            for attempt in receipt["attempts"]:
                selected[attempt_key(attempt)] = attempt
            return selected

        old_stages = latest_attempts(old)
        new_stages = latest_attempts(new)
        raw_available = (old["raw_logs_available"] and new["raw_logs_available"]
                         and all(self._log_links(run_id, attempt) is not None
                                 for run_id, selected in ((old_id, old_stages),
                                                          (new_id, new_stages))
                                 for attempt in selected.values()))
        result["raw_logs_available"] = bool(raw_available)
        if reasons:
            if raw_available:
                for label, run_id, receipt in (("old", old_id, old), ("new", new_id, new)):
                    preferred = next((item for item in reversed(receipt["attempts"])
                                      if item["stage"] == "tests_case"), None)
                    if preferred is None and receipt["attempts"]:
                        preferred = receipt["attempts"][-1]
                    if preferred is not None:
                        result.setdefault("raw_log_examples", {})[label] = self._log_links(
                            run_id, preferred)
            return result
        if not raw_available:
            result["status"] = "raw_comparison_unavailable"
            result["reasons"] = ["one_or_both_raw_log_sets_pruned"]
        for key in sorted(old_stages.keys() | new_stages.keys(),
                          key=lambda item: tuple(part or "" for part in item)):
            stage, target_id, case_id = key
            old_attempt = old_stages.get(key)
            new_attempt = new_stages.get(key)
            stage_result: dict[str, Any] = {
                "stage": stage,
                "target_id": target_id,
                "case_id": case_id,
                "old_status": old_attempt["status"] if old_attempt else None,
                "new_status": new_attempt["status"] if new_attempt else None,
                "change": _outcome_change(
                    old_attempt["status"] if old_attempt else None,
                    new_attempt["status"] if new_attempt else None,
                ),
            }
            stage_result["isa_regression"] = False
            if raw_available:
                stage_result["logs"] = {
                    label: self._log_links(run_id, attempt)
                    for label, run_id, attempt in (
                        ("old", old_id, old_attempt), ("new", new_id, new_attempt)
                    ) if attempt is not None
                }
            result["stages"].append(stage_result)

        for name in sorted(old_cases.keys() | new_cases.keys()):
            old_status = _case_status(old_cases.get(name))
            new_status = _case_status(new_cases.get(name))
            case_result = {
                "case": name,
                "old_status": old_status,
                "new_status": new_status,
                "change": _outcome_change(old_status, new_status),
                "isa_regression": False,
                "receipts": {"old": f"runs/{old_id}/receipt.json",
                             "new": f"runs/{new_id}/receipt.json"},
            }
            for label, value in (("old", old_cases.get(name)), ("new", new_cases.get(name))):
                if isinstance(value, dict) and isinstance(value.get("first_diagnostic"), str):
                    case_result[f"{label}_first_diagnostic"] = value["first_diagnostic"]
            if raw_available:
                case_result["logs"] = {}
                for label, run_id, selected in (("old", old_id, old_stages),
                                                ("new", new_id, new_stages)):
                    attempt = selected.get(("tests_case", None, name))
                    if attempt is None:
                        attempt = selected.get(("tests", None, None))
                    if attempt is not None:
                        case_result["logs"][label] = self._log_links(run_id, attempt)
            result["cases"].append(case_result)
        return result
