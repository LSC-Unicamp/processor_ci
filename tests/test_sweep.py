"""The queued core snapshot determines the same plan in both execution modes."""

import hashlib
import json

import pytest

from processorci.scheduler import Plan, ResourceNeed
from processorci.sweep import build_queued_plan


def _queued(core: str, sha: str) -> dict:
    item_id = hashlib.sha256(f"{core}\0{sha}".encode()).hexdigest()
    return {"item_id": item_id, "core_key": core, "sha": sha,
            "url": f"https://github.com/{core}.git", "branch": "main",
            "config_digest": "b" * 64, "config_path": f"configs/{core.split('/')[-1]}.json",
            "component_pins": {"wrapper": "c" * 40}, "status": "queued",
            "attempts": []}


def test_queued_plan_freezes_two_independent_runs_and_dependent_receipts(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    first = _queued("example/alpha", "a" * 40)
    second = _queued("example/beta", "d" * 40)
    path = state / "reconcile-queue.json"
    path.write_text(json.dumps({"schema_version": 1,
                                "items": [second, first], "diagnostics": []}))
    need = ResourceNeed(1, 512 * 1024 ** 2, 1024 ** 2, 30)
    plan = build_queued_plan(state, processorci_revision="e" * 40,
                             run_resources=need)
    assert Plan.from_dict(plan.as_dict()).plan_id == plan.plan_id
    assert len(plan.jobs) == 4
    assert {job.stage for job in plan.jobs} == {"url_workflow", "retained_receipt"}
    for item in (first, second):
        run = next(job for job in plan.jobs if job.name == f"run/{item['item_id']}")
        verify = next(job for job in plan.jobs if job.name == f"verify/{item['item_id']}")
        assert run.source_sha == verify.source_sha == item["sha"]
        assert run.config_digest == verify.config_digest == item["config_digest"]
        assert dict(run.component_pins) == {**item["component_pins"],
                                             "processorci": "e" * 40}
        assert verify.dependencies == (run.name,)
        assert run.dependencies == ()
        assert run.argv[-2:] == ("execute-queued", item["item_id"])
        assert verify.argv[-2:] == ("verify-queued", item["item_id"])
        assert run.resources == need
    path.write_text(json.dumps({"schema_version": 1,
                                "items": [first, second], "diagnostics": []}))
    assert build_queued_plan(state, processorci_revision="e" * 40,
                             run_resources=need).plan_id == plan.plan_id
    assert build_queued_plan(state, processorci_revision="f" * 40,
                             run_resources=need).plan_id != plan.plan_id
    second["status"] = "passed"
    second["attempts"] = [{"attempt_id": "1" * 32, "status": "passed",
                           "started_at_ns": 1, "finished_at_ns": 2,
                           "run_id": "2" * 32}]
    path.write_text(json.dumps({"schema_version": 1,
                                "items": [first, second], "diagnostics": []}))
    remaining = build_queued_plan(state, processorci_revision="e" * 40).jobs
    assert len(remaining) == 2
    run = next(job for job in remaining if job.stage == "url_workflow")
    assert (run.resources.cpu, run.resources.memory_bytes,
            run.resources.scratch_bytes) == (4, 24 * 1024 ** 3,
                                            12 * 1024 ** 3)


def test_queued_plan_rejects_missing_work_and_unpinned_revision(tmp_path):
    with pytest.raises(ValueError, match="full Git SHA"):
        build_queued_plan(tmp_path, processorci_revision="short")
    with pytest.raises(ValueError, match="no queued"):
        build_queued_plan(tmp_path, processorci_revision="e" * 40)
