"""Run a sparse Tests package through the Controller/Communication UART contract.

The testbench speaks the same opcodes as Communication's ProcessorCIInterface.
Its RTL is shared by compatible generated ``processorci_top`` wrappers; source
and reset-PC qualification remain properties of the selected target profile.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
from typing import Any

from processorci.adapters.wrapper import WrapperHandoff
from processorci.pico_target import (
    CORE_REVISION, CORE_SHA256, WRAPPER_CANDIDATE_SHA256, WRAPPER_REVISIONS,
    CONTROLLER_REVISION, COMMUNICATION_REVISION, UART_REVISION, _INPUT_SHA256,
    HEADER, _revision, _sha, _run,
)


_BENCH = r"""`timescale 1ns/1ps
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
  byte received [0:31];
  int received_count = 0;
  always begin
    byte value;
    @(negedge tx);
    #16500;
    for (int bit_index = 0; bit_index < 8; bit_index++) begin
      value[bit_index] = tx;
      #11000;
    end
    if (received_count < 32) received[received_count] = value;
    received_count++;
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
  endtask
  task automatic send_word(input logic [31:0] value);
    send_byte(value[31:24]); send_byte(value[23:16]);
    send_byte(value[15:8]); send_byte(value[7:0]);
  endtask
  initial begin
    logic [31:0] completion_word, low_word, high_word;
    repeat (8) @(negedge clk);
    rst_n = 1;
    send_command(8'h53, 24'd0); // Communication.stop_clk
    send_command(8'h52, 24'd0); // Communication.reset_core
__LOAD_COMMANDS__
    send_command(8'h44, 24'd__TOHOST_WORD__); // set_execution_end_address
    send_command(8'h54, 24'd__CYCLE_LIMIT__); // set_timeout
    send_command(8'h75, 24'd0); // execute_until_stop
    wait (received_count >= 8);
    if ({received[0],received[1],received[2],received[3]} !== 32'h6c75636b)
      $fatal(1, "Controller completion response has wrong magic");
    completion_word = {received[4],received[5],received[6],received[7]};
    send_command(8'h4c, 24'd__TOHOST_WORD__); // read_memory, low word
    wait (received_count >= 12);
    low_word = {received[8],received[9],received[10],received[11]};
    send_command(8'h4c, 24'd__TOHOST_NEXT_WORD__); // read_memory, high word
    wait (received_count >= 16);
    high_word = {received[12],received[13],received[14],received[15]};
    $display("CUSTOM_CONTROLLER_RESULT completion=%08h low=%08h high=%08h",
             completion_word, low_word, high_word);
    $finish;
  end
  initial begin
    #__WATCHDOG_NS__;
    $fatal(1, "Controller serial workload watchdog, UART bytes=%0d", received_count);
  end
endmodule
"""


_PROFILE = {"memory_size": 4096, "reset_pc": 0, "run_timeout_seconds": 80}


def package_word_writes(document: dict[str, Any], *, memory_size: int = 4096
                        ) -> tuple[tuple[int, int], ...]:
    """Check one flat Controller memory and make little-endian UART writes."""
    if document.get("isa") != "rv32i":
        raise ValueError("serial target requires the reviewed RV32I profile")
    memory: dict[int, int] = {}
    for segment in document["segments"]:
        base = segment["address"]
        if (type(base) is not int or type(segment["memory_size"]) is not int
                or base < 0 or base + segment["memory_size"] > memory_size):
            raise ValueError("serial target package exceeds Controller RAM")
        raw = bytes.fromhex(segment["hex"])
        for offset in range(segment["memory_size"]):
            address = base + offset
            if address in memory:
                raise ValueError("serial target package has overlapping segments")
            memory[address] = raw[offset] if offset < len(raw) else 0
    if (document.get("entry") != 0 or memory_size != 4096):
        raise ValueError("serial target requires checked reset PC 0 and 4096-byte RAM")
    status = document["oracle"]["address"]
    if (type(status) is not int or status % 4 or not 0 <= status <= memory_size - 8):
        raise ValueError("serial target requires an aligned mapped tohost word")
    if any(address < 0 or address >= memory_size for address in memory):
        raise ValueError("serial target package exceeds Controller RAM")
    cycles = document["completion"]["max_cycles"]
    if type(cycles) is not int or not 0 < cycles <= 0xffffff:
        raise ValueError("serial target cycle limit exceeds Controller command width")
    if any(memory.get(status + offset, 0) for offset in range(8)):
        raise ValueError("serial target tohost must initially be zero")
    words = tuple((address, int.from_bytes(bytes(memory.get(address + offset, 0)
                                                   for offset in range(4)), "little"))
                  for address in range(0, memory_size, 4))
    writes = tuple((address, value) for address, value in words if value)
    if not writes:
        raise ValueError("serial target package has no program words to load")
    if len(writes) > 256:
        raise ValueError("serial target package needs more than 256 UART word writes")
    return writes


def render_serial_bench(document: dict[str, Any]) -> str:
    writes = package_word_writes(document)
    lines = []
    for address, value in writes:
        lines.append(f"    send_command(8'h57, 24'd{address // 4});")
        lines.append(f"    send_word(32'h{value:08x});")
    status = document["oracle"]["address"]
    cycles = document["completion"]["max_cycles"]
    # A 256-word load takes at most 256 * 8 UART bytes at 110 us each.
    watchdog = max(20_000_000, len(writes) * 1_000_000 + cycles * 1000)
    return (_BENCH.replace("__LOAD_COMMANDS__", "\n".join(lines))
            .replace("__TOHOST_NEXT_WORD__", str(status // 4 + 1))
            .replace("__TOHOST_WORD__", str(status // 4))
            .replace("__CYCLE_LIMIT__", str(cycles))
            .replace("__WATCHDOG_NS__", str(watchdog)))


def run_pico_serial_workload(*, handoff: WrapperHandoff, document: dict[str, Any],
                             package_path: Path, package_sha256: str,
                             source_root: Path, controller_root: Path,
                             communication_root: Path, output_root: Path) -> dict[str, Any]:
    """Execute one pinned custom package on the reviewed Pico serial profile."""
    source_root = Path(source_root).resolve(strict=True)
    controller_root = Path(controller_root).resolve(strict=True)
    communication_root = Path(communication_root).resolve(strict=True)
    if (_revision(source_root) != CORE_REVISION
            or _revision(controller_root) != CONTROLLER_REVISION
            or _revision(communication_root) != COMMUNICATION_REVISION
            or _revision(controller_root / "modules/UART") != UART_REVISION):
        raise ValueError("serial target source or component revision differs")
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or handoff.source_revision != CORE_REVISION
            or handoff.component_revision not in WRAPPER_REVISIONS
            or handoff.candidate_sha256 != WRAPPER_CANDIDATE_SHA256
            or not handoff.candidate_artifact):
        raise ValueError("serial target requires reviewed Pico Wrapper")
    candidate = Path(handoff.candidate_artifact)
    core = source_root / "picorv32.v"
    if _sha(candidate) != WRAPPER_CANDIDATE_SHA256 or _sha(core) != CORE_SHA256:
        raise ValueError("serial target core or Wrapper bytes differ")
    raw = Path(package_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != package_sha256 or json.loads(raw) != document:
        raise ValueError("selected custom package bytes changed")
    bench = render_serial_bench(document)
    sources = [core, candidate]
    for name, digest in _INPUT_SHA256.items():
        component, relative = name.split("/", 1)
        path = (controller_root if component == "controller" else communication_root) / relative
        if _sha(path) != digest:
            raise ValueError(f"serial target RTL differs: {name}")
        sources.append(path)
    if shutil.which("verilator") is None:
        raise ValueError("Verilator is unavailable")
    root = Path(output_root).absolute()
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if (available < 12 * 1024 * 1024
            or shutil.disk_usage(root.parent).free < 4 * 1024**3):
        raise ValueError("serial target host memory or scratch threshold is unavailable")
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    (root / "wrapper.sv").write_bytes(candidate.read_bytes())
    (root / "processor_ci_defines.vh").write_text(HEADER)
    (root / "program.hex").write_text("00000000\n" * 1024)
    (root / "tb.sv").write_text(bench)
    (root / "package.json").write_bytes(raw)
    (root / "target_profile.json").write_text(json.dumps(_PROFILE, sort_keys=True) + "\n")
    input_hashes = {p.name: _sha(p) for p in root.iterdir() if p.is_file()}
    command = ("verilator", "--binary", "--timing", "-j", "1", "-Wno-fatal",
               "--top-module", "tb", "--Mdir", str(root / "obj"), f"-I{root}",
               str(core), str(root / "wrapper.sv"), *(str(p) for p in sources[2:]),
               str(root / "tb.sv"))
    compile_code = _run(command, cwd=root, timeout=240,
                        stdout_path=root / "compile.stdout.log",
                        stderr_path=root / "compile.stderr.log")
    run_code = None
    if compile_code == 0:
        run_code = _run((str(root / "obj/Vtb"),), cwd=root, timeout=80,
                        stdout_path=root / "run.stdout.log",
                        stderr_path=root / "run.stderr.log")
    else:
        (root / "run.stdout.log").write_bytes(b"")
        (root / "run.stderr.log").write_bytes(b"")
    if any(_sha(path) != digest for path, digest in zip(sources,
           (CORE_SHA256, WRAPPER_CANDIDATE_SHA256, *_INPUT_SHA256.values()))):
        raise ValueError("serial target source changed during execution")
    if any(_sha(root / name) != digest for name, digest in input_hashes.items()):
        raise ValueError("serial target input changed during execution")
    match = re.findall(r"^CUSTOM_CONTROLLER_RESULT completion=([0-9a-fA-F]{8}) "
                       r"low=([0-9a-fA-F]{8}) high=([0-9a-fA-F]{8})$",
                       (root / "run.stdout.log").read_text(errors="replace"), re.M)
    status = "failed"
    reason = "Controller compile, UART execution, or response failed"
    observed = None
    if compile_code == run_code == 0 and len(match) == 1:
        completion, low, high = (int(value, 16) for value in match[0])
        observed = {"completion_word": completion, "tohost": low | (high << 32)}
        value = observed["tohost"]
        result = ("TIMEOUT" if not completion & 1 else
                  "PASS" if value == 1 else
                  "SELF_CHECK_FAILURE" if value & 1 else
                  "INCONCLUSIVE" if value == 0 else "INVALID_TEST")
        status = "passed" if result == "PASS" else "failed"
        reason = result
    return {"status": status, "reason": reason, "observed": observed,
            "package_sha256": hashlib.sha256(raw).hexdigest(),
            "wrapper_sha256": WRAPPER_CANDIDATE_SHA256,
            "compile_argv": list(command), "compile_return_code": compile_code,
            "run_return_code": run_code,
            "compile_stdout_path": str(root / "compile.stdout.log"),
            "compile_stderr_path": str(root / "compile.stderr.log"),
            "run_stdout_path": str(root / "run.stdout.log"),
            "run_stderr_path": str(root / "run.stderr.log")}


def materialize_pico_serial_harness(*, output_root: Path, handoff: WrapperHandoff,
                                    document: dict[str, Any], package_path: Path,
                                    package_sha256: str) -> None:
    """Retain the exact planned UART workload before target-fact preflight."""
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or handoff.source_revision != CORE_REVISION
            or handoff.component_revision not in WRAPPER_REVISIONS
            or handoff.candidate_sha256 != WRAPPER_CANDIDATE_SHA256
            or not handoff.candidate_artifact):
        raise ValueError("serial harness requires the reviewed Pico Wrapper")
    candidate = Path(handoff.candidate_artifact)
    if _sha(candidate) != WRAPPER_CANDIDATE_SHA256:
        raise ValueError("serial harness Wrapper bytes differ")
    raw = Path(package_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != package_sha256 or json.loads(raw) != document:
        raise ValueError("serial harness package bytes differ")
    root = Path(output_root).absolute()
    root.mkdir(parents=True, exist_ok=False)
    (root / "tb.sv").write_text(render_serial_bench(document))
    (root / "processor_ci_defines.vh").write_text(HEADER)
    (root / "wrapper.sv").write_bytes(candidate.read_bytes())
    (root / "package.json").write_bytes(raw)
    (root / "target_profile.json").write_text(json.dumps(_PROFILE, sort_keys=True) + "\n")


def pico_serial_fact_claims(*, harness_root: Path, document: dict[str, Any],
                            communication_serial_sha256: str) -> tuple:
    """Cite the selected wrapper and serial bench for this one checked profile."""
    from processorci.target_facts import EvidenceRef, TargetFactClaim

    root = Path(harness_root).resolve(strict=True)
    if (_sha(root / "wrapper.sv") != WRAPPER_CANDIDATE_SHA256
            or (root / "tb.sv").read_text() != render_serial_bench(document)
            or (root / "processor_ci_defines.vh").read_text() != HEADER
            or json.loads((root / "package.json").read_bytes()) != document
            or json.loads((root / "target_profile.json").read_bytes()) != _PROFILE):
        raise ValueError("serial target planned evidence differs")
    def art(name: str, locator: str) -> EvidenceRef:
        path = root / name
        return EvidenceRef("execution_artifact", str(path), _sha(path), locator)
    def claim(name: str, value: Any, *refs: EvidenceRef) -> TargetFactClaim:
        return TargetFactClaim(name, "verified", value, refs)
    core = EvidenceRef("core_source", "picorv32.v", CORE_SHA256,
                       "parameter [31:0] PROGADDR_RESET = 32'h 0000_0000,")
    serial = EvidenceRef("communication", "core/serial.py",
                         communication_serial_sha256, "self._send_command(0x57, address)")
    status = document["oracle"]["address"]
    cycles = document["completion"]["max_cycles"]
    return (
        claim("reset_pc", 0, core, art("wrapper.sv", ".PROGADDR_RESET(0)")),
        claim("reset_sequence", {"type": "active_low", "hold_falling_edges": 8,
                                 "controller_reset_cycles": 20},
              art("tb.sv", "repeat (8) @(negedge clk);"),
              art("tb.sv", "send_command(8'h52, 24'd0);")),
        claim("memory_map", [{"start": 0, "end": 4096, "role": "unified"}],
              art("processor_ci_defines.vh", "MEMORY_SIZE 4096")),
        claim("memory_size", 4096, art("processor_ci_defines.vh", "MEMORY_SIZE 4096")),
        claim("image_loading", "sparse_load_segments", serial,
              art("tb.sv", "send_command(8'h57,")),
        claim("clocks", {"sys_period_ns": 1000, "uart_bit_clocks": 11},
              art("tb.sv", "always #500 clk = ~clk;"),
              art("tb.sv", "#11000;")),
        claim("cycle_limit", cycles,
              art("tb.sv", f"send_command(8'h54, 24'd{cycles});")),
        claim("wall_timeout", 80,
              art("target_profile.json", '"run_timeout_seconds": 80')),
        claim("completion_observer", {"type": "tohost_write",
              "programmable_address": True, "address": status, "pass_value": 1},
              art("tb.sv", f"send_command(8'h44, 24'd{status // 4});"),
              art("tb.sv", f"send_command(8'h4c, 24'd{status // 4});")),
        claim("host_transport", {"type": "uart", "controller": True,
                                  "communication_protocol": True,
                                  "communication_used": True}, serial,
              art("tb.sv", "send_command(8'h75, 24'd0);")),
    )
