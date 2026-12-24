"""Queued runs retain the admitted config and exact component snapshot."""

import hashlib
import json

from processorci.queued_workflow import run_queued_item
from processorci.reconcile import read_queue
from processorci.registry import CoreRegistry
from processorci.repository import RepositoryRevision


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
    result = run_queued_item(state, tmp_path, item_id,
                             checked_pins=pins, runner=run)
    assert result["status"] == "passed"
    assert calls[0][0] == revision.url
    assert calls[0][1]["source_sha"] == sha
    assert calls[0][1]["pins"] == pins
    assert read_queue(state)["items"][0]["attempts"][-1]["run_id"] == "c" * 32
    assert registry.get(revision.core_key)["config"] == {
        "digest": digest, "path": "configs/admitted.json"}
