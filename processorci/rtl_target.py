"""Bounded direct-memory RTL probe for a reviewed VexRiscv basic case.

This profile exercises Controller's Memory module. It does not exercise the
Controller Interpreter or Communication UART, and cannot establish those
target facts for the general package catalog.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import time
from pathlib import Path
from typing import Mapping


PROFILE = "vexriscv-rv32i-basic-direct-memory-v1"
ROLES = ("core", "wrapper", "endpoint", "controller_memory", "image", "reference")
REVIEWED_PINS = {
    "core": "23a5b77354176ac1a0e55cb2062304566a8bcf617c07d48f6fb4d209ed5a21b5",
    "wrapper": "af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22",
    "endpoint": "345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5",
    "controller_memory": "b325180098f418901ecb7f2b851d7fc92b090786392dfd6e7a9f66b7531accbc",
    "image": "1728bb265474fd75d29061ef71f8f22573b7f624e1200f9d44cbc7024200d463",
    "reference": "9294ef4a2f92785dd933c51b99f2aabd0f8da54a2536349b46c708039eff4c9b",
}
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_WORD = re.compile(r"[0-9a-fA-F]{8}\Z")
_PASS = re.compile(r"^PROCESSORCI_BASIC_PASS addr=0000003c data=([0-9a-fA-F]{8}) cycle=(\d+)$", re.M)
_TB = r"""`timescale 1ns/1ps
module tb;
  logic clk = 0;
  always #5 clk = ~clk;
  logic rst_n = 0;
  wire core_cyc, core_stb, core_we, core_ack;
  wire [3:0] core_sel;
  wire [31:0] core_addr, core_wdata, core_rdata;
  wire data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack;
  wire [3:0] data_mem_sel;
  wire [31:0] data_mem_addr, data_mem_wdata, data_mem_rdata;
  integer cycles = 0;

  processorci_top dut (
    .clk_core(clk), .rst_n(rst_n),
    .core_sink_quiesced_i(!core_cyc && !core_ack),
    .data_mem_sink_quiesced_i(!data_mem_cyc && !data_mem_ack),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_wdata), .core_data_in(core_rdata), .core_ack(core_ack),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_wdata),
    .data_mem_data_in(data_mem_rdata), .data_mem_ack(data_mem_ack)
  );
  Memory #(.MEMORY_FILE("program.hex"), .MEMORY_SIZE(4096)) imem (
    .clk(clk), .cyc_i(core_cyc), .stb_i(core_stb), .we_i(core_we),
    .addr_i(core_addr), .sel_i(core_sel), .data_i(core_wdata),
    .data_o(core_rdata), .ack_o(core_ack)
  );
  Memory #(.MEMORY_FILE("program.hex"), .MEMORY_SIZE(4096)) dmem (
    .clk(clk), .cyc_i(data_mem_cyc), .stb_i(data_mem_stb), .we_i(data_mem_we),
    .addr_i(data_mem_addr), .sel_i(data_mem_sel), .data_i(data_mem_wdata),
    .data_o(data_mem_rdata), .ack_o(data_mem_ack)
  );
  initial begin
    repeat (5) @(negedge clk);
    rst_n = 1;
  end
  always @(posedge clk) if (rst_n) begin
    cycles++;
    if (data_mem_cyc && data_mem_stb && data_mem_we && data_mem_ack &&
        data_mem_addr == 32'h0000_003c) begin
      if (data_mem_wdata !== 32'd5 || data_mem_sel !== 4'hf)
        $fatal(1, "BAD_STATUS data=%h sel=%h", data_mem_wdata, data_mem_sel);
      $display("PROCESSORCI_BASIC_PASS addr=%h data=%h cycle=%0d",
               data_mem_addr, data_mem_wdata, cycles);
      $finish;
    end
    if (cycles >= 2000) $fatal(1, "PROCESSORCI_BASIC_TIMEOUT");
  end
endmodule
"""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _regular_pinned(path: Path, expected: str) -> bytes:
    if not _SHA.fullmatch(expected):
        raise ValueError("source pin must be SHA-256")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"source is not a regular file: {path}")
    data = path.read_bytes()
    if _sha(data) != expected:
        raise ValueError(f"source pin changed: {path}")
    return data


def vex_basic_applicability(*, wrapper_profile: str | None, case_id: str) -> bool:
    """Only the fixed Vex direct Wishbone route and selected basic case apply."""
    return wrapper_profile == "vexriscv-wishbone-dual" and case_id == "RV32I/basic/000-addi"


def _profile(image_sha256: str) -> dict:
    if image_sha256 != REVIEWED_PINS["image"]:
        raise ValueError("direct target needs the reviewed package image")
    return {
        "schema_version": 1, "target_type": "controller_memory_direct_monitor",
        "case_id": "RV32I/basic/000-addi", "image_sha256": image_sha256,
        "catalog_origin": 0, "load_base": 0x80000000,
        "instruction_memory_bytes": 4096, "data_memory_bytes": 4096,
        "address_decode": "low_12_bits", "clock_period_ns": 10,
        "cycle_limit": 2000, "run_timeout_seconds": 30,
        "controller_interpreter_exercised": False,
        "communication_exercised": False,
    }


def materialize_vex_basic_harness(*, output_root: Path, image_sha256: str) -> dict:
    """Write the fixed source-backed direct target before case preflight."""
    profile = _profile(image_sha256)
    root = Path(output_root).absolute()
    root.mkdir(parents=True, exist_ok=False)
    (root / "tb.sv").write_text(_TB)
    (root / "profile.json").write_text(json.dumps(profile, indent=2) + "\n")
    return profile


def vex_basic_fact_claims(
    *, harness_root: Path, core_sha256: str, controller_memory_sha256: str,
) -> tuple:
    """Attribute direct target capabilities before a simulator run.

    Pass these claims to ``build_target_fact_receipt`` with `VexRiscv.v` as a
    checked core source and `tb.sv`/`profile.json` as execution artifacts.
    A later runtime pass verifies that this planned target actually works.
    """
    from processorci.target_facts import EvidenceRef, TargetFactClaim

    if (core_sha256 != REVIEWED_PINS["core"]
            or controller_memory_sha256 != REVIEWED_PINS["controller_memory"]):
        raise ValueError("direct target source pins differ from reviewed profile")

    root = Path(harness_root).resolve(strict=True)
    tb, profile_path = root / "tb.sv", root / "profile.json"
    if tb.is_symlink() or profile_path.is_symlink() or not tb.is_file() or not profile_path.is_file():
        raise ValueError("direct target harness is unavailable")
    if tb.read_bytes() != _TB.encode():
        raise ValueError("direct target testbench changed")
    profile = json.loads(profile_path.read_bytes())
    if profile != _profile(profile.get("image_sha256", "")):
        raise ValueError("direct target profile changed")
    def source_ref(component, path, sha, locator):
        return EvidenceRef(component, path, sha, locator)

    core = source_ref("core_source", "VexRiscv.v", core_sha256,
                      "IBusCachedPlugin_fetchPc_pcReg <= 32'h80000000;")
    memory = lambda locator: source_ref("controller", "rtl/memory.sv",
                                        controller_memory_sha256, locator)
    bench = lambda locator: source_ref("execution_artifact", str(tb),
                                       _sha(tb.read_bytes()), locator)
    descriptor = lambda locator: source_ref("execution_artifact", str(profile_path),
                                            _sha(profile_path.read_bytes()), locator)

    def claim(name, value, *evidence):
        return TargetFactClaim(name, "verified", value, evidence)

    return (
        claim("reset_pc", 0x80000000, core),
        claim("reset_sequence", {"type": "active_low", "hold_falling_edges": 5},
              bench("repeat (5) @(negedge clk);"), bench("rst_n = 1;")),
        claim("memory_map", [{"start": 0x80000000, "end": 0x80001000,
                              "role": "instruction"},
                             {"start": 0, "end": 4096, "role": "data"}],
              memory("addr_i[BIT_INDEX:2]"), bench(".MEMORY_SIZE(4096)) imem"),
              bench(".MEMORY_SIZE(4096)) dmem")),
        claim("memory_size", {"instruction": 4096, "data": 4096},
              bench(".MEMORY_SIZE(4096)) imem"), bench(".MEMORY_SIZE(4096)) dmem")),
        claim("image_loading", {"type": "flat_word_image", "relocations": [{
              "case_id": "RV32I/basic/000-addi", "memory_sha256": profile["image_sha256"],
              "catalog_origin": 0, "load_base": 0x80000000}]},
              memory('$readmemh(MEMORY_FILE, memory);'),
              bench('.MEMORY_FILE("program.hex")'),
              descriptor('"catalog_origin": 0')),
        claim("clocks", {"period_ns": 10}, bench("always #5 clk = ~clk;")),
        claim("cycle_limit", 2000, bench("if (cycles >= 2000)")),
        claim("wall_timeout", 30, descriptor('"run_timeout_seconds": 30')),
        claim("completion_observer", {"type": "wishbone_write", "address": 60,
              "expected_value": 5}, bench("data_mem_addr == 32'h0000_003c"),
              bench("data_mem_wdata !== 32'd5")),
        claim("host_transport", {"type": "simulation_direct_preload",
              "communication_used": False}, bench("processorci_top dut"),
              descriptor('"communication_exercised": false')),
    )


def preflight_vex_basic(*, files: Mapping[str, Path], pins: Mapping[str, str]) -> dict[str, bytes]:
    """Verify all six reviewed inputs before creating a simulator workspace."""
    if set(files) != set(ROLES) or dict(pins) != REVIEWED_PINS:
        raise ValueError("Vex basic profile needs exactly six pinned inputs")
    inputs = {role: _regular_pinned(Path(files[role]), pins[role]) for role in ROLES}
    if Path(files["image"]).name != "000-addi.hex":
        raise ValueError("this profile admits only the committed 000-addi image")
    words = inputs["image"].decode("ascii").splitlines()
    if not words or len(words) > 1024 or any(not _WORD.fullmatch(word) for word in words):
        raise ValueError("basic image is not a bounded word-hex file")
    reference = inputs["reference"].decode("ascii").strip()
    if not _WORD.fullmatch(reference) or int(reference, 16) != 5:
        raise ValueError("this profile admits only the reviewed addi result")
    return inputs


def _command(argv: list[str], *, cwd: Path, timeout: int, name: str) -> dict:
    start = time.monotonic()
    try:
        process = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
            return_code = process.returncode
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            return_code = None
    except OSError as exc:
        stdout, stderr, return_code = b"", str(exc).encode(), None
    stdout_path, stderr_path = cwd / f"{name}.stdout.log", cwd / f"{name}.stderr.log"
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)
    return {"argv": argv, "return_code": return_code,
            "elapsed_seconds": round(time.monotonic() - start, 3),
            "stdout_path": str(stdout_path), "stderr_path": str(stderr_path),
            "stdout_sha256": _sha(stdout), "stderr_sha256": _sha(stderr)}


def probe_vex_basic_target(
    *, files: Mapping[str, Path], pins: Mapping[str, str],
    wrapper_profile: str, case_id: str, output_root: Path,
    compile_timeout: int = 180, run_timeout: int = 30,
) -> dict:
    """Run exactly one pinned RV32I basic image with a direct Memory sink.

    The pass attests a write of the reference value to address 0x3c. The
    package's catalog origin zero is relocated to VexRiscv's source-pinned
    0x80000000 reset base by Memory's low-address indexing.
    """
    if not vex_basic_applicability(wrapper_profile=wrapper_profile, case_id=case_id):
        raise ValueError("direct Vex basic target does not apply")
    inputs = preflight_vex_basic(files=files, pins=pins)
    if compile_timeout <= 0 or run_timeout <= 0:
        raise ValueError("simulator timeouts must be positive")
    if shutil.which("verilator") is None:
        raise ValueError("Verilator is unavailable")
    memory = next((int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                   if line.startswith("MemAvailable:")), 0)
    root = Path(output_root).absolute()
    if memory < 12 * 1024 * 1024 or shutil.disk_usage(root.parent).free < 4 * 1024**3:
        raise ValueError("simulator memory or scratch threshold is unavailable")
    root.mkdir(parents=True, exist_ok=False)
    names = {"core": "core.v", "wrapper": "wrapper.sv", "endpoint": "endpoint.sv",
             "controller_memory": "controller_memory.sv", "image": "program.hex",
             "reference": "reference.hex"}
    for role, data in inputs.items():
        (root / names[role]).write_bytes(data)
    (root / "tb.sv").write_text(_TB)
    compile_argv = ["verilator", "--binary", "--timing", "-j", "1", "-Wno-fatal",
                    "--top-module", "tb", "--Mdir", str(root / "obj"),
                    "tb.sv", "wrapper.sv", "endpoint.sv", "core.v",
                    "controller_memory.sv"]
    compiled = _command(compile_argv, cwd=root, timeout=compile_timeout, name="compile")
    ran = None
    status = "compile_failed"
    if compiled["return_code"] == 0:
        ran = _command([str(root / "obj/Vtb")], cwd=root, timeout=run_timeout, name="run")
        markers = list(_PASS.finditer((root / "run.stdout.log").read_text(errors="replace")))
        status = ("passed" if ran["return_code"] == 0 and len(markers) == 1
                  and int(markers[0].group(1), 16) == 5
                  and 0 < int(markers[0].group(2)) < 2000 else "run_failed")
        ran["pass_cycle"] = int(markers[0].group(2)) if len(markers) == 1 else None
    report = {"schema_version": 1, "profile": PROFILE, "status": status,
              "target_type": "controller_memory_direct_monitor",
              "pins": dict(sorted(pins.items())), "case_id": case_id,
              "limits": {"compile_timeout_seconds": compile_timeout,
                         "run_timeout_seconds": run_timeout, "cycle_limit": 2000},
              "relocation_attestation": {"case_id": case_id,
                 "memory_sha256": pins["image"], "catalog_origin": 0,
                 "load_base": 0x80000000, "completion_write_address": 60,
                 "completion_write_value": 5 if status == "passed" else None},
              "controller_interpreter_exercised": False,
              "communication_exercised": False,
              "testbench_sha256": _sha(_TB.encode()),
              "compile": compiled, "run": ran}
    (root / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report
