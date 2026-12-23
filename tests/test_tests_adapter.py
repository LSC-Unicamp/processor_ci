"""Finite Tests inventory and missing-target admission checks."""

import json
import subprocess
from pathlib import Path

import pytest

from processorci.adapters.tests import select_tests

EVIDENCE = "a" * 64


def _fixture(root: Path) -> str:
    basic = root / "tests" / "RV32I" / "basic"
    for kind, suffix in (("memory", ".hex"), ("reference", ".hex"), ("src", ".s")):
        directory = basic / kind
        directory.mkdir(parents=True)
        (directory / f"000-addi{suffix}").write_text("00000013\n")
    (root / "config.json").write_text(json.dumps({"test_directories": [
        {"name": "RV32I", "path": "/unavailable/legacy/path", "basic_breakpoint": 60},
    ]}))
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "config.json", "tests"], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", "commit", "-qm", "pin"], check=True)
    return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()


def test_basic_selection_is_pinned_and_target_gaps_remain_visible(tmp_path):
    component = tmp_path / "component"
    revision = _fixture(component)
    selected = select_tests(component_root=component, march="rv32i",
                            march_provenance="source_backed_assumption",
                            march_evidence_sha256=EVIDENCE,
                            expected_component_revision=revision)
    assert selected.status == "partial"
    assert selected.missing_packages == ("act4", "riscv_dv")
    assert "reset_pc" in selected.missing_target_facts
    assert [case.case_id for case in selected.cases] == ["RV32I/basic/000-addi"]
    assert selected.cases[0].source_path.endswith("000-addi.s")
    assert selected.march_provenance == "source_backed_assumption"
    assert selected.as_dict()["cases"][0]["memory_sha256"] == selected.cases[0].memory_sha256
    assert select_tests(component_root=component, march=None).status == "blocked"
    assert not select_tests(component_root=component, march="rv64i",
                            march_provenance="source_backed_assumption",
                            march_evidence_sha256=EVIDENCE).cases
    with pytest.raises(ValueError, match="checked provenance"):
        select_tests(component_root=component, march="rv32i")
    with pytest.raises(ValueError, match="selected component pin"):
        select_tests(component_root=component, march="rv32i",
                     march_provenance="source_backed_assumption",
                     march_evidence_sha256=EVIDENCE,
                     expected_component_revision="0" * 40)
    (component / "tests/RV32I/basic/reference/000-addi.hex").unlink()
    with pytest.raises(ValueError, match="differ from selected Git revision"):
        select_tests(component_root=component, march="rv32i",
                     march_provenance="source_backed_assumption",
                     march_evidence_sha256=EVIDENCE)


def test_pinned_tests_branch_exposes_reviewed_finite_catalog():
    component = Path(__file__).resolve().parents[1] / "components" / "tests"
    revision = subprocess.check_output(
        ["git", "-C", str(component), "rev-parse", "HEAD"], text=True,
    ).strip()
    selected = select_tests(component_root=component, march="rv32i_zicsr_zifencei",
                            march_provenance="source_backed_assumption",
                            march_evidence_sha256=EVIDENCE,
                            expected_component_revision=revision)
    assert selected.status == "partial"
    assert len(selected.cases) == 49
    assert {case.case_id.split("/")[0] for case in selected.cases} == {
        "RV32I", "RV32Zicsr",
    }
    assert len(selected.published_packages) == 41
    assert {package.family for package in selected.published_packages} == {"act4", "riscv_dv"}
    assert all(package.manifest_sha256 for package in selected.published_packages)
    assert len(selected.source_cases) == 27
    assert all(case.status == "requires_build" for case in selected.source_cases)
    assert selected.missing_packages == ()
    with_m = select_tests(component_root=component, march="rv32im_zicsr_zifencei",
                          march_provenance="source_backed_assumption",
                          march_evidence_sha256=EVIDENCE,
                          expected_component_revision=revision)
    assert len(with_m.published_packages) == 49
    bitmanip = select_tests(component_root=component, march="rv32i_zbb",
                            march_provenance="source_backed_assumption",
                            march_evidence_sha256=EVIDENCE,
                            expected_component_revision=revision)
    assert bitmanip.unconfigured_source_groups == ("RV32Zbb",)
