"""Focused fail-closed checks for the pinned Pico Controller target."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from processorci.pico_target import (
    _rv32i_source_assumption, materialize_pico_basic_harness,
    select_pico_rv32i_pilot,
)
from processorci.serial_workload_target import (
    VEX_SERIAL_PROFILE, package_word_writes, render_serial_bench,
    select_serial_profile,
)
from processorci.pico_target import CORE_REVISION, WRAPPER_CANDIDATE_SHA256
from processorci.rtl_target import REVIEWED_PINS as VEX_PINS


def test_pilot_assumption_requires_selected_core_parameters() -> None:
    defaults = ("COMPRESSED_ISA", "ENABLE_PCPI", "ENABLE_MUL",
                "ENABLE_FAST_MUL", "ENABLE_DIV", "PROGADDR_RESET")
    source = "\n".join(
        f"parameter [31:0] {name} = {('32\'h 0000_0000' if name == 'PROGADDR_RESET' else '0')},"
        for name in defaults
    )
    candidate = "picorv32_wb #(\n" + "\n".join(
        f".{name}(0)," for name in defaults
    )
    _rv32i_source_assumption(source, candidate)
    with pytest.raises(ValueError, match="ENABLE_DIV override"):
        _rv32i_source_assumption(source, candidate.replace(".ENABLE_DIV(0)",
                                                       ".ENABLE_DIV(1)"))


def test_unqualified_pico_never_materializes_or_selects_target(tmp_path: Path) -> None:
    handoff = SimpleNamespace(status="blocked", qualification="unqualified")
    assert select_pico_rv32i_pilot(
        repository_url="https://github.com/other/core",
        source_revision="a" * 40, config_sha256="b" * 64,
        source_root=tmp_path, handoff=handoff,
    ) is None
    root = tmp_path / "harness"
    with pytest.raises(ValueError, match="qualified Wrapper"):
        materialize_pico_basic_harness(output_root=root, handoff=handoff,
                                       case=SimpleNamespace(), tests_root=tmp_path)
    assert not root.exists()


def test_custom_serial_plan_uses_controller_and_communication_commands() -> None:
    package = {
        "isa": "rv32i",
        "entry": 0,
        "segments": [
            {"address": 0, "file_size": 4, "memory_size": 4,
             "hex": "93001000"},
            {"address": 60, "file_size": 0, "memory_size": 8, "hex": ""},
        ],
        "oracle": {"address": 60},
        "completion": {"max_cycles": 3000},
    }
    assert package_word_writes(package) == ((0, 0x00100093),)
    bench = render_serial_bench(package)
    for command in ("8'h53", "8'h52", "send_command(8'h57, 24'd0)",
                    "send_word(32'h00100093)", "send_command(8'h44, 24'd15)",
                    "send_command(8'h54, 24'd3000)", "send_command(8'h75, 24'd0)",
                    "send_command(8'h4c, 24'd15)", "send_command(8'h4c, 24'd16)"):
        assert command in bench
    package["entry"] = 4
    with pytest.raises(ValueError, match="reset PC"):
        package_word_writes(package)
    package["entry"] = 0
    package["segments"][1]["address"] = 4092
    with pytest.raises(ValueError, match="exceeds Controller RAM"):
        package_word_writes(package)


def test_dual_memory_serial_plan_projects_two_config_address_spaces() -> None:
    package = {
        "isa": "rv32i", "entry": 0x80000000,
        "segments": [
            {"address": 0x80000000, "file_size": 4, "memory_size": 4,
             "hex": "93001000"},
            {"address": 60, "file_size": 0, "memory_size": 8, "hex": ""},
        ],
        "oracle": {"address": 60}, "completion": {"max_cycles": 3000},
    }
    assert package_word_writes(package, profile=VEX_SERIAL_PROFILE) == (
        (0, 0x00100093), (0x80000f, 0), (0x800010, 0))
    bench = render_serial_bench(package, profile=VEX_SERIAL_PROFILE)
    assert "Controller #(" in bench
    assert "processorci_top ptop (" in bench
    assert "send_command(8'h57, 24'd8388623);" in bench
    assert "send_command(8'h44, 24'd15);" in bench
    assert "send_command(8'h4c, 24'd8388623);" in bench
    package["isa"] = "rv32im"
    assert package_word_writes(package, profile=VEX_SERIAL_PROFILE)
    with pytest.raises(ValueError, match="ISA exceeds"):
        package_word_writes(package)
    package["isa"] = "rv32i"
    package["segments"][0]["memory_size"] = 4097
    with pytest.raises(ValueError, match="exceeds Controller RAM"):
        package_word_writes(package, profile=VEX_SERIAL_PROFILE)


def test_serial_profile_selection_requires_reviewed_candidate_and_isa() -> None:
    isa = SimpleNamespace(provenance="source_backed_assumption")
    handoff = SimpleNamespace(status="qualified", qualification="fully_qualified",
                              profile="vexriscv-wishbone-dual",
                              candidate_sha256=VEX_PINS["wrapper"])
    selected = select_serial_profile(
        repository_url="https://github.com/spinalhdl/vexriscv.git",
        source_revision="a" * 40, handoff=handoff, isa_profile=isa)
    assert selected == ("vex", VEX_SERIAL_PROFILE)
    assert select_serial_profile(
        repository_url="https://github.com/yosyshq/picorv32.git",
        source_revision=CORE_REVISION,
        handoff=SimpleNamespace(status="qualified", qualification="fully_qualified",
                                profile="wishbone", candidate_sha256=WRAPPER_CANDIDATE_SHA256),
        isa_profile=isa)[0] == "pico"
    handoff.candidate_sha256 = "0" * 64
    assert select_serial_profile(
        repository_url="https://github.com/spinalhdl/vexriscv.git",
        source_revision="a" * 40, handoff=handoff, isa_profile=isa) is None
