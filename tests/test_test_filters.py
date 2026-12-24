"""Focused requests never silently broaden or empty the Tests inventory."""

import pytest

from processorci.adapters.tests import (DirectedCase, PublishedPackage,
                                        TestSelection as SelectedInventory)
from processorci.test_filters import filter_test_selection


def test_checked_isa_filter_selects_exact_cases_and_rejects_unknown_requests():
    selection = SelectedInventory(
        "partial", "selected", "a" * 40, "b" * 64,
        "rv32im", "source_backed_assumption", "c" * 64,
        (DirectedCase("RV32I/basic/addi", "a", "d" * 64, "b", "e" * 64,
                      "c", "f" * 64, 1),
         DirectedCase("RV32M/basic/mul", "g", "1" * 64, "h", "2" * 64,
                      "i", "3" * 64, 1)),
        (PublishedPackage("riscv_dv", "riscv-dv/mul", "rv32im", "manifest", "4" * 64, ()),),
        (), (), (), (),
    )
    full = filter_test_selection(selection)
    assert full.scope == "full_compatible"
    assert len(full.selected_ids) == 3
    focused = filter_test_selection(selection, extension="M")
    assert focused.scope == "focused"
    assert focused.selected_ids == ("RV32M/basic/mul", "riscv-dv/mul")
    assert focused.excluded_ids == ("RV32I/basic/addi",)
    assert filter_test_selection(selection, case_id="RV32I/basic/addi").selected_ids == (
        "RV32I/basic/addi",)
    with pytest.raises(ValueError, match="outside the selected ISA"):
        filter_test_selection(selection, extension="A")
    with pytest.raises(ValueError, match="absent"):
        filter_test_selection(selection, case_id="RV32I/basic/unknown")
