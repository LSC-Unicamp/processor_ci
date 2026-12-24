"""Execute one reconciled core revision with its original config and tool pins."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable, Mapping

from processorci.reconcile import (claim_queued_item, finish_queued_item,
                                   interrupt_queued_item, read_queue)
from processorci.registry import CoreRegistry
from processorci.results import RunStore
from processorci.scheduler.storage import file_lock
from processorci.workflow import component_pins, onboard


def run_queued_item(
    state_root: Path, repository_root: Path, item_id: str, *,
    allow_local: bool = False,
    checked_pins: Mapping[str, str] | None = None,
    runner: Callable[..., dict] = onboard,
) -> dict:
    """Claim and execute an exact queued SHA; keep every prior attempt intact."""
    state = Path(state_root).resolve()
    claim = claim_queued_item(state, item_id)
    if claim is None:
        raise ValueError("queued item is unavailable or already claimed")
    item = claim.item
    try:
        entry = CoreRegistry(state / "registry.json").get(item["core_key"])
        if (entry is None or entry.get("url") != item["url"]
                or entry.get("branch") != item["branch"]
                or item["sha"] not in entry.get("observed_history", [])
                or entry.get("config") != {"digest": item["config_digest"],
                                           "path": item["config_path"]}):
            raise ValueError("queued core, branch, revision or config changed")
        config = state / item["config_path"]
        if (config.is_symlink() or not config.is_file()
                or not config.resolve(strict=True).is_relative_to(state)
                or hashlib.sha256(config.read_bytes()).hexdigest() != item["config_digest"]):
            raise ValueError("queued admitted config bytes changed")
        live_pins = (dict(checked_pins) if checked_pins is not None
                     else component_pins(repository_root))
        if live_pins != item["component_pins"]:
            raise ValueError("queued component pins are not materialized")
    except (OSError, ValueError) as exc:
        finish_queued_item(state, item_id, claim.attempt_id,
                           status="blocked", run_id=None)
        return {"status": "blocked", "reason": str(exc), "item_id": item_id,
                "attempt_id": claim.attempt_id}
    except Exception:
        interrupt_queued_item(state, item_id, claim.attempt_id)
        raise
    try:
        receipt = runner(item["url"], state_root=state,
                         repository_root=Path(repository_root),
                         branch=item["branch"], source_sha=item["sha"],
                         pins=item["component_pins"], allow_local=allow_local)
        status = receipt["status"]
        if status not in {"passed", "failed", "blocked", "unsupported", "crashed"}:
            raise ValueError("queued run returned an invalid terminal status")
        run_id = receipt["run_id"]
        finish_queued_item(state, item_id, claim.attempt_id,
                           status=status, run_id=run_id)
        return {"status": status, "item_id": item_id,
                "attempt_id": claim.attempt_id, "run": receipt}
    except Exception:
        interrupt_queued_item(state, item_id, claim.attempt_id)
        raise


def verify_queued_item(state_root: Path, item_id: str) -> dict:
    """Verify a terminal queue attempt against its exact retained run receipt."""
    state = Path(state_root).resolve()
    rows = [row for row in read_queue(state)["items"] if row["item_id"] == item_id]
    if len(rows) != 1 or rows[0]["status"] not in {
            "passed", "failed", "blocked", "unsupported", "crashed"}:
        raise ValueError("queued item has no terminal run")
    item = rows[0]
    run_id = item["attempts"][-1]["run_id"]
    if not run_id:
        raise ValueError("queued item has no retained run ID")
    receipt = RunStore(state).get_run(run_id)
    if (receipt["status"] != item["status"] or receipt["core_key"] != item["core_key"]
            or receipt["branch"] != item["branch"]
            or receipt["source_sha"] != item["sha"]
            or receipt["config_digest"] != item["config_digest"]
            or receipt["component_pins"] != item["component_pins"]):
        raise ValueError("queued run receipt differs from its immutable selection")
    return {"status": "verified", "run_status": item["status"],
            "item_id": item_id, "run_id": run_id}


def recover_interrupted_queue(state_root: Path) -> dict:
    """Requeue orphan claims only after every local scheduler worker has stopped."""
    state = Path(state_root).resolve()
    recovered = []
    with file_lock(state / ".scheduler.lock"):
        for item in read_queue(state)["items"]:
            if item["status"] == "running":
                interrupt_queued_item(state, item["item_id"],
                                      item["attempts"][-1]["attempt_id"])
                recovered.append(item["item_id"])
    return {"status": "recovered", "items": recovered}
