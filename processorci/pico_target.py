"""One exact PicoRV32 Controller/UART execution target for a committed basic case.

The profile is deliberately finite. It runs only the source-pinned RV32I
``000-addi`` package through a fully qualified generated Wrapper, Controller
memory, and Communication UART. Other cores and packages need their own
reviewed target profile.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
from typing import Any

from processorci.adapters.tests import DirectedCase
from processorci.adapters.wrapper import WrapperHandoff
from processorci.repository import canonical_repository_url
from processorci.test_profiles import TestISAProfile


CORE_REVISION = "ef203c2b0a3fb793280f5114941416c425c5b461"
CORE_SHA256 = "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622"
WRAPPER_CANDIDATE_SHA256 = "ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7"
WRAPPER_REVISIONS = frozenset({
    "418d772d13147cdb8ac28eb300db12a8a8dfcbeb",
    "f25f4c46b315caba33afc8d761f1b509ed696d22",
    "2617fb97348a8b434e15240426c6bc44f5011db5",
})
CONTROLLER_REVISION = "e9a53aa55e4d00678d40b27f58345426510bf967"
COMMUNICATION_REVISION = "ba3f163a9d1c30888f2fa508c44b3cf3b6b234fd"
TESTS_REVISION = "e03aa577e36dfb1b441f32a608553561eeff8e84"
UART_REVISION = "5fd2db850a41b65aa34f3a31c663fc8704c7abd8"
TEST_CASE_ID = "RV32I/basic/000-addi"
TEST_IMAGE_SHA256 = "1728bb265474fd75d29061ef71f8f22573b7f624e1200f9d44cbc7024200d463"
TEST_REFERENCE_SHA256 = "9294ef4a2f92785dd933c51b99f2aabd0f8da54a2536349b46c708039eff4c9b"
TEST_SOURCE_SHA256 = "1bf78f16ca177b7b158b04778c8db205e8ae288d0cd88b7199a611abbd1d4436"
CONFIG_SHA256 = "1f2103078db821976b51b1920b1222e2da6b37143d31e71061f2c48cc6cb63de"
PICO_REPOSITORY = "https://github.com/yosyshq/picorv32.git"
_INPUT_SHA256 = {
    "controller/rtl/controller.sv": "2d96d6a520ccc30e28cad458555a1142a37171b761d687c76696b7bfeadccb88",
    "controller/rtl/interpreter.sv": "c35fc2d5e8cf4dbf9f08dbf7631ec640ef6740501b9761398d0ab11372729d21",
    "controller/rtl/memory.sv": "b325180098f418901ecb7f2b851d7fc92b090786392dfd6e7a9f66b7531accbc",
    "controller/rtl/clk_divider.sv": "80692e0860abb62fd8b82b3995df9e62aac2033952272e8bf23646fc78e0f695",
    "controller/rtl/timer.sv": "6f40841689a532ebdce406d7ac4d60cf6eee2329148e8e0e3ab94c3c96cef5e6",
    "controller/rtl/fifo.sv": "f6419e6980b96dc0be22ab5f77fb6b04ff04f82fa6469a04f5c626d517ddad9d",
    "communication/protocol/hardware/modules/uart.sv": "68d5bcd8d926b1d3bf24f7ca19aa2aa2669899928c0af179faf203c368645f39",
    "controller/modules/UART/rtl/uart_rx.v": "0295dbde45729965fe0101b6be5299898d901ebe0d4d65a35952a49a2311b85e",
    "controller/modules/UART/rtl/uart_tx.v": "89801628609fd73cbb6e3eab0fe0e229c31545cfa66f5e361668f6e4ccc1162e",
}
HEADER = """`define CLOCK_FREQ 1000000
`define BIT_RATE 100000
`define PAYLOAD_BITS 8
`define BUFFER_SIZE 8
`define PULSE_CONTROL_BITS 24
`define BUS_WIDTH 32
`define WORD_SIZE_BY 4
`define ID 32'h1
`define RESET_CLK_CYCLES 20
`define MEMORY_FILE "program.hex"
`define MEMORY_SIZE 4096
"""
TB_SOURCE = r"""
`timescale 1ns/1ps
module tb;
  logic clk = 0;
  always #500 clk = ~clk;
  logic rst_n = 0, rx = 1;
  wire tx, intr, miso;
  processorci_top ptop (
    .sys_clk(clk), .rst_n(rst_n), .rx(rx), .tx(tx),
    .sck(1'b0), .cs(1'b1), .mosi(1'b0), .miso(miso),
    .rw(1'b0), .intr(intr)
  );

  byte received [0:15];
  int received_count = 0;
  always begin
    byte value;
    @(negedge tx);
    #16500;
    for (int bit_index = 0; bit_index < 8; bit_index++) begin
      value[bit_index] = tx;
      #11000;
    end
    if (received_count < 16) received[received_count] = value;
    received_count++;
    $display("UART_RX byte=%02h count=%0d", value, received_count);
  end

  task automatic send_byte(input logic [7:0] value);
    @(negedge clk); rx = 0;
    #11000;
    for (int bit_index = 0; bit_index < 8; bit_index++) begin
      rx = value[bit_index]; #11000;
    end
    rx = 1; #22000;
  endtask

  task automatic send_command(input logic [7:0] op, input logic [23:0] imm);
    logic [31:0] payload;
    payload = {imm, op};
    send_byte(payload[31:24]); send_byte(payload[23:16]);
    send_byte(payload[15:8]); send_byte(payload[7:0]);
    repeat (50) @(negedge clk);
    $display("COMMAND_SENT op=%h imm=%h", op, imm);
  endtask

  int cycles = 0, reads = 0, writes = 0;
  bit first_fetch = 0;
  always @(posedge clk) if (rst_n) begin
    cycles <= cycles + 1;
    if (ptop.u_Controller.Uart.uart_rx_valid)
      $display("UART_HW_RX byte=%02h", ptop.u_Controller.Uart.uart_rx_data);
    if (ptop.u_Controller.communication_read_response)
      $display("UART_HW_WORD value=%08h", ptop.u_Controller.communication_read_data);
    if (ptop.core_cyc && ptop.core_stb && ptop.core_ack) begin
      if (ptop.core_we) begin
        writes <= writes + 1;
        $display("CORE_WRITE addr=%h data=%h sel=%h", ptop.core_addr,
                 ptop.core_data_out, ptop.core_sel);
      end else begin
        reads <= reads + 1;
        if (!first_fetch) begin
          if (ptop.core_addr !== 32'h00000000 || ptop.core_data_in !== 32'h00500593)
            $fatal(1, "first fetch differs from committed package");
          first_fetch <= 1;
          $display("FIRST_FETCH addr=%h word=%h", ptop.core_addr, ptop.core_data_in);
        end
      end
    end
  end

  initial begin
    logic [31:0] completion_word;
    repeat (8) @(negedge clk);
    rst_n = 1;
    send_command(8'h44, 24'h00000f); // Controller stop at byte address 60.
    send_command(8'h54, 24'd3000);
    send_command(8'h75, 24'd0);
    wait (received_count >= 8);
    if ({received[0],received[1],received[2],received[3]} !== 32'h6c75636b)
      $fatal(1, "Controller completion magic differs");
    completion_word = {received[4],received[5],received[6],received[7]};
    if (!completion_word[0] || (completion_word >> 1) == 0 ||
        (completion_word >> 1) >= 3000 || writes != 1 || reads == 0)
      $fatal(1, "Controller did not observe one program completion");
    send_command(8'h4c, 24'h00000f); // Read memory word at byte address 60.
    wait (received_count >= 12);
    if ({received[8],received[9],received[10],received[11]} !== 32'h00000005)
      $fatal(1, "Controller serial readback differs from package reference");
    if (ptop.u_Controller.Core_Memory.memory[15] !== 32'd5)
      $fatal(1, "Controller memory differs from package reference");
    $display("PICO_CONTROLLER_DIRECTED_PASS reads=%0d writes=%0d cycles=%0d completion=%h", reads, writes, cycles, completion_word);
    $finish;
  end
  initial begin
    #20000000;
    $fatal(1, "target timeout, UART bytes=%0d, reads=%0d, writes=%0d", received_count, reads, writes);
  end
endmodule
"""


def _sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"target input is missing or unsafe: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _revision(root: Path) -> str:
    proc = subprocess.run(("git", "-C", str(root), "rev-parse", "HEAD"),
                          capture_output=True, text=True, check=False, timeout=10)
    if proc.returncode or not re.fullmatch(r"[0-9a-f]{40}", proc.stdout.strip()):
        raise ValueError(f"target component has no exact Git revision: {root}")
    return proc.stdout.strip()


def _rv32i_source_assumption(source: str, candidate: str) -> None:
    """Check the finite pilot parameters without claiming a checked ISA."""
    defaults = {
        "COMPRESSED_ISA": "0", "ENABLE_PCPI": "0", "ENABLE_MUL": "0",
        "ENABLE_FAST_MUL": "0", "ENABLE_DIV": "0", "PROGADDR_RESET": "32'h 0000_0000",
    }
    overrides = {
        "COMPRESSED_ISA": "0", "ENABLE_PCPI": "0", "ENABLE_MUL": "0",
        "ENABLE_FAST_MUL": "0", "ENABLE_DIV": "0", "PROGADDR_RESET": "0",
    }
    for name, value in defaults.items():
        pattern = rf"parameter\s+\[[^\]]+\]\s+{name}\s*=\s*{re.escape(value)}\s*,"
        if not re.search(pattern, source):
            raise ValueError(f"Pico source no longer has the reviewed {name} default")
    for name, value in overrides.items():
        pattern = rf"\.{name}\({re.escape(value)}\)"
        if len(re.findall(pattern, candidate)) != 1:
            raise ValueError(f"Pico generated Wrapper has no unique {name} override")
    if len(re.findall(r"picorv32_wb\s*#\s*\(", candidate)) != 1:
        raise ValueError("Pico generated Wrapper has no unique selected core instance")


def select_pico_rv32i_pilot(
    *, repository_url: str, source_revision: str, config_sha256: str,
    source_root: Path, handoff: WrapperHandoff,
) -> TestISAProfile | None:
    """Select a source-backed RV32I assumption for the exact qualified URL job."""
    canonical, _ = canonical_repository_url(repository_url)
    if canonical != PICO_REPOSITORY or source_revision != CORE_REVISION:
        return None
    if not re.fullmatch(r"[0-9a-f]{64}", config_sha256):
        raise ValueError("Pico pilot config digest is invalid")
    source_root = Path(source_root).resolve(strict=True)
    if _revision(source_root) != CORE_REVISION:
        raise ValueError("Pico pilot source revision differs")
    source = source_root / "picorv32.v"
    if _sha(source) != CORE_SHA256:
        raise ValueError("Pico pilot source bytes differ")
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or handoff.source_revision != CORE_REVISION
            or handoff.config_sha256 != config_sha256
            or handoff.component_revision not in WRAPPER_REVISIONS
            or handoff.candidate_sha256 != WRAPPER_CANDIDATE_SHA256
            or not handoff.candidate_artifact):
        raise ValueError("Pico pilot requires the exact fully qualified Wrapper")
    candidate = Path(handoff.candidate_artifact)
    if _sha(candidate) != WRAPPER_CANDIDATE_SHA256:
        raise ValueError("Pico pilot Wrapper bytes differ")
    _rv32i_source_assumption(source.read_text(), candidate.read_text())
    basis = ("Pinned picorv32_wb source and fully qualified generated Wrapper "
             "select uncompressed 32-bit base execution with PCPI, multiply, "
             "and divide disabled; Wrapper-checked config SHA-256 "
             f"{config_sha256}; rv32i is a pilot assumption, not checked ISA")
    profile_key = json.dumps({"repository": PICO_REPOSITORY,
                              "source_revision": CORE_REVISION,
                              "source_sha256": CORE_SHA256,
                              "config_sha256": config_sha256,
                              "wrapper_sha256": WRAPPER_CANDIDATE_SHA256,
                              "march": "rv32i"}, sort_keys=True).encode()
    return TestISAProfile(
        march="rv32i", provenance="source_backed_assumption",
        catalog_sha256=hashlib.sha256(profile_key).hexdigest(),
        evidence_path="picorv32.v", evidence_sha256=CORE_SHA256, basis=basis,
    )


def _run(argv: tuple[str, ...], *, cwd: Path, timeout: int,
         stdout_path: Path, stderr_path: Path) -> int | None:
    try:
        process = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True)
    except OSError as exc:
        stdout_path.write_bytes(b"")
        stderr_path.write_text(str(exc) + "\n")
        return None
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        stderr += b"\nProcessorCI target process timed out.\n"
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)
    return process.returncode if b"ProcessorCI target process timed out." not in stderr else None


@dataclass(frozen=True)
class PicoTargetResult:
    status: str
    reason: str
    source_revision: str
    config_sha256: str
    wrapper_revision: str
    wrapper_candidate_sha256: str
    controller_revision: str
    communication_revision: str
    tests_revision: str
    case_id: str
    source_hashes: dict[str, str]
    artifact_hashes: dict[str, str]
    compile_argv: tuple[str, ...]
    compile_return_code: int | None
    run_argv: tuple[str, ...]
    run_return_code: int | None
    compile_stdout_path: str
    compile_stderr_path: str
    run_stdout_path: str
    run_stderr_path: str
    completion_word: int | None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def pico_basic_runtime_fact_claims(
    *, result: PicoTargetResult, output_root: Path, source_root: Path,
    communication_root: Path,
) -> tuple:
    """Return attributed facts from one passed serial run and its pinned inputs.

    Pass `output_root` as `evidence_root` and the generated input/log paths as
    `evidence_paths` when constructing a TargetFactReceipt.
    """
    from processorci.target_facts import EvidenceRef, TargetFactClaim

    if (result.status != "passed" or result.source_revision != CORE_REVISION
            or result.wrapper_candidate_sha256 != WRAPPER_CANDIDATE_SHA256
            or result.completion_word is None or result.completion_word & 1 != 1):
        raise ValueError("Pico target facts need a passed exact serial run")
    root = Path(output_root).resolve(strict=True)
    source = Path(source_root).resolve(strict=True) / "picorv32.v"
    communication = Path(communication_root).resolve(strict=True) / "core/serial.py"
    if _sha(source) != CORE_SHA256 or _revision(source.parent) != CORE_REVISION:
        raise ValueError("Pico target fact source differs")
    if _revision(communication.parents[1]) != COMMUNICATION_REVISION:
        raise ValueError("Pico target fact Communication differs")
    checked = {
        "tb.sv": TB_SOURCE.encode(),
        "processor_ci_defines.vh": HEADER.encode(),
        "program.hex": None,
        "wrapper.sv": None,
        "run.stdout.log": None,
        "target_profile.json": None,
    }
    for name, expected in checked.items():
        path = root / name
        if expected is not None and path.read_bytes() != expected:
            raise ValueError(f"Pico target evidence changed: {name}")
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Pico target evidence is unavailable: {name}")
    if (_sha(root / "program.hex") != TEST_IMAGE_SHA256
            or _sha(root / "wrapper.sv") != WRAPPER_CANDIDATE_SHA256):
        raise ValueError("Pico target image or Wrapper copy changed")
    profile = json.loads((root / "target_profile.json").read_text())
    if profile != _target_profile(result.config_sha256):
        raise ValueError("Pico target profile changed")
    log = (root / "run.stdout.log").read_text()
    if ("PICO_CONTROLLER_DIRECTED_PASS" not in log
            or "FIRST_FETCH addr=00000000 word=00500593" not in log
            or "CORE_WRITE addr=0000003c data=00000005 sel=f" not in log
            or not all(f"UART_RX byte={value:02x} count={index}" in log
                       for index, value in enumerate((0x6c, 0x75, 0x63, 0x6b,
                                                      0, 0, 0, 0x45, 0, 0, 0, 5), 1))):
        raise ValueError("Pico target serial or directed run evidence differs")
    def art(name: str, locator: str) -> EvidenceRef:
        path = root / name
        return EvidenceRef("execution_artifact", str(path), _sha(path), locator)
    def claim(name: str, value: Any, *refs: EvidenceRef) -> TargetFactClaim:
        return TargetFactClaim(name, "verified", value, refs)
    core = EvidenceRef("core_source", "picorv32.v", CORE_SHA256,
                       "parameter [31:0] PROGADDR_RESET = 32'h 0000_0000,")
    serial = EvidenceRef("communication", "core/serial.py", _sha(communication),
                         "return self.read_data(8)")
    return (
        claim("reset_pc", 0, core, art("wrapper.sv", ".PROGADDR_RESET(0)"),
              art("run.stdout.log", "FIRST_FETCH addr=00000000 word=00500593")),
        claim("reset_sequence", {"type": "active_low", "hold_falling_edges": 8,
                                 "controller_reset_cycles": 20},
              art("tb.sv", "repeat (8) @(negedge clk);"),
              art("tb.sv", "rst_n = 1;"),
              art("processor_ci_defines.vh", "RESET_CLK_CYCLES 20")),
        claim("memory_map", [{"start": 0, "end": 4096, "role": "unified"}],
              art("processor_ci_defines.vh", "MEMORY_SIZE 4096"),
              art("run.stdout.log", "CORE_WRITE addr=0000003c data=00000005 sel=f")),
        claim("memory_size", 4096,
              art("processor_ci_defines.vh", "MEMORY_SIZE 4096")),
        claim("image_loading", {"type": "flat_word_image", "load_base": 0,
                                 "cases": [{"case_id": TEST_CASE_ID,
                                            "memory_sha256": TEST_IMAGE_SHA256}]},
              art("processor_ci_defines.vh", 'MEMORY_FILE "program.hex"'),
              art("run.stdout.log", "FIRST_FETCH addr=00000000 word=00500593")),
        claim("clocks", {"sys_period_ns": 1000, "uart_bit_clocks": 11},
              art("tb.sv", "always #500 clk = ~clk;"),
              art("tb.sv", "#11000;")),
        claim("cycle_limit", 3000, art("tb.sv", "send_command(8'h54, 24'd3000);"),
              art("run.stdout.log", "completion=00000045")),
        claim("wall_timeout", 40,
              art("target_profile.json", '"run_timeout_seconds": 40')),
        claim("completion_observer", {"type": "controller_until_end_uart",
                                      "address": 60, "expected_value": 5},
              art("tb.sv", "send_command(8'h44, 24'h00000f);"),
              art("run.stdout.log", "UART_RX byte=6c count=1"),
              art("run.stdout.log", "UART_RX byte=05 count=12")),
        claim("host_transport", {"type": "uart", "controller": True,
                                  "communication_protocol": True,
                                  "communication_used": True},
              serial, art("tb.sv", "send_command(8'h75, 24'd0);"),
              art("run.stdout.log", "UART_RX byte=6c count=1")),
    )


def _target_profile(config_sha256: str) -> dict[str, Any]:
    return {"case_id": TEST_CASE_ID, "source_revision": CORE_REVISION,
            "source_sha256": CORE_SHA256, "config_sha256": config_sha256,
            "wrapper_candidate_sha256": WRAPPER_CANDIDATE_SHA256,
            "run_timeout_seconds": 40, "simulation_timeout_ns": 20000000,
            "expected_reference_value": 5}


def materialize_pico_basic_harness(
    *, output_root: Path, handoff: WrapperHandoff, case: DirectedCase,
    tests_root: Path,
) -> dict[str, Any]:
    """Materialize a finite source-pinned serial harness before preflight."""
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or handoff.source_revision != CORE_REVISION
            or handoff.component_revision not in WRAPPER_REVISIONS
            or handoff.candidate_sha256 != WRAPPER_CANDIDATE_SHA256
            or not handoff.candidate_artifact
            or not re.fullmatch(r"[0-9a-f]{64}", handoff.config_sha256)):
        raise ValueError("Pico harness requires the exact qualified Wrapper")
    if (case.case_id != TEST_CASE_ID or case.breakpoint != 60
            or case.memory_sha256 != TEST_IMAGE_SHA256
            or case.reference_sha256 != TEST_REFERENCE_SHA256
            or case.source_sha256 != TEST_SOURCE_SHA256):
        raise ValueError("Pico harness needs the unchanged basic package")
    candidate = Path(handoff.candidate_artifact)
    image = Path(tests_root) / case.memory_path
    if _sha(candidate) != WRAPPER_CANDIDATE_SHA256 or _sha(image) != TEST_IMAGE_SHA256:
        raise ValueError("Pico harness selected source bytes differ")
    root = Path(output_root).absolute()
    root.mkdir(parents=True, exist_ok=False)
    (root / "tb.sv").write_text(TB_SOURCE)
    (root / "processor_ci_defines.vh").write_text(HEADER)
    (root / "program.hex").write_bytes(image.read_bytes())
    (root / "wrapper.sv").write_bytes(candidate.read_bytes())
    profile = _target_profile(handoff.config_sha256)
    (root / "target_profile.json").write_text(json.dumps(profile, indent=2,
                                                       sort_keys=True) + "\n")
    return profile


def pico_basic_fact_claims(*, harness_root: Path, core_sha256: str,
                           communication_serial_sha256: str) -> tuple:
    """Attribute the ten planned target facts before the bounded runtime run."""
    from processorci.target_facts import EvidenceRef, TargetFactClaim

    if core_sha256 != CORE_SHA256:
        raise ValueError("Pico planned target core pin differs")
    root = Path(harness_root).resolve(strict=True)
    expected = {"tb.sv": TB_SOURCE.encode(),
                "processor_ci_defines.vh": HEADER.encode()}
    for name, data in expected.items():
        path = root / name
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError(f"Pico planned target artifact changed: {name}")
    if (_sha(root / "program.hex") != TEST_IMAGE_SHA256
            or _sha(root / "wrapper.sv") != WRAPPER_CANDIDATE_SHA256):
        raise ValueError("Pico planned target image or Wrapper changed")
    profile = json.loads((root / "target_profile.json").read_text())
    if profile != _target_profile(profile.get("config_sha256", "")):
        raise ValueError("Pico planned target profile changed")
    def art(name: str, excerpt: str) -> EvidenceRef:
        path = root / name
        return EvidenceRef("execution_artifact", str(path), _sha(path), excerpt)
    def claim(name: str, value: Any, *refs: EvidenceRef) -> TargetFactClaim:
        return TargetFactClaim(name, "verified", value, refs)
    core = EvidenceRef("core_source", "picorv32.v", CORE_SHA256,
                       "parameter [31:0] PROGADDR_RESET = 32'h 0000_0000,")
    serial = EvidenceRef("communication", "core/serial.py",
                         communication_serial_sha256, "return self.read_data(8)")
    bench = lambda excerpt: art("tb.sv", excerpt)
    header = lambda excerpt: art("processor_ci_defines.vh", excerpt)
    return (
        claim("reset_pc", 0, core, art("wrapper.sv", ".PROGADDR_RESET(0)"),
              bench("FIRST_FETCH addr=%h word=%h")),
        claim("reset_sequence", {"type": "active_low", "hold_falling_edges": 8,
                                 "controller_reset_cycles": 20},
              bench("repeat (8) @(negedge clk);"), bench("rst_n = 1;"),
              header("RESET_CLK_CYCLES 20")),
        claim("memory_map", [{"start": 0, "end": 4096, "role": "unified"}],
              header("MEMORY_SIZE 4096"), bench("send_command(8'h4c, 24'h00000f);")),
        claim("memory_size", 4096, header("MEMORY_SIZE 4096")),
        claim("image_loading", {"type": "flat_word_image", "load_base": 0,
                                 "cases": [{"case_id": TEST_CASE_ID,
                                            "memory_sha256": TEST_IMAGE_SHA256}]},
              header('MEMORY_FILE "program.hex"'), bench("00000000")),
        claim("clocks", {"sys_period_ns": 1000, "uart_bit_clocks": 11},
              bench("always #500 clk = ~clk;"), bench("#11000;")),
        claim("cycle_limit", 3000, bench("send_command(8'h54, 24'd3000);")),
        claim("wall_timeout", 40,
              art("target_profile.json", '"run_timeout_seconds": 40')),
        claim("completion_observer", {"type": "controller_until_end_uart",
                                      "address": 60, "expected_value": 5},
              bench("send_command(8'h44, 24'h00000f);"),
              bench("completion_word = {received[4],received[5],received[6],received[7]};"),
              bench("received[11]} !== 32'h00000005")),
        claim("host_transport", {"type": "uart", "controller": True,
                                  "communication_protocol": True,
                                  "communication_used": True},
              serial, bench("send_command(8'h75, 24'd0);"),
              bench("UART_RX byte=%02h count=%0d")),
    )


def run_pico_controller_basic(
    *, handoff: WrapperHandoff, case: DirectedCase, source_root: Path,
    controller_root: Path, communication_root: Path, tests_root: Path,
    output_root: Path,
) -> PicoTargetResult:
    """Run one unchanged directed package through serial Controller transport.

    The caller must provide a qualified Wrapper handoff from the same URL job.
    Unsupported input revisions fail before any build. All compiler and DUT
    effects live below an exclusive output directory.
    """
    source_root = Path(source_root).resolve(strict=True)
    controller_root = Path(controller_root).resolve(strict=True)
    communication_root = Path(communication_root).resolve(strict=True)
    tests_root = Path(tests_root).resolve(strict=True)
    output_root = Path(output_root).absolute()
    revisions = {
        "source": _revision(source_root), "controller": _revision(controller_root),
        "communication": _revision(communication_root), "tests": _revision(tests_root),
        "uart": _revision(controller_root / "modules/UART"),
    }
    expected = {
        "source": CORE_REVISION, "controller": CONTROLLER_REVISION,
        "communication": COMMUNICATION_REVISION, "tests": TESTS_REVISION,
        "uart": UART_REVISION,
    }
    if revisions != expected:
        raise ValueError("selected Pico target source or component revision differs")
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or handoff.source_revision != CORE_REVISION
            or handoff.component_revision not in WRAPPER_REVISIONS
            or handoff.candidate_sha256 != WRAPPER_CANDIDATE_SHA256
            or not handoff.candidate_artifact
            or not re.fullmatch(r"[0-9a-f]{64}", handoff.config_sha256)):
        raise ValueError("Pico target requires the exact fully qualified Wrapper handoff")
    candidate = Path(handoff.candidate_artifact)
    source = source_root / "picorv32.v"
    if _sha(source) != CORE_SHA256 or _sha(candidate) != WRAPPER_CANDIDATE_SHA256:
        raise ValueError("Pico source or Wrapper candidate bytes differ")
    if (case.case_id != TEST_CASE_ID or case.breakpoint != 60
            or case.memory_sha256 != TEST_IMAGE_SHA256
            or case.reference_sha256 != TEST_REFERENCE_SHA256
            or case.source_sha256 != TEST_SOURCE_SHA256):
        raise ValueError("selected directed case differs from target profile")
    test_paths = (tests_root / case.memory_path, tests_root / case.reference_path,
                  tests_root / case.source_path)
    if tuple(_sha(path) for path in test_paths) != (
            TEST_IMAGE_SHA256, TEST_REFERENCE_SHA256, TEST_SOURCE_SHA256):
        raise ValueError("directed package bytes changed")
    if test_paths[1].read_text().strip().lower() != "00000005":
        raise ValueError("directed reference value differs")
    pins = {"source/picorv32.v": CORE_SHA256,
            "wrapper_candidate": WRAPPER_CANDIDATE_SHA256,
            "tests/image": TEST_IMAGE_SHA256,
            "tests/reference": TEST_REFERENCE_SHA256,
            "tests/source": TEST_SOURCE_SHA256}
    paths: list[Path] = [source, candidate]
    for name, digest in _INPUT_SHA256.items():
        component, relative = name.split("/", 1)
        path = (controller_root if component == "controller" else communication_root) / relative
        if _sha(path) != digest:
            raise ValueError(f"target RTL changed: {name}")
        pins[name] = digest
        paths.append(path)
    if shutil.which("verilator") is None or not Path("/usr/bin/time").is_file():
        raise ValueError("Verilator or GNU Time is unavailable")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if available < 12 * 1024 * 1024 or shutil.disk_usage(output_root.parent).free < 4 * 1024**3:
        raise ValueError("Pico target host memory or scratch threshold is unavailable")

    output_root.mkdir(mode=0o700, parents=True, exist_ok=False)
    image = output_root / "program.hex"
    header = output_root / "processor_ci_defines.vh"
    tb = output_root / "tb.sv"
    wrapper_source = output_root / "wrapper.sv"
    profile = output_root / "target_profile.json"
    image.write_bytes(test_paths[0].read_bytes())
    header.write_text(HEADER)
    tb.write_text(TB_SOURCE)
    wrapper_source.write_bytes(candidate.read_bytes())
    profile.write_text(json.dumps(_target_profile(handoff.config_sha256),
                                  indent=2, sort_keys=True) + "\n")
    generated = {"image": _sha(image), "header": _sha(header), "tb": _sha(tb),
                 "wrapper": _sha(wrapper_source), "profile": _sha(profile)}
    sources = [source, wrapper_source, *paths[2:], tb]
    compile_command = (
        "verilator", "--binary", "--timing", "-j", "1", "-Wno-fatal",
        "--top-module", "tb", "--Mdir", str(output_root / "obj"),
        f"-I{output_root}", *(str(path) for path in sources),
    )
    compile_argv = ("/usr/bin/time", "-v", "-o", str(output_root / "compile.time"),
                    *compile_command)
    compile_stdout = output_root / "compile.stdout.log"
    compile_stderr = output_root / "compile.stderr.log"
    code = _run(compile_argv, cwd=output_root, timeout=240,
                stdout_path=compile_stdout, stderr_path=compile_stderr)
    run_argv = ("/usr/bin/time", "-v", "-o", str(output_root / "run.time"),
                str(output_root / "obj/Vtb"))
    run_stdout = output_root / "run.stdout.log"
    run_stderr = output_root / "run.stderr.log"
    run_code: int | None = None
    completion: int | None = None
    if code == 0:
        run_code = _run(run_argv, cwd=output_root, timeout=40,
                        stdout_path=run_stdout, stderr_path=run_stderr)
        raw = run_stdout.read_text(errors="replace")
        matches = re.findall(r"^PICO_CONTROLLER_DIRECTED_PASS reads=(\d+) writes=(\d+) cycles=(\d+) completion=([0-9a-fA-F]{8})$", raw, re.M)
        if run_code == 0 and len(matches) == 1:
            reads, writes, _cycles, word = matches[0]
            completion = int(word, 16)
            if int(reads) < 1 or int(writes) != 1 or completion & 1 != 1:
                run_code = 1
    else:
        run_stdout.write_bytes(b"")
        run_stderr.write_bytes(b"")
    if any(_sha(path) != digest for path, digest in zip(paths, (
            CORE_SHA256, WRAPPER_CANDIDATE_SHA256, *_INPUT_SHA256.values()))):
        raise ValueError("target source changed during execution")
    if generated != {"image": _sha(image), "header": _sha(header), "tb": _sha(tb),
                     "wrapper": _sha(wrapper_source), "profile": _sha(profile)}:
        raise ValueError("target generated inputs changed during execution")
    status = "passed" if code == run_code == 0 and completion is not None else "failed"
    reason = ("Controller UART completion and reference readback passed" if status == "passed"
              else "target compile or runtime failed; inspect retained logs")
    return PicoTargetResult(
        status, reason, CORE_REVISION, handoff.config_sha256,
        handoff.component_revision, WRAPPER_CANDIDATE_SHA256,
        CONTROLLER_REVISION, COMMUNICATION_REVISION, TESTS_REVISION,
        TEST_CASE_ID, pins, generated, compile_argv, code, run_argv, run_code,
        str(compile_stdout), str(compile_stderr), str(run_stdout), str(run_stderr),
        completion,
    )
