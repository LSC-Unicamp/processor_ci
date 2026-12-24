"""Bind durable moving-core selections to an immutable local execution plan."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Mapping

from processorci.reconcile import read_queue
from processorci.scheduler import JobSpec, Plan, ResourceNeed, build_plan


_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_GIB = 1024 ** 3


def _selection_digest(item: Mapping[str, object]) -> str:
    """Include URL and branch as well as the source, config and tool pins."""
    fields = ("item_id", "core_key", "sha", "url", "branch",
              "config_digest", "config_path", "component_pins")
    selected = {field: item[field] for field in fields}
    return hashlib.sha256(json.dumps(selected, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def build_queued_plan(
    state_root: Path, *, processorci_revision: str,
    run_resources: ResourceNeed | None = None,
    verify_resources: ResourceNeed | None = None,
) -> Plan:
    """Plan each queued revision and its dependent retained-receipt check.

    The caller supplies the committed orchestrator revision. Queue attempts,
    wall time and execution mode are excluded from job identity. A later
    reconcile or retry produces a new plan only if its selected inputs differ.
    """
    if not isinstance(processorci_revision, str) or not _SHA40.fullmatch(
            processorci_revision):
        raise ValueError("ProcessorCI revision must be a full Git SHA")
    state = Path(state_root).resolve()
    # The default URL job includes a Perf ASIC container capped at 20 GiB;
    # reserve headroom for its host-side orchestrator and temporary files.
    run_need = run_resources or ResourceNeed(4, 24 * _GIB, 12 * _GIB, 7200)
    verify_need = verify_resources or ResourceNeed(1, 256 * 1024 ** 2,
                                                  64 * 1024 ** 2, 60)
    jobs: list[JobSpec] = []
    for item in sorted(read_queue(state)["items"], key=lambda row: row["item_id"]):
        if item["status"] != "queued":
            continue
        identity = item["item_id"]
        snapshot = _selection_digest(item)
        pins = dict(item["component_pins"])
        pins["processorci"] = processorci_revision
        common = dict(core_key=item["core_key"], source_sha=item["sha"],
                      config_digest=item["config_digest"], component_pins=pins,
                      selection_digest=snapshot,
                      environment={"PROCESSORCI_PLAN_REVISION": processorci_revision})
        prefix = ("python3", "-m", "processorci", "--state-root", str(state))
        run_name = f"run/{identity}"
        jobs.append(JobSpec.create(
            name=run_name, stage="url_workflow", target_id="host_inventory",
            argv=(*prefix, "execute-queued", identity), resources=run_need, **common))
        jobs.append(JobSpec.create(
            name=f"verify/{identity}", stage="retained_receipt",
            target_id="host_inventory", dependencies=(run_name,),
            argv=(*prefix, "verify-queued", identity), resources=verify_need,
            **common))
    if not jobs:
        raise ValueError("no queued core revisions are ready to plan")
    return build_plan(jobs)
