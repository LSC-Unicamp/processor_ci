"""Bounded protocol and program checks for archived imported wrappers.

The selected real core and wrapper are analyzed together first. The replay then
substitutes a bus stimulus with the selected core's exact entity declaration.
Each selected processor also executes the pinned load/store program afterward.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "components/wrapper"))
CORES = ROOT.parent / "RV-Bench" / "cores"
ARCHIVE = "rvbench-v1.0-correction5-8653260"
PINS = {
    "leaf": (
        "6ecd2ee4e26aa7f1dcc3e02b8e260bfb67033da9",
        "5c787fade766524a436e6283c2a368e2248688ec3061c23b643c61dffe26b995",
        "c90c384b44f24643aefa50f3ef0f51e0d1dd15d183c0f0e29ea64693aed80b24",
        "leaf_wrapper.vhd", "cpu/rtl/leaf.vhdl", "cpu/rtl/core_pkg.vhdl",
    ),
    "potato": (
        "404e6bb26f38931d6c6982ba4631dc7724f15409",
        "c2764db654fa93472d11582d21edb85f4e68a8b1cc4e1e0af71c38d023a1224b",
        "7fe119bd3c94409fa669b9220b56e56e6c6ed3c9a4bc12b35930a2662f9f249b",
        "potato_wrapper.vhd", "src/pp_potato.vhd", "src/pp_types.vhd",
    ),
}
SV_PINS = {
    "Grande-Risco-5_complete": (
        "7d43bedc104d188e77804c434cf915fb70dd2cfdf40d1e33a7914f5447284b78",
        "07743abca48611b555469845b9291ef12516683752c199a5d089a5ed9c715442",
    ),
    "Grande-Risco-5_max": (
        "5d9dcee9f90d93332550e895c277d0253a2aac402b6fd049dc67ef6563faac64",
        "9d2f042794f21067c5c7e31cdf00993ccdc87bb40342b226ef00d900ef66f698",
    ),
}
PROGRAM_SHA = "aac3831c11ff687cc973fa5e922e56a25def014d213f209366c9bacbce7692ab"


def _run(argv, cwd, *, timeout=60):
    result = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=timeout)
    output = (result.stdout + result.stderr).decode(errors="replace")
    assert result.returncode == 0, output[:2000]
    return output


def _program_image(path):
    package = ROOT / "components/wrapper/tests/fixtures/wrapper_directed_load_store.json"
    assert hashlib.sha256(package.read_bytes()).hexdigest() == PROGRAM_SHA
    document = json.loads(package.read_text())
    assert document["isa"] == "rv32i" and document["entry"] == 0
    assert document["oracle"]["events"] == [
        {"kind": "read", "address": 256, "value": 5},
        {"kind": "write", "address": 260, "value": 5},
        {"kind": "write", "address": 60, "value": 5},
    ]
    words = [0] * 1024
    for segment in document["segments"]:
        data = bytes.fromhex(segment["hex"])
        assert len(data) == segment["file_size"] and len(data) % 4 == 0
        for index in range(0, len(data), 4):
            words[(segment["address"] + index) // 4] = int.from_bytes(
                data[index:index + 4], "little")
    path.write_text("".join(f"{word:08x}\n" for word in words))
    return words


@pytest.mark.parametrize("name", ("leaf", "potato"))
def test_archived_imported_wrapper_wishbone_protocol(tmp_path, name):
    if shutil.which("ghdl") is None:
        pytest.skip("GHDL unavailable")
    head, config_hash, wrapper_hash, entry, top_source, package = PINS[name]
    config = ROOT / "configs" / ARCHIVE / "cores" / f"{name}.json"
    wrapper = ROOT / "wrappers" / ARCHIVE / "cores" / name / entry
    if not config.is_file() or not wrapper.is_file():
        pytest.skip("archived selected inputs unavailable")
    assert hashlib.sha256(config.read_bytes()).hexdigest() == config_hash
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_hash
    selected = json.loads(config.read_text())
    source_root = CORES / selected["folder"]
    if not source_root.is_dir():
        pytest.skip("selected RV-Bench checkout unavailable")
    current = _run(("git", "rev-parse", "HEAD"), source_root).strip()
    if current != head:
        pytest.skip("archived selected checkout has moved")
    sources = [source_root / relative for relative in selected["files"]]
    assert all(path.is_file() and not path.is_symlink() for path in sources)
    if _run(("git", "status", "--porcelain", "--untracked-files=all", "--",
             *selected["files"]), source_root).strip():
        pytest.skip("archived selected source bytes have moved")
    assert selected["top_module"] == ("leaf" if name == "leaf" else "pp_potato")

    # The original imported bundle must elaborate with the checked real core.
    real = tmp_path / "real"
    real.mkdir()
    flags = ("-fsynopsys", "-frelaxed") if name == "leaf" else ()
    _run(("ghdl", "-a", "--std=08", *flags, *(str(p) for p in sources), str(wrapper)), real)
    _run(("ghdl", "-e", "--std=08", *flags, "processorci_top"), real)

    # Reuse the existing delayed-ACK and masked-write fixture with exactly the
    # selected core's entity and its source-backed Wishbone port names.
    entity = (source_root / top_source).read_text().split(
        f"end entity {selected['top_module']};", 1
    )[0] + f"end entity {selected['top_module']};\n"
    if name == "potato":
        entity = entity.replace("use work.pp_utilities.all;", "")
    template = (ROOT / "components/wrapper/core/fixtures/wishbone_standard_core.vhd").read_text()
    architecture = (f"architecture rtl of {selected['top_module']} is" +
                    template.split("architecture rtl of fixture_core is", 1)[1])
    substitutions = (
        (("rst_ni", "rst_i"), ("rst_i = '0'", "rst_i = '1'"),
         ("addr_o", "adr_o"), ("wdata_o", "dat_o"), ("rdata_i", "dat_i"))
        if name == "leaf" else
        (("clk_i", "clk"), ("rst_ni", "reset"),
         ("reset = '0'", "reset = '1'"), ("cyc_o", "wb_cyc_out"),
         ("stb_o", "wb_stb_out"), ("we_o", "wb_we_out"),
         ("sel_o", "wb_sel_out"), ("addr_o", "wb_adr_out"),
         ("wdata_o", "wb_dat_out"), ("ack_i", "wb_ack_in"),
         ("rdata_i", "wb_dat_in"))
    )
    for original, replacement in substitutions:
        architecture = architecture.replace(original, replacement)
    replay = tmp_path / "replay"
    replay.mkdir()
    substitute = replay / "selected_protocol_core.vhd"
    substitute.write_text(entity + architecture)
    bench = ROOT / "components/wrapper/core/fixtures/wishbone_direct_tb.vhd"
    _run(("ghdl", "-a", "--std=08", str(source_root / package),
          str(substitute), str(wrapper), str(bench)), replay)
    _run(("ghdl", "-e", "--std=08", "tb"), replay)
    output = _run(("ghdl", "-r", "--std=08", "tb", "--assert-level=error",
                   "--stop-time=500ns"), replay)
    assert output.count("WISHBONE_DIRECT_PROTOCOL_PASS requests=2 acks=2 memory=11bb33dd") == 1

    from core.hdl_process import validate_wrapper_simulation
    from core.vhdl_response_oracle import VhdlAckEvent

    image = tmp_path / "program.hex"
    words = _program_image(image)
    order = ([0, 4, 8, 256, 12, ("W", 260), 16, ("W", 60)] if name == "leaf"
             else [0, 4, 8, 256, 8, 12, ("W", 260), 12, 16, ("W", 60)])
    expected = tuple(VhdlAckEvent(
        isinstance(item, tuple), item[1] if isinstance(item, tuple) else item,
        5 if isinstance(item, tuple) else 0,
        0 if isinstance(item, tuple) else words[item // 4], 0) for item in order)
    result = validate_wrapper_simulation(
        name, [str(path) for path in sources], [], extra_flags=list(flags),
        wrapper_path=wrapper, build_dir=tmp_path / "program-build", memory_file=image,
        simulation_cycles=4000, timeout=120, is_vhdl=True, vhdl_standard="08",
        vhdl_expected_ack_events=expected, vhdl_final_write=(60, 5),
        vhdl_completion_on_signature=True)
    assert (result["status"], result["stage"], result["smoke_only"]) == (
        "pass", "directed", False), result
    assert result["directed_validation"]["observed_count"] == len(expected)


@pytest.mark.parametrize("name", tuple(SV_PINS))
def test_archived_grande_risco_full_word_protocol(tmp_path, name):
    if shutil.which("verilator") is None:
        pytest.skip("Verilator unavailable")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if available < 12 * 1024 * 1024 or shutil.disk_usage(tmp_path).free < 4 * 2**30:
        pytest.skip("bounded Verilator resource threshold unavailable")
    config_hash, wrapper_hash = SV_PINS[name]
    config = ROOT / "configs" / ARCHIVE / "cores" / f"{name}.json"
    wrapper = ROOT / "wrappers" / ARCHIVE / "cores" / name / f"{name}.sv"
    assert hashlib.sha256(config.read_bytes()).hexdigest() == config_hash
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_hash
    selected = json.loads(config.read_text())
    source_root = CORES / selected["folder"]
    if not source_root.is_dir():
        pytest.skip("selected RV-Bench checkout unavailable")
    if _run(("git", "rev-parse", "HEAD"), source_root).strip() != (
            "81a6084117741fd99558be7c4d5be4d24692194d"):
        pytest.skip("archived selected checkout has moved")
    assert selected["top_module"] == "Grande_Risco5"
    sources = [source_root / relative for relative in selected["files"]]
    assert all(path.is_file() and not path.is_symlink() for path in sources)
    if _run(("git", "status", "--porcelain", "--untracked-files=all", "--",
             *selected["files"]), source_root).strip():
        pytest.skip("archived selected source bytes have moved")
    includes = [f"-I{source_root / relative}" for relative in selected["include_dirs"]]
    _run(("verilator", "--lint-only", "-Wno-fatal", "-DSIMULATION",
          "--top-module", "processorci_top", *includes,
          *(str(path) for path in sources), str(wrapper)), tmp_path)

    # This selected core has no byte-select output. Its archived bundle drives
    # full-word select, so the shared stimulus uses a full-word transaction.
    source = (source_root / "rtl/core/Grande_Risco5.sv").read_text()
    start = source.index("module Grande_Risco5 #(")
    header = source[start:source.index(");", start) + 2]
    fixture = (ROOT / "components/wrapper/core/fixtures/wishbone_standard_core.sv").read_text()
    body = fixture.split(");", 1)[1]
    for original, replacement in (("clk_i", "clk"), ("rst_ni", "rst_n"),
                                  ("wdata_o", "data_o"), ("rdata_i", "data_i")):
        body = body.replace(original, replacement)
    body, count = re.subn(r"^\s*assign sel_o = .*?;\n", "", body, flags=re.M)
    assert count == 1
    body = body.replace("endmodule", "assign jtag_data_o = 32'b0;\nendmodule")
    bench = (ROOT / "components/wrapper/core/fixtures/wishbone_direct_tb.sv").read_text()
    assert bench.count("core_sel != 4'h5") == 1
    bench = bench.replace("core_sel != 4'h5", "core_sel != 4'hf")
    bench = bench.replace("11BB33DD", "AABBCCDD").replace("11bb33dd", "aabbccdd")
    old_write = ("memory_word[7:0] = core_data_out[7:0];\n"
                 "          memory_word[23:16] = core_data_out[23:16];")
    assert bench.count(old_write) == 1
    bench = bench.replace(old_write, "memory_word = core_data_out;")
    substitute = tmp_path / "selected_protocol_core.sv"
    substitute.write_text(header + body)
    testbench = tmp_path / "tb.sv"
    testbench.write_text(bench)
    build = tmp_path / "obj"
    _run(("verilator", "--binary", "--timing", "-j", "1", "-Wno-fatal",
          "-DSIMULATION", "--top-module", "tb", "--Mdir", str(build),
          str(testbench), str(substitute), str(wrapper)), tmp_path, timeout=120)
    output = _run((str(build / "Vtb"),), tmp_path)
    assert output.count("WISHBONE_DIRECT_PROTOCOL_PASS requests=2 acks=2 memory=aabbccdd") == 1

    from core.hdl_process import validate_wrapper_simulation
    from core.transaction_oracle import parse_accepted_events

    image = tmp_path / "program.hex"
    words = _program_image(image)
    result = validate_wrapper_simulation(
        name, [str(path) for path in sources], includes, wrapper_path=wrapper,
        build_dir=tmp_path / "program-build", memory_file=image,
        simulation_cycles=4000, timeout=120, trace_all_transactions=True)
    assert result["status"] == "pass", result
    events, malformed = parse_accepted_events(result["stdout_tail"])
    assert malformed is None
    expected = [(False, address, words[address // 4]) for address in (0, 4, 8)]
    expected += [(False, 256, 5), (False, 12, words[3]), (True, 260, 5),
                 (False, 16, words[4]), (True, 60, 5)]
    assert [(event.we, event.addr, event.wdata if event.we else event.rdata)
            for event in events[:len(expected)]] == expected
    assert sum(event.we and event.addr == 60 and event.wdata == 5
               for event in events) == 1
