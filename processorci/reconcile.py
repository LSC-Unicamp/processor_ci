"""Durably queue every newly reachable commit on a tracked core branch."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from typing import Iterator, Mapping
import uuid

from processorci.registry import CoreRegistry
from processorci.repository import (RepositoryError, RepositoryRevision,
                                     canonical_repository_url, fetch_repository)


_SHA = re.compile(r"[0-9a-f]{40}\Z")
_PIN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_KEY = re.compile(r"[a-z][a-z0-9_]*\Z")


@dataclass(frozen=True)
class ReconcileResult:
    core_key: str
    trigger: str
    status: str
    old_tip: str | None
    new_tip: str | None
    enqueued: tuple[str, ...]
    queue_path: str
    diagnostic: str | None = None

    def as_dict(self) -> dict:
        value = asdict(self)
        value["enqueued"] = list(self.enqueued)
        return value


@dataclass(frozen=True)
class QueueClaim:
    item: dict
    attempt_id: str

    def as_dict(self) -> dict:
        return {"item": copy.deepcopy(self.item), "attempt_id": self.attempt_id}


@contextmanager
def _lock(state: Path) -> Iterator[None]:
    state.mkdir(parents=True, exist_ok=True)
    path = state / ".reconcile.lock"
    if path.is_symlink():
        raise ValueError("reconciliation lock is a symlink")
    with path.open("a+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def lock_reconciliation(state_root: Path) -> Iterator[None]:
    """Serialize direct observation with branch scans and queue updates."""
    with _lock(Path(state_root).resolve()):
        yield


def read_queue(state_root: Path) -> dict:
    """Read a validated queue snapshot without exposing mutable state."""
    state = Path(state_root).resolve()
    with _lock(state):
        return copy.deepcopy(_queue(state / "reconcile-queue.json"))


def _queue(path: Path) -> dict:
    if not path.exists() and not path.is_symlink():
        return {"schema_version": 1, "items": [], "diagnostics": []}
    if path.is_symlink() or not path.is_file():
        raise ValueError("reconciliation queue is not a regular file")
    value = json.loads(path.read_bytes())
    if (not isinstance(value, dict) or set(value) != {"schema_version", "items", "diagnostics"}
            or value["schema_version"] != 1 or not isinstance(value["items"], list)
            or not isinstance(value["diagnostics"], list)):
        raise ValueError("reconciliation queue has unsupported schema")
    seen: set[tuple[str, str]] = set()
    for row in value["items"]:
        if (not isinstance(row, dict)
                or set(row) != {"item_id", "core_key", "sha", "url", "branch",
                                    "config_digest", "config_path", "component_pins",
                                    "status", "attempts"}
                or not isinstance(row["core_key"], str)
                or not isinstance(row["sha"], str) or not _SHA.fullmatch(row["sha"])
                or row["item_id"] != _item_id(row["core_key"], row["sha"])
                or not isinstance(row["url"], str) or not row["url"]
                or not isinstance(row["branch"], str) or not row["branch"]
                or not isinstance(row["config_digest"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", row["config_digest"])
                or not isinstance(row["config_path"], str) or not row["config_path"]
                or Path(row["config_path"]).is_absolute()
                or ".." in Path(row["config_path"]).parts
                or row["status"] not in {"queued", "running", "passed", "failed",
                                       "blocked", "unsupported", "crashed"}
                or not isinstance(row["component_pins"], dict)
                or not isinstance(row["attempts"], list)):
            raise ValueError("reconciliation queue has invalid item")
        _pin_snapshot(row["component_pins"])
        if any(not isinstance(attempt, dict) or set(attempt) != {
                "attempt_id", "status", "started_at_ns", "finished_at_ns", "run_id"}
               or not isinstance(attempt["attempt_id"], str)
               or not re.fullmatch(r"[0-9a-f]{32}", attempt["attempt_id"])
               or attempt["status"] not in {"running", "interrupted", "passed", "failed",
                                                 "blocked", "unsupported", "crashed"}
               or type(attempt["started_at_ns"]) is not int
               or not isinstance(attempt["finished_at_ns"], (int, type(None)))
               or (attempt["status"] == "running") != (attempt["finished_at_ns"] is None)
               or (attempt["run_id"] is not None
                   and (not isinstance(attempt["run_id"], str)
                        or not re.fullmatch(r"[0-9a-f]{32}", attempt["run_id"])))
               for attempt in row["attempts"]):
            raise ValueError("reconciliation queue has invalid attempt")
        if len({attempt["attempt_id"] for attempt in row["attempts"]}) != len(row["attempts"]):
            raise ValueError("reconciliation queue repeats an attempt")
        if row["status"] == "running" and (not row["attempts"]
                                             or row["attempts"][-1]["status"] != "running"):
            raise ValueError("reconciliation queue has unowned running item")
        if row["status"] != "running" and any(
                attempt["status"] == "running" for attempt in row["attempts"]):
            raise ValueError("reconciliation queue has unfinished attempt")
        if row["status"] in {"passed", "failed", "blocked", "unsupported", "crashed"} and (
                not row["attempts"] or row["attempts"][-1]["status"] != row["status"]):
            raise ValueError("reconciliation queue has mismatched terminal item")
        key = row["core_key"], row["sha"]
        if key in seen:
            raise ValueError("reconciliation queue repeats a core revision")
        seen.add(key)
    if any(not isinstance(row, dict) or not isinstance(row.get("id"), str)
           for row in value["diagnostics"]):
        raise ValueError("reconciliation queue has invalid diagnostic")
    return value


def _save(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    fd, temporary = tempfile.mkstemp(prefix=".reconcile-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _item_id(core_key: str, sha: str) -> str:
    return hashlib.sha256(f"{core_key}\0{sha}".encode()).hexdigest()


def _pin_snapshot(component_pins: Mapping[str, str]) -> dict[str, str]:
    if (not isinstance(component_pins, Mapping) or not component_pins
            or any(not isinstance(name, str) or not _KEY.fullmatch(name)
                   or not isinstance(value, str) or not _PIN.fullmatch(value)
                   for name, value in component_pins.items())):
        raise ValueError("component pin snapshot is invalid")
    return dict(sorted(component_pins.items()))


def _git(cache: Path, *args: str) -> tuple[int, str]:
    try:
        run = subprocess.run(["git", "-C", str(cache), *args], capture_output=True,
                             text=True, check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RepositoryError("history_probe_failed", "tracked history probe failed") from exc
    return run.returncode, run.stdout.strip()


def _history(cache: Path, old: str | None, new: str) -> tuple[str, tuple[str, ...]]:
    if old is None:
        return "new", (new,)
    if old == new:
        return "unchanged", ()
    if not _SHA.fullmatch(old):
        return "missing_history", ()
    code, _ = _git(cache, "cat-file", "-e", f"{old}^{{commit}}")
    if code:
        return "missing_history", ()
    code, _ = _git(cache, "merge-base", "--is-ancestor", old, new)
    if code == 1:
        return "force_push", ()
    if code:
        raise RepositoryError("history_probe_failed", "tracked ancestry probe failed")
    code, listing = _git(cache, "rev-list", "--reverse", "--topo-order", f"{old}..{new}")
    revisions = tuple(listing.splitlines()) if listing else ()
    if code or not revisions or revisions[-1] != new or any(not _SHA.fullmatch(x) for x in revisions):
        raise RepositoryError("history_probe_failed", "tracked revision list is invalid")
    return "advanced", revisions


def _diagnose(queue: dict, *, core_key: str, trigger: str, code: str,
              old: str | None, new: str | None) -> None:
    identity = {"core_key": core_key, "code": code, "old_tip": old, "new_tip": new}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    if not any(row["id"] == digest for row in queue["diagnostics"]):
        queue["diagnostics"].append({"id": digest, "trigger": trigger, **identity})


def reconcile_tracked_core(
    state_root: Path, core_key: str, *, component_pins: Mapping[str, str],
    trigger: str = "scheduled", allow_local: bool = False,
) -> ReconcileResult:
    """Inspect the tracked remote and enqueue exact new SHAs before advancing it.

    A push notification and a periodic scan call this same operation. On a
    history conflict, neither the admitted config nor observed tip changes.
    Repeating after a crash is safe because queue keys are core plus SHA.
    """
    if trigger not in {"scheduled", "push"}:
        raise ValueError("reconciliation trigger is invalid")
    pins = _pin_snapshot(component_pins)
    state = Path(state_root).resolve()
    queue_path = state / "reconcile-queue.json"
    registry = CoreRegistry(state / "registry.json")
    with _lock(state):
        entry = registry.get(core_key)
        if entry is None:
            raise ValueError("core is not tracked")
        canonical, selected_key = canonical_repository_url(entry.get("url"),
                                                            allow_local=allow_local)
        if selected_key != core_key or canonical != entry["url"] or not entry.get("branch"):
            raise ValueError("tracked core identity is invalid")
        old = entry.get("observed_commit")
        config = entry.get("config")
        queue = _queue(queue_path)
        if (not isinstance(config, dict) or not isinstance(config.get("digest"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", config["digest"])
                or not isinstance(config.get("path"), str) or not config["path"]
                or Path(config["path"]).is_absolute()
                or ".." in Path(config["path"]).parts):
            _diagnose(queue, core_key=core_key, trigger=trigger,
                      code="config_unavailable", old=old, new=None)
            _save(queue_path, queue)
            return ReconcileResult(core_key, trigger, "blocked", old, None, (),
                                   str(queue_path), "config_unavailable")
        try:
            revision = fetch_repository(canonical, state / "repositories",
                                        branch=entry["branch"], allow_local=allow_local)
            cache = (state / "repositories" / "cache" /
                     f"{hashlib.sha256(canonical.encode()).hexdigest()}.git")
            status, new_shas = _history(cache, old, revision.sha)
        except RepositoryError as exc:
            _diagnose(queue, core_key=core_key, trigger=trigger,
                      code=exc.code, old=old, new=None)
            _save(queue_path, queue)
            return ReconcileResult(core_key, trigger, "blocked", old, None, (),
                                   str(queue_path), exc.code)
        if status in {"force_push", "missing_history"}:
            _diagnose(queue, core_key=core_key, trigger=trigger,
                      code=status, old=old, new=revision.sha)
            _save(queue_path, queue)
            return ReconcileResult(core_key, trigger, "blocked", old, revision.sha, (),
                                   str(queue_path), status)
        if (registry.get(core_key).get("observed_commit") != old
                or registry.get(core_key).get("config") != config):
            _diagnose(queue, core_key=core_key, trigger=trigger,
                      code="registry_changed", old=old, new=revision.sha)
            _save(queue_path, queue)
            return ReconcileResult(core_key, trigger, "blocked", old, revision.sha, (),
                                   str(queue_path), "registry_changed")
        existing = {(row["core_key"], row["sha"]) for row in queue["items"]}
        enqueued = []
        for sha in new_shas:
            key = core_key, sha
            if key in existing:
                continue
            queue["items"].append({
                "item_id": _item_id(core_key, sha), "core_key": core_key,
                "sha": sha, "url": canonical, "branch": revision.branch,
                "config_digest": config["digest"], "config_path": config["path"],
                "component_pins": pins, "status": "queued", "attempts": [],
            })
            existing.add(key)
            enqueued.append(sha)
        if enqueued or not queue_path.exists():
            _save(queue_path, queue)
        for sha in new_shas:
            registry.upsert_observed(RepositoryRevision(
                core_key, canonical, revision.branch, sha,
                state / "repositories" / "sources" / cache.name[:-4] / sha,
            ))
        return ReconcileResult(core_key, trigger, status, old, revision.sha,
                               tuple(enqueued), str(queue_path))


def reconcile_all_tracked(
    state_root: Path, *, component_pins: Mapping[str, str], allow_local: bool = False,
) -> tuple[ReconcileResult, ...]:
    """Scheduled fallback: reconcile every registered core in stable order."""
    registry = CoreRegistry(Path(state_root) / "registry.json")
    return tuple(reconcile_tracked_core(
        state_root, key, component_pins=component_pins,
        trigger="scheduled", allow_local=allow_local,
    ) for key in sorted(registry._read()["cores"]))


def _item(queue: dict, item_id: str) -> dict:
    matches = [row for row in queue["items"] if row["item_id"] == item_id]
    if len(matches) != 1:
        raise ValueError("reconciliation item is unavailable")
    return matches[0]


def claim_queued_item(state_root: Path, item_id: str | None = None) -> QueueClaim | None:
    """Claim one queued revision atomically; return its immutable job snapshot."""
    state = Path(state_root).resolve()
    path = state / "reconcile-queue.json"
    with _lock(state):
        queue = _queue(path)
        row = (_item(queue, item_id) if item_id is not None else
               next((item for item in queue["items"] if item["status"] == "queued"), None))
        if row is None or row["status"] != "queued":
            return None
        attempt_id = uuid.uuid4().hex
        row["attempts"].append({"attempt_id": attempt_id, "status": "running",
                                "started_at_ns": time.time_ns(),
                                "finished_at_ns": None, "run_id": None})
        row["status"] = "running"
        snapshot = {key: copy.deepcopy(value) for key, value in row.items()
                    if key not in {"status", "attempts"}}
        _save(path, queue)
        return QueueClaim(snapshot, attempt_id)


def finish_queued_item(
    state_root: Path, item_id: str, attempt_id: str, *,
    status: str, run_id: str | None,
) -> dict:
    """Seal the exact running attempt without replacing earlier attempt logs."""
    if status not in {"passed", "failed", "blocked", "unsupported", "crashed"}:
        raise ValueError("reconciliation attempt has invalid terminal status")
    if run_id is not None and not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("reconciliation attempt has invalid run ID")
    state = Path(state_root).resolve()
    path = state / "reconcile-queue.json"
    with _lock(state):
        queue = _queue(path)
        row = _item(queue, item_id)
        if (row["status"] != "running" or not row["attempts"]
                or row["attempts"][-1]["attempt_id"] != attempt_id
                or row["attempts"][-1]["status"] != "running"):
            raise ValueError("reconciliation attempt is not the active claim")
        attempt = row["attempts"][-1]
        attempt.update({"status": status, "finished_at_ns": time.time_ns(),
                        "run_id": run_id})
        row["status"] = status
        _save(path, queue)
        return copy.deepcopy(row)


def interrupt_queued_item(
    state_root: Path, item_id: str, attempt_id: str,
    *, run_id: str | None = None,
) -> dict:
    """Record a missing/crashed worker and make the revision retryable."""
    if run_id is not None and not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("reconciliation attempt has invalid run ID")
    state = Path(state_root).resolve()
    path = state / "reconcile-queue.json"
    with _lock(state):
        queue = _queue(path)
        row = _item(queue, item_id)
        if (row["status"] != "running" or not row["attempts"]
                or row["attempts"][-1]["attempt_id"] != attempt_id
                or row["attempts"][-1]["status"] != "running"):
            raise ValueError("reconciliation attempt is not the active claim")
        row["attempts"][-1].update({"status": "interrupted",
                                    "finished_at_ns": time.time_ns(), "run_id": run_id})
        row["status"] = "queued"
        _save(path, queue)
        return copy.deepcopy(row)


def retry_queued_item(state_root: Path, item_id: str) -> dict:
    """Requeue a terminal result while retaining every prior attempt record."""
    state = Path(state_root).resolve()
    path = state / "reconcile-queue.json"
    with _lock(state):
        queue = _queue(path)
        row = _item(queue, item_id)
        if row["status"] not in {"failed", "blocked", "unsupported", "crashed"}:
            raise ValueError("only a terminal nonpass can be retried")
        row["status"] = "queued"
        _save(path, queue)
        return copy.deepcopy(row)
