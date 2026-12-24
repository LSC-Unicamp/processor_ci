"""Evidence boundaries shared by the central CLI and optional MCP."""

from __future__ import annotations

import hashlib
import json
import sys
import types
from pathlib import Path

import pytest

from processorci.cli import main
from processorci.coordination import CoordinationService
from processorci.mcp_server import create_server
from processorci.results import RunStore


def _saved_run(root: Path) -> tuple[str, str]:
    store = RunStore(root)
    run_id = store.start_run("owner/core", "main", "a" * 40, "b" * 64,
                             {"discover": "c" * 40, "wrapper": "d" * 40,
                              "perf": "e" * 40})
    store.record_stage(run_id, "target_facts", "blocked", details={
        "digest": "f" * 64,
        "facts": {"reset_pc": {"status": "unknown"},
                  "clocks": {"status": "verified"}},
    })
    attempt_id = store.record_stage(run_id, "tests", "partial",
                                    stderr="missing reset PC\n", details={
        "case_outcomes": [
            {"case_id": "RV32I/basic/add", "status": "blocked",
             "reasons": ["reset_pc:unknown", "package:requires_build"]},
            {"case_id": "RV32I/basic/sub", "status": "passed", "reasons": []},
        ]})
    store.record_stage(run_id, "inspector", "deferred")
    store.record_stage(run_id, "perf_asic", "failed", details={"target_id": "asap7"})
    store.finish_run(run_id, "blocked", summary={"cases": {
        "RV32I/basic/add": {"status": "blocked", "reasons": [
            "reset_pc:unknown", "package:requires_build"]},
        "RV32I/basic/sub": {"status": "passed", "reasons": []},
    }})
    return run_id, attempt_id


def test_cli_mcp_and_service_share_saved_ids_and_blockers(
        tmp_path: Path, capsys, monkeypatch) -> None:
    run_id, attempt_id = _saved_run(tmp_path)
    service = CoordinationService(tmp_path, tmp_path)
    expected = service.list_unresolved(run_id)
    assert {(row["owner"], row["key"]) for row in expected["requirements"]} >= {
        ("processorci_target", "reset_pc"), ("tests", "package:requires_build"),
        ("inspector", "checked_isa"), ("perf", "perf_asic:asap7"),
    }
    assert service.inspect_run(run_id)["case_statuses"] == {"blocked": 1, "passed": 1}
    first = service.plan_work(run_id, limit=1)
    second = service.plan_work(run_id, offset=first["next_offset"], limit=1)
    assert first["selected_case_count"] == 2
    assert first["work_view_digest"] == second["work_view_digest"]
    assert {row["case_id"] for row in first["cases"] + second["cases"]} == {
        "RV32I/basic/add", "RV32I/basic/sub"}
    assert first["cases"][0]["owners"] == ["processorci_target", "tests"]
    assert main(["--state-root", str(tmp_path), "unresolved", run_id]) == 0
    assert json.loads(capsys.readouterr().out) == expected

    class FakeMCP:
        def __init__(self, name):
            self.tools = {}

        def tool(self, function):
            self.tools[function.__name__] = function
            return function

    monkeypatch.setitem(sys.modules, "fastmcp", types.SimpleNamespace(FastMCP=FakeMCP))
    server = create_server(state_root=tmp_path, repository_root=tmp_path)
    assert json.loads(server.tools["list_unresolved"](run_id)) == expected
    evidence = json.loads(server.tools["collect_evidence"](run_id, attempt_id))
    assert evidence["streams"]["stderr"]["excerpt"] == "missing reset PC\n"

    path = tmp_path / "runs" / run_id / "logs" / attempt_id / "stderr.log"
    path.write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="digest changed"):
        service.collect_evidence(run_id, attempt_id)


def test_specialist_handoff_rejects_changed_or_unselected_evidence(tmp_path: Path) -> None:
    run_id, _ = _saved_run(tmp_path)
    service = CoordinationService(tmp_path, tmp_path)
    assert service.specialist_context(run_id, "discover")["status"] == "unsupported"
    assert service.specialist_context(run_id, "perf")["reason"] == (
        "select_one_retained_perf_target")
    catalog = tmp_path / "catalog.json"
    catalog.write_text('{"job":"pinned"}\n', encoding="utf-8")
    digest = hashlib.sha256(catalog.read_bytes()).hexdigest()
    # A saved target can name a catalog, but a missing specialist gitlink still blocks use.
    store = RunStore(tmp_path)
    second = store.start_run("owner/core", "main", "a" * 40, "b" * 64,
                             {"perf": "e" * 40})
    store.record_stage(second, "perf_asic", "failed", details={
        "target_id": "asap7", "catalog_sha256": digest,
        "argv": ["perf", "--catalog", str(catalog)],
    })
    store.finish_run(second, "failed")
    assert service.specialist_context(second, "perf", "asap7")["reason"] == (
        "specialist_pin_not_materialized")
    catalog.write_text('{"job":"changed"}\n', encoding="utf-8")
    assert service.specialist_context(second, "perf", "asap7")["reason"] == (
        "perf_catalog_missing_or_changed")
