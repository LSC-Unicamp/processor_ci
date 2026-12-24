"""Fail-closed controls for the direct Vex basic target boundary."""

from __future__ import annotations

from pathlib import Path

import pytest

from processorci.rtl_target import (
    REVIEWED_PINS, materialize_vex_basic_harness, preflight_vex_basic,
    vex_basic_fact_claims, vex_basic_applicability,
)


def test_direct_target_rejects_an_unreviewed_pin_before_workspace(tmp_path: Path) -> None:
    files = {role: tmp_path / role for role in REVIEWED_PINS}
    pins = REVIEWED_PINS | {"image": "a" * 64}
    with pytest.raises(ValueError, match="six pinned inputs"):
        preflight_vex_basic(files=files, pins=pins)


def test_direct_target_profile_is_one_case_and_tamper_closed(tmp_path: Path) -> None:
    assert vex_basic_applicability(wrapper_profile="vexriscv-wishbone-dual",
                                   case_id="RV32I/basic/000-addi")
    assert not vex_basic_applicability(wrapper_profile="vexriscv-wishbone-dual",
                                       case_id="RV32I/basic/001-sw")
    root = tmp_path / "harness"
    materialize_vex_basic_harness(output_root=root,
                                  image_sha256=REVIEWED_PINS["image"])
    claims = vex_basic_fact_claims(
        harness_root=root, core_sha256=REVIEWED_PINS["core"],
        controller_memory_sha256=REVIEWED_PINS["controller_memory"])
    assert len(claims) == 10
    assert next(claim.value for claim in claims if claim.name == "host_transport")[
        "communication_used"] is False
    (root / "profile.json").write_text((root / "profile.json").read_text().replace(
        '"data_memory_bytes": 4096', '"data_memory_bytes": 8192'))
    with pytest.raises(ValueError, match="profile changed"):
        vex_basic_fact_claims(
            harness_root=root, core_sha256=REVIEWED_PINS["core"],
            controller_memory_sha256=REVIEWED_PINS["controller_memory"])
