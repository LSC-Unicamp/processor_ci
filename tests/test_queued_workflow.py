"""Queued runs retain the admitted config and exact component snapshot."""

import hashlib
import json

from processorci.queued_workflow import (recover_interrupted_queue,
                                         run_queued_item, verify_queued_item)
from processorci.reconcile import claim_queued_item, read_queue
from processorci.registry import CoreRegistry
from processorci.repository import RepositoryRevision
from processorci.results import RunStore


def test_queued_run_uses_exact_snapshot_and_blocks_changed_tool_pin(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    config = state / "configs" / "admitted.json"
    config.parent.mkdir()
    config.write_text('{"top":"core"}\n')
    digest = hashlib.sha256(config.read_bytes()).hexdigest()
    sha = "a" * 40
    revision = RepositoryRevision("example/core", "https://github.com/example/core.git",
                                  "main", sha, tmp_path)
    registry = CoreRegistry(state / "registry.json")
    registry.upsert_observed(revision)
    registry.attach_config(revision.core_key, digest=digest, path="configs/admitted.json")
    pins = {"wrapper": "b" * 40}
    item_id = hashlib.sha256(f"{revision.core_key}\0{sha}".encode()).hexdigest()
    item = {"item_id": item_id, "core_key": revision.core_key, "sha": sha,
            "url": revision.url, "branch": revision.branch, "config_digest": digest,
            "config_path": "configs/admitted.json", "component_pins": pins,
            "status": "queued", "attempts": []}
    (state / "reconcile-queue.json").write_text(json.dumps({
        "schema_version": 1, "items": [item], "diagnostics": [],
    }))
    calls = []

    def run(url, **kwargs):
        calls.append((url, kwargs))
        return {"status": "passed", "run_id": "c" * 32}

    result = run_queued_item(state, tmp_path, item_id,
                             checked_pins={"wrapper": "d" * 40}, runner=run)
    assert result["status"] == "blocked" and not calls
    assert read_queue(state)["items"][0]["attempts"][0]["status"] == "blocked"
    from processorci.reconcile import retry_queued_item
    retry_queued_item(state, item_id)
    claim = claim_queued_item(state, item_id)
    assert claim is not None
    assert recover_interrupted_queue(state)["items"] == [item_id]
    assert read_queue(state)["items"][0]["attempts"][-1]["status"] == "interrupted"
    result = run_queued_item(state, tmp_path, item_id,
                             checked_pins=pins, runner=run)
    assert result["status"] == "passed"
    assert calls[0][0] == revision.url
    assert calls[0][1]["source_sha"] == sha
    assert calls[0][1]["pins"] == pins
    assert read_queue(state)["items"][0]["attempts"][-1]["run_id"] == "c" * 32
    assert registry.get(revision.core_key)["config"] == {
        "digest": digest, "path": "configs/admitted.json"}


def test_terminal_failed_core_run_still_has_verified_queue_receipt(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    digest = "d" * 64
    sha = "a" * 40
    pins = {"wrapper": "b" * 40}
    store = RunStore(state)
    run_id = store.start_run("example/core", "main", sha, digest, pins)
    store.finish_run(run_id, "failed")
    item_id = hashlib.sha256(f"example/core\0{sha}".encode()).hexdigest()
    (state / "reconcile-queue.json").write_text(json.dumps({
        "schema_version": 1,
        "items": [{"item_id": item_id, "core_key": "example/core", "sha": sha,
                   "url": "https://github.com/example/core.git", "branch": "main",
                   "config_digest": digest, "config_path": "configs/a.json",
                   "component_pins": pins, "status": "failed",
                   "attempts": [{"attempt_id": "c" * 32, "status": "failed",
                                 "started_at_ns": 1, "finished_at_ns": 2,
                                 "run_id": run_id}]}], "diagnostics": [],
    }))
    assert verify_queued_item(state, item_id) == {
        "status": "verified", "run_status": "failed",
        "item_id": item_id, "run_id": run_id}
