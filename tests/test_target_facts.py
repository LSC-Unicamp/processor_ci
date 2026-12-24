"""Target facts cannot outgrow the selected component and candidate bytes."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from processorci.target_facts import (
    EvidenceRef, TargetFactClaim, build_target_fact_receipt, target_identity_digest,
)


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


def test_target_contract_identity_survives_run_paths_and_core_revision(tmp_path: Path) -> None:
    common = tmp_path / "common"
    common.mkdir()
    controller, controller_revision, communication, communication_revision, _, base = _selected(common)

    def receipt(name: str, *, source_comment: str, timeout: int = 40,
                candidate_suffix: str = "", bench_suffix: str = ""):
        root = tmp_path / name
        root.mkdir()
        core, revision = _component(root / "core", {
            "src/core.v": f"parameter RESET_PC = 0; // {source_comment}\n",
        })
        source_sha = hashlib.sha256((core / "src/core.v").read_bytes()).hexdigest()
        candidate = root / "generated.sv"
        candidate.write_text("module Generated; endmodule\n" + candidate_suffix)
        candidate_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
        handoff = SimpleNamespace(**vars(base))
        handoff.source_revision = revision
        handoff.candidate_artifact = str(candidate)
        handoff.candidate_sha256 = candidate_sha
        harness_root = root / "harness"
        harness_root.mkdir()
        bench = harness_root / "tb.sv"
        bench.write_text("module tb; endmodule\n" + bench_suffix)
        profile = harness_root / "target_profile.json"
        profile.write_text(json.dumps({
            "source_revision": revision, "source_sha256": source_sha,
            "run_timeout_seconds": timeout, "config_sha256": handoff.config_sha256,
        }, indent=2, sort_keys=True) + "\n")
        claims = (
            TargetFactClaim("reset_pc", "verified", 0, (
                EvidenceRef("core_source", "src/core.v", source_sha,
                            "parameter RESET_PC = 0;"),
            )),
            TargetFactClaim("wall_timeout", "verified", timeout, (
                EvidenceRef("execution_artifact", str(profile),
                            hashlib.sha256(profile.read_bytes()).hexdigest(),
                            f'"run_timeout_seconds": {timeout}'),
            )),
        )
        return build_target_fact_receipt(
            wrapper_handoff=handoff, controller_root=controller,
            communication_root=communication,
            expected_controller_revision=controller_revision,
            expected_communication_revision=communication_revision,
            source_root=core, source_paths=("src/core.v",),
            evidence_root=harness_root, evidence_paths=("tb.sv", "target_profile.json"),
            claims=claims,
        )

    first = receipt("first", source_comment="old core")
    second = receipt("second", source_comment="new core")
    assert first.source_revision != second.source_revision
    assert first.digest != second.digest
    assert first.identity_digest == second.identity_digest
    assert target_identity_digest(first) == target_identity_digest(second)
    assert "source_revision" not in first.identity_payload
    assert first.identity_payload["source_pins"]["core_source"] == {"paths": ["src/core.v"]}
    shutil.rmtree(tmp_path / "first" / "harness")
    assert target_identity_digest(first) == second.identity_digest

    changed_timeout = receipt("changed-timeout", source_comment="new core", timeout=41)
    changed_binding = receipt("changed-binding", source_comment="new core",
                              candidate_suffix="// new binding\n")
    changed_artifact = receipt("changed-artifact", source_comment="new core",
                               bench_suffix="// new bench behavior\n")
    assert changed_timeout.identity_digest != first.identity_digest
    assert changed_binding.identity_digest != first.identity_digest
    assert changed_artifact.identity_digest != first.identity_digest
    tampered = first.as_dict()
    tampered["identity_payload"]["facts"]["wall_timeout"]["value"] = 41
    with pytest.raises(ValueError, match="full integrity digest differs"):
        target_identity_digest(tampered)
