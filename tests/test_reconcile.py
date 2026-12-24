"""Moving-core reconciliation keeps every exact source revision and attempt."""

import json
from pathlib import Path
import subprocess

from processorci.reconcile import (claim_queued_item, finish_queued_item,
                                   interrupt_queued_item, reconcile_all_tracked,
                                   reconcile_tracked_core, retry_queued_item)
from processorci.registry import CoreRegistry
from processorci.repository import RepositoryRevision, fetch_repository


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, text=True,
                          capture_output=True, check=True).stdout.strip()


def _commit(source: Path, value: str) -> str:
    (source / "core.sv").write_text(f"module core; // {value}\nendmodule\n")
    _git(source, "add", "core.sv")
    _git(source, "commit", "-m", value)
    return _git(source, "rev-parse", "HEAD")


def _tracked(tmp_path: Path) -> tuple[Path, Path, Path, str, str]:
    source = tmp_path / "source"
    source.mkdir()
    _git(source, "init", "-b", "main")
    _git(source, "config", "user.name", "Test")
    _git(source, "config", "user.email", "test@example.invalid")
    first = _commit(source, "first")
    remote = tmp_path / "remote.git"
    _git(tmp_path, "clone", "--bare", str(source), str(remote))
    _git(source, "remote", "add", "origin", str(remote))
    state = tmp_path / "state"
    revision = fetch_repository(remote.as_uri(), state / "repositories", allow_local=True)
    registry = CoreRegistry(state / "registry.json")
    registry.upsert_observed(revision)
    registry.attach_config(revision.core_key, digest="a" * 64, path="configs/admitted.json")
    return source, remote, state, revision.core_key, first


def test_two_rapid_pushes_are_enqueued_once_and_attempts_are_immutable(tmp_path):
    source, _remote, state, key, first = _tracked(tmp_path)
    second = _commit(source, "second")
    third = _commit(source, "third")
    _git(source, "push", "origin", "main")
    pins = {"tests": "1" * 40, "perf": "2" * 40}
    result = reconcile_tracked_core(state, key, component_pins=pins,
                                    trigger="push", allow_local=True)
    assert result.status == "advanced"
    assert result.old_tip == first and result.new_tip == third
    assert result.enqueued == (second, third)
    registry = CoreRegistry(state / "registry.json").get(key)
    assert registry["observed_history"] == [first, second, third]
    assert registry["config"] == {"digest": "a" * 64, "path": "configs/admitted.json"}
    queue = json.loads((state / "reconcile-queue.json").read_text())
    assert [(row["core_key"], row["sha"]) for row in queue["items"]] == [
        (key, second), (key, third)]
    assert all(row["component_pins"] == pins for row in queue["items"])
    assert reconcile_all_tracked(state, component_pins={"perf": "3" * 40},
                                 allow_local=True)[0].enqueued == ()
    assert json.loads((state / "reconcile-queue.json").read_text()) == queue

    item_id = queue["items"][0]["item_id"]
    first_claim = claim_queued_item(state, item_id)
    assert first_claim is not None and first_claim.item["sha"] == second
    assert first_claim.item["component_pins"] == pins
    first_claim.item["component_pins"]["tests"] = "4" * 40
    assert claim_queued_item(state, item_id) is None
    interrupted = interrupt_queued_item(state, item_id, first_claim.attempt_id)
    assert interrupted["attempts"][0]["status"] == "interrupted"
    second_claim = claim_queued_item(state, item_id)
    assert second_claim is not None and second_claim.attempt_id != first_claim.attempt_id
    failed = finish_queued_item(state, item_id, second_claim.attempt_id,
                                status="failed", run_id="b" * 32)
    assert failed["attempts"][0]["status"] == "interrupted"
    assert failed["attempts"][1]["run_id"] == "b" * 32
    retry_queued_item(state, item_id)
    final_claim = claim_queued_item(state, item_id)
    assert final_claim is not None
    passed = finish_queued_item(state, item_id, final_claim.attempt_id,
                                status="passed", run_id="c" * 32)
    assert [attempt["status"] for attempt in passed["attempts"]] == [
        "interrupted", "failed", "passed"]
    assert passed["sha"] == second and passed["config_digest"] == "a" * 64
    assert passed["component_pins"] == pins


def test_force_push_and_missing_history_persist_diagnosis_without_advancing(tmp_path):
    source, remote, state, key, first = _tracked(tmp_path)
    second = _commit(source, "second")
    _git(source, "push", "origin", "main")
    pins = {"tests": "1" * 40}
    assert reconcile_tracked_core(state, key, component_pins=pins,
                                  allow_local=True).enqueued == (second,)
    _git(source, "reset", "--hard", first)
    forked = _commit(source, "forked")
    _git(source, "push", "--force", "origin", "main")
    result = reconcile_tracked_core(state, key, component_pins=pins,
                                    trigger="push", allow_local=True)
    assert result.status == "blocked" and result.diagnostic == "force_push"
    assert result.new_tip == forked
    assert CoreRegistry(state / "registry.json").get(key)["observed_commit"] == second
    queue = json.loads((state / "reconcile-queue.json").read_text())
    assert [row["sha"] for row in queue["items"]] == [second]
    assert [row["code"] for row in queue["diagnostics"]] == ["force_push"]
    reconcile_tracked_core(state, key, component_pins=pins, allow_local=True)
    assert len(json.loads((state / "reconcile-queue.json").read_text())["diagnostics"]) == 1

    other_state = tmp_path / "missing-state"
    registry = CoreRegistry(other_state / "registry.json")
    registry.upsert_observed(RepositoryRevision(key, remote.as_uri(), "main",
                                                "f" * 40, source))
    registry.attach_config(key, digest="a" * 64, path="configs/admitted.json")
    missing = reconcile_tracked_core(other_state, key, component_pins=pins,
                                     allow_local=True)
    assert missing.diagnostic == "missing_history"
    assert registry.get(key)["observed_commit"] == "f" * 40
    assert not json.loads((other_state / "reconcile-queue.json").read_text())["items"]
