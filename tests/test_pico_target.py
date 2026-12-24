"""Focused fail-closed checks for the pinned Pico Controller target."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from processorci.pico_target import (
    _rv32i_source_assumption, materialize_pico_basic_harness,
    select_pico_rv32i_pilot,
)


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
