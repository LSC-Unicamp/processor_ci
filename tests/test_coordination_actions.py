"""Durable I5 attachment and target proposal boundaries."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from processorci.coordination import _digest, _git
from processorci.results import RunStore
from processorci.target_proposals import TargetProposals


_JOB = "1" * 64
_PLAN = "2" * 64


def _source(state: Path) -> tuple[Path, str]:
    path = state / "repositories" / "sources" / "fixture" / "checkout"
    path.mkdir(parents=True)
    subprocess.run(("git", "init", "-q", str(path)), check=True)
    (path / "core.sv").write_text("module core; endmodule\n")
    subprocess.run(("git", "-C", str(path), "add", "core.sv"), check=True)
    subprocess.run(("git", "-C", str(path), "-c", "user.name=Fixture",
                    "-c", "user.email=fixture@example.invalid", "commit", "-qm",
                    "fixture"), check=True)
    return path, _git(path, "rev-parse", "HEAD")


def test_perf_attachment_is_parent_bound_and_immutable(tmp_path: Path, monkeypatch) -> None:
    repository = Path(__file__).resolve().parents[1]
    source, revision = _source(tmp_path)
    perf_pin = _git(repository / "components" / "perf", "rev-parse", "HEAD")
    store = RunStore(tmp_path)
    run_id = store.start_run("fixture/core", "main", revision, "b" * 64,
                             {"perf": perf_pin})
    store.record_stage(run_id, "source", "passed", details={"checkout": str(source)})
    catalog = tmp_path / "catalog.json"
    perf_state = tmp_path / "perf-jobs"
    catalog.write_text(json.dumps({"state_root": str(perf_state), "selections": {"asic:target": {
        "source_root": str(source), "admitted_config_sha256": "b" * 64,
    }}}))
    store.record_stage(run_id, "perf_asic", "failed", details={
        "target_id": "target", "catalog_sha256": hashlib.sha256(catalog.read_bytes()).hexdigest(),
        "plan_digest": _PLAN, "execution": {"job_id": _JOB},
        "argv": ["perf", "--catalog", str(catalog)],
    })
    store.finish_run(run_id, "failed")
    service = TargetProposals(tmp_path, repository)
    session = service.open_specialist_session(run_id, "perf", "target")
    assert session["status"] == "open"

    def saved_result(component, argv, **kwargs):
        return {"job_id": argv[-1], "stage": "asic", "plan_digest": _PLAN,
                "status": "failed"}

    monkeypatch.setattr("processorci.coordination_actions._specialist_json", saved_result)
    with pytest.raises(ValueError, match="not attributed"):
        service.attach_specialist_receipt(session["session_id"], "3" * 64)
    attached = service.attach_specialist_receipt(session["session_id"], _JOB)
    assert attached["status"] == "evidence_only"
    assert service.attach_specialist_receipt(session["session_id"], _JOB) == attached
    assert service.specialist_attachment(session["session_id"],
                                         attached["attachment_id"]) == attached

    review = tmp_path / "review.json"
    review.write_text('{"status":"reviewed"}\n')
    change = {"kind": "memory", "review_receipt": str(review),
              "review_sha256": hashlib.sha256(review.read_bytes()).hexdigest()}
    candidate_id = "4" * 64
    candidate_plan = {"job_id": candidate_id, "plan_digest": "5" * 64,
                      "stage": "asic", "state_root": str(perf_state)}
    candidate_catalog = tmp_path / "candidate-catalog.json"
    candidate_catalog.write_text(json.dumps({
        "state_root": str(perf_state), "selections": {"asic:target": {
            "source_root": str(source), "admitted_config_sha256": "b" * 64,
            "replay_of": _JOB, "reviewed_change": change}}}))
    admission_path = perf_state / candidate_id / "replay_admission.json"
    admission_path.parent.mkdir(parents=True)
    admission_path.write_text(json.dumps({
        "kind": "perf-asic-replay-admission", "status": "admitted_for_disposable_replay",
        "original_job_id": _JOB, "failing_plan_digest": _PLAN,
        "candidate_plan_digest": candidate_plan["plan_digest"], "change": change}))

    def replay_result(component, argv, **kwargs):
        if argv[-1] == _JOB:
            return saved_result(component, argv)
        operation = argv[argv.index("--catalog") + 2]
        if operation == "plan":
            return {"plan": candidate_plan}
        if operation == "status":
            return {"job_id": candidate_id, "plan_digest": candidate_plan["plan_digest"],
                    "plan": candidate_plan}
        return {"job_id": candidate_id, "stage": "asic",
                "plan_digest": candidate_plan["plan_digest"], "status": "succeeded"}

    monkeypatch.setattr("processorci.coordination_actions._specialist_json", replay_result)
    replay = service.attach_perf_replay(session["session_id"], _JOB, candidate_id,
                                        str(candidate_catalog))
    assert replay["status"] == "validated"
    assert service.specialist_attachment(session["session_id"],
                                         replay["attachment_id"]) == replay
    candidate_catalog.write_text(candidate_catalog.read_text() + " ")
    with pytest.raises(ValueError, match="candidate catalog changed"):
        service.specialist_attachment(session["session_id"], replay["attachment_id"])
    saved = (tmp_path / "coordination" / "sessions" / session["session_id"] /
             f"attachment-{attached['attachment_id']}.json")
    saved.write_text("{}\n")
    with pytest.raises(ValueError, match="attachment differs"):
        service.attach_specialist_receipt(session["session_id"], _JOB)
    with pytest.raises(ValueError, match="attachment identity changed"):
        service.specialist_attachment(session["session_id"], attached["attachment_id"])


def test_target_proposal_cannot_promote_unavailable_source(tmp_path: Path) -> None:
    repository = Path(__file__).resolve().parents[1]
    source, revision = _source(tmp_path)
    store = RunStore(tmp_path)
    run_id = store.start_run("fixture/core", "main", revision, "b" * 64,
                             {"wrapper": "c" * 40})
    store.record_stage(run_id, "source", "passed", details={"checkout": str(source)})
    store.record_stage(run_id, "wrapper", "passed", details={
        "candidate_sha256": "af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22",
        "profile": "vexriscv-wishbone-dual", "qualification": "fully_qualified",
        "config_sha256": "b" * 64, "source_revision": revision,
    })
    store.record_stage(run_id, "tests", "blocked", details={
        "case_outcomes": [{"case_id": "RV32I/basic/000-addi", "status": "blocked"}],
    })
    store.finish_run(run_id, "blocked")
    service = TargetProposals(tmp_path, repository)
    proposed = service.propose_target_profile(
        run_id, profile="vexriscv-rv32i-basic-direct-memory-v1",
        case_id="RV32I/basic/000-addi", fact_name="reset_pc",
        fact_value=0x80000000, reason="check one exact target")
    result = service.validate_target_profile(proposed["proposal_id"])
    assert result["status"] == "blocked"
    assert service.target_candidate_result(proposed["proposal_id"]) == result
    assert service.validate_target_profile(proposed["proposal_id"]) == result
    path = (tmp_path / "coordination" / "target-proposals" / proposed["proposal_id"] /
            "result.json")
    path.write_text(json.dumps({**result, "status": "validated"}))
    with pytest.raises(ValueError, match="target result differs"):
        service.target_candidate_result(proposed["proposal_id"])
