"""Target facts cannot outgrow the selected component and candidate bytes."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from processorci.target_facts import EvidenceRef, TargetFactClaim, build_target_fact_receipt


def _component(root: Path, files: dict[str, str]) -> tuple[Path, str]:
    root.mkdir()
    subprocess.run(("git", "init", "-q", str(root)), check=True)
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    subprocess.run(("git", "-C", str(root), "add", "."), check=True)
    subprocess.run(("git", "-C", str(root), "-c", "user.name=Fixture", "-c",
                    "user.email=fixture@example.invalid", "commit", "-qm", "fixture"), check=True)
    revision = subprocess.check_output(("git", "-C", str(root), "rev-parse", "HEAD"), text=True).strip()
    return root, revision


def _selected(tmp_path: Path):
    controller, controller_revision = _component(tmp_path / "controller", {
        "rtl/controller.sv": "module Controller; endmodule\n",
        "rtl/interpreter.sv": "module Interpreter; endmodule\n",
        "rtl/memory.sv": "module Memory; endmodule\n",
        "rtl/reset.sv": "module Reset; endmodule\n",
    })
    communication, communication_revision = _component(tmp_path / "communication", {
        "core/serial.py": "class ProcessorCIInterface: pass\n",
    })
    candidate = tmp_path / "generated.sv"
    candidate.write_text("module Generated; localparam TARGET_RESET_PC = 0; endmodule\n", encoding="utf-8")
    candidate_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
    handoff = SimpleNamespace(
        status="qualified", qualification="fully_qualified", component_revision="a" * 40,
        source_revision="b" * 40, config_sha256="c" * 64,
        candidate_artifact=str(candidate), candidate_sha256=candidate_sha,
    )
    return controller, controller_revision, communication, communication_revision, candidate, handoff


def test_unknowns_and_conflicting_checked_claims(tmp_path: Path) -> None:
    controller, controller_revision, communication, communication_revision, candidate, handoff = _selected(tmp_path)
    evidence = EvidenceRef(
        "controller", "rtl/controller.sv",
        hashlib.sha256((controller / "rtl/controller.sv").read_bytes()).hexdigest(),
        "module Controller;",
    )
    reset_evidence = EvidenceRef(
        "wrapper_candidate", str(candidate), handoff.candidate_sha256,
        "localparam TARGET_RESET_PC = 0;",
    )
    selected = dict(
        wrapper_handoff=handoff, controller_root=controller,
        communication_root=communication,
        expected_controller_revision=controller_revision,
        expected_communication_revision=communication_revision,
    )
    unknown = build_target_fact_receipt(**selected)
    assert unknown.status == "blocked"
    assert unknown.facts["reset_pc"] == {"status": "unknown", "value": None, "evidence": []}
    assert unknown.source_pins["controller"]["rtl/controller.sv"] == evidence.sha256

    one_fact = build_target_fact_receipt(**selected, claims=(
        TargetFactClaim("reset_pc", "verified", 0, (reset_evidence,)),
    ))
    assert one_fact.facts["reset_pc"]["status"] == "verified"
    assert one_fact.facts["reset_pc"]["value"] == 0
    assert one_fact.status == "blocked"  # The other target facts are unproved.

    claimed = build_target_fact_receipt(**selected, claims=(
        TargetFactClaim("reset_pc", "verified", 0, (reset_evidence,)),
        TargetFactClaim("reset_pc", "assumed", 4, (evidence,)),
    ))
    assert claimed.status == "blocked"
    assert claimed.conflicts == ("reset_pc",)
    assert claimed.facts["reset_pc"]["status"] == "conflict"
    assert claimed.digest != unknown.digest
    with pytest.raises(ValueError, match="excerpt is absent"):
        build_target_fact_receipt(**selected, claims=(TargetFactClaim(
            "reset_pc", "verified", 0,
            (EvidenceRef("controller", "rtl/controller.sv", evidence.sha256,
                         "parameter RESET_PC = 0"),),
        ),))


def test_source_candidate_and_revision_drift_rejected(tmp_path: Path) -> None:
    controller, controller_revision, communication, _, candidate, handoff = _selected(tmp_path)
    selected = dict(wrapper_handoff=handoff, controller_root=controller,
                    communication_root=communication)
    with pytest.raises(ValueError, match="Controller differs"):
        build_target_fact_receipt(**selected, expected_controller_revision="0" * 40)

    candidate.write_text("module Mutated; endmodule\n", encoding="utf-8")
    with pytest.raises(ValueError, match="candidate artifact differs"):
        build_target_fact_receipt(**selected)

    candidate.write_text("module Generated; localparam TARGET_RESET_PC = 0; endmodule\n", encoding="utf-8")
    (controller / "rtl/controller.sv").write_text("module Mutated; endmodule\n", encoding="utf-8")
    with pytest.raises(ValueError, match="differs from component revision"):
        build_target_fact_receipt(**selected, expected_controller_revision=controller_revision)


def test_report_pinned_generated_source_and_execution_artifact(tmp_path: Path) -> None:
    controller, _, communication, _, _, handoff = _selected(tmp_path)
    core, revision = _component(tmp_path / "core", {"src/build.txt": "checked input\n"})
    handoff.source_revision = revision
    generated = core / "Generated.v"
    generated.write_text("module Generated; localparam TARGET_RESET_PC = 'h80000000; endmodule\n")
    generated_sha = hashlib.sha256(generated.read_bytes()).hexdigest()
    report = tmp_path / "discover.json"
    report.write_text(json.dumps({
        "source_revision": revision, "source_dirty": False,
        "source_pin_reusable": True, "final_status": "success",
        "canonical_config_artifact": {"sha256": handoff.config_sha256},
        "successful_candidate": {"files": ["Generated.v"]},
        "artifact_references": [{"path": "Generated.v", "sha256": generated_sha}],
    }))
    report_sha = hashlib.sha256(report.read_bytes()).hexdigest()
    evidence_root = tmp_path / "run"
    evidence_root.mkdir()
    harness = evidence_root / "tb.sv"
    harness.write_text("initial begin $readmemh(IMAGE, dut.memory); end\n")
    harness_sha = hashlib.sha256(harness.read_bytes()).hexdigest()
    selected = dict(
        wrapper_handoff=handoff, controller_root=controller,
        communication_root=communication, source_root=core,
        source_paths=("Generated.v",), discover_report_path=report,
        discover_report_sha256=report_sha, evidence_root=evidence_root,
        evidence_paths=("tb.sv",),
    )
    receipt = build_target_fact_receipt(**selected, claims=(
        TargetFactClaim("reset_pc", "verified", 0x80000000, (
            EvidenceRef("core_source", "Generated.v", generated_sha,
                        "localparam TARGET_RESET_PC = 'h80000000;"),
        )),
        TargetFactClaim("image_loading", "verified", "direct_preload", (
            EvidenceRef("execution_artifact", str(harness), harness_sha,
                        "$readmemh(IMAGE, dut.memory);"),
        )),
    ))
    assert receipt.facts["reset_pc"]["status"] == "verified"
    assert receipt.source_pins["core_source"] == {"Generated.v": generated_sha}
    assert receipt.source_pins["execution_artifact"] == {str(harness): harness_sha}
    assert receipt.discover_report_sha256 == report_sha

    generated.write_text("module Changed; endmodule\n")
    with pytest.raises(ValueError, match="differs from Discover report"):
        build_target_fact_receipt(**selected)
    generated.write_text("module Generated; localparam TARGET_RESET_PC = 'h80000000; endmodule\n")
    harness.write_text("initial begin end\n")
    with pytest.raises(ValueError, match="target evidence differs"):
        build_target_fact_receipt(**selected, claims=(TargetFactClaim(
            "image_loading", "verified", "direct_preload", (
                EvidenceRef("execution_artifact", str(harness), harness_sha,
                            "$readmemh(IMAGE, dut.memory);"),
            )),
        ))
