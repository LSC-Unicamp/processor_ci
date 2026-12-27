"""Run a sparse Tests package through the Controller/Communication UART contract.

The testbench speaks the same opcodes as Communication's ProcessorCIInterface.
Its RTL is shared by compatible generated ``processorci_top`` wrappers; source
and reset-PC qualification remain properties of the selected target profile.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
import re
import shutil
from typing import Any

from processorci.adapters.tests import _isa_tokens
from processorci.adapters.wrapper import WrapperHandoff
from processorci.pico_target import (
    CORE_REVISION, CORE_SHA256, WRAPPER_CANDIDATE_SHA256, WRAPPER_REVISIONS,
    CONTROLLER_REVISION, COMMUNICATION_REVISION, UART_REVISION, _INPUT_SHA256,
    HEADER, _revision, _sha, _run,
)
from processorci.rtl_target import REVIEWED_PINS as VEX_PINS
from processorci.test_profiles import TestISAProfile


_BENCH = r"""`timescale 1ns/1ps
`include "processor_ci_defines.vh"
module tb;
  logic clk = 0;
  always #500 clk = ~clk;
  logic rst_n = 0, rx = 1;
  wire tx, intr, miso;
__TOP_INSTANCE__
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
    send_command(8'h44, 24'd__STOP_WORD__); // set_execution_end_address
    send_command(8'h54, 24'd__CYCLE_LIMIT__); // set_timeout
    send_command(8'h75, 24'd0); // execute_until_stop
    wait (received_count >= 8);
    if ({received[0],received[1],received[2],received[3]} !== 32'h6c75636b)
      $fatal(1, "Controller completion response has wrong magic");
    completion_word = {received[4],received[5],received[6],received[7]};
    send_command(8'h4c, 24'd__READ_WORD__); // read_memory, low word
    wait (received_count >= 12);
    low_word = {received[8],received[9],received[10],received[11]};
    send_command(8'h4c, 24'd__READ_NEXT_WORD__); // read_memory, high word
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


_PROFILE = {"reset_pc": 0, "instruction_base": 0, "data_base": None,
            "memory_size": 4096, "isa": "rv32i", "topology": "integrated",
            "run_timeout_seconds": 80}

_INTEGRATED_TOP = """  processorci_top ptop (
    .sys_clk(clk), .rst_n(rst_n), .rx(rx), .tx(tx),
    .sck(1'b0), .cs(1'b1), .mosi(1'b0), .miso(miso),
    .rw(1'b0), .intr(intr)
  );"""

_DIRECT_DUAL_TOP = """  wire core_clk, core_reset;
  wire core_cyc, core_stb, core_we, core_ack;
  wire [3:0] core_sel;
  wire [31:0] core_addr, core_wdata, core_rdata;
  wire data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack;
  wire [3:0] data_mem_sel;
  wire [31:0] data_mem_addr, data_mem_wdata, data_mem_rdata;
  Controller #(
    .CLK_FREQ(`CLOCK_FREQ), .BIT_RATE(`BIT_RATE),
    .PAYLOAD_BITS(`PAYLOAD_BITS), .BUFFER_SIZE(`BUFFER_SIZE),
    .PULSE_CONTROL_BITS(`PULSE_CONTROL_BITS), .BUS_WIDTH(`BUS_WIDTH),
    .WORD_SIZE_BY(`WORD_SIZE_BY), .ID(`ID),
    .RESET_CLK_CYCLES(`RESET_CLK_CYCLES),
    .MEMORY_FILE(`MEMORY_FILE), .MEMORY_SIZE(`MEMORY_SIZE)
  ) u_Controller (
    .clk(clk), .rst_n(rst_n), .sck_i(1'b0), .cs_i(1'b1),
    .mosi_i(1'b0), .miso_o(miso), .rw_i(1'b0), .intr_o(intr),
    .rx(rx), .tx(tx), .clk_core_o(core_clk), .rst_core_o(core_reset),
    .core_cyc_i(core_cyc), .core_stb_i(core_stb), .core_we_i(core_we),
    .core_sel_i(core_sel), .core_addr_i(core_addr),
    .core_data_i(core_wdata), .core_data_o(core_rdata), .core_ack_o(core_ack),
    .data_mem_cyc_i(data_mem_cyc), .data_mem_stb_i(data_mem_stb),
    .data_mem_we_i(data_mem_we), .data_mem_sel_i(data_mem_sel),
    .data_mem_addr_i(data_mem_addr), .data_mem_data_i(data_mem_wdata),
    .data_mem_data_o(data_mem_rdata), .data_mem_ack_o(data_mem_ack)
  );
  processorci_top ptop (
    .clk_core(core_clk), .rst_n(~core_reset),
    .core_sink_quiesced_i(!core_cyc && !core_ack),
    .data_mem_sink_quiesced_i(!data_mem_cyc && !data_mem_ack),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_wdata), .core_data_in(core_rdata), .core_ack(core_ack),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_wdata),
    .data_mem_data_in(data_mem_rdata), .data_mem_ack(data_mem_ack)
  );"""


@dataclass(frozen=True)
class SerialMemoryProfile:
    """Checked address projection for one Controller-compatible Wrapper."""

    reset_pc: int = 0
    instruction_base: int = 0
    data_base: int | None = None
    memory_size: int = 4096
    isa: str = "rv32i"
    topology: str = "integrated"


PICO_SERIAL_PROFILE = SerialMemoryProfile()
VEX_SERIAL_PROFILE = SerialMemoryProfile(
    reset_pc=0x80000000, instruction_base=0x80000000,
    data_base=0, isa="rv32im_zicsr", topology="direct_dual")


def select_serial_profile(*, repository_url: str, source_revision: str,
                          handoff: WrapperHandoff,
                          isa_profile: TestISAProfile | None
                          ) -> tuple[str, SerialMemoryProfile] | None:
    """Select a reviewed serial projection without guessing from bus names."""
    if (isa_profile is None
            or isa_profile.provenance != "source_backed_assumption"
            or handoff.status != "qualified"
            or handoff.qualification != "fully_qualified"):
        return None
    if (repository_url == "https://github.com/yosyshq/picorv32.git"
            and source_revision == CORE_REVISION
            and handoff.candidate_sha256 == WRAPPER_CANDIDATE_SHA256):
        return "pico", PICO_SERIAL_PROFILE
    if (repository_url == "https://github.com/spinalhdl/vexriscv.git"
            and handoff.profile == "vexriscv-wishbone-dual"
            and handoff.candidate_sha256 == VEX_PINS["wrapper"]):
        return "vex", VEX_SERIAL_PROFILE
    return None


def package_word_writes(document: dict[str, Any], *,
                        profile: SerialMemoryProfile = PICO_SERIAL_PROFILE
                        ) -> tuple[tuple[int, int], ...]:
    """Check the selected memory projection and make UART command/data pairs."""
    try:
        available_xlen, available_extensions = _isa_tokens(profile.isa)
        needed_xlen, needed_extensions = _isa_tokens(document.get("isa"))
    except (TypeError, ValueError) as exc:
        raise ValueError("serial target has an unsupported ISA") from exc
    if (available_xlen != needed_xlen
            or not needed_extensions <= available_extensions):
        raise ValueError("serial target package ISA exceeds checked profile")
    if (profile.memory_size != 4096
            or profile.topology not in {"integrated", "direct_dual"}
            or (profile.topology == "integrated") != (profile.data_base is None)
            or profile.instruction_base < 0 or profile.instruction_base % 4096
            or profile.data_base is not None and (profile.data_base < 0
                                                  or profile.data_base % 4096)):
        raise ValueError("serial target has an unsupported checked memory profile")
    if profile.data_base is not None and not (
            profile.instruction_base + profile.memory_size <= profile.data_base
            or profile.data_base + profile.memory_size <= profile.instruction_base):
        raise ValueError("serial target memory ranges overlap")
    def location(address: int) -> tuple[int, int]:
        if profile.instruction_base <= address < profile.instruction_base + profile.memory_size:
            return 0, address - profile.instruction_base
        if (profile.data_base is not None
                and profile.data_base <= address < profile.data_base + profile.memory_size):
            return 0x800000, address - profile.data_base
        raise ValueError("serial target package exceeds Controller RAM")

    memory: dict[int, int] = {}
    for segment in document["segments"]:
        base = segment["address"]
        if (type(base) is not int or type(segment["memory_size"]) is not int
                or segment["memory_size"] <= 0):
            raise ValueError("serial target segment bounds are invalid")
        if location(base)[0] != location(base + segment["memory_size"] - 1)[0]:
            raise ValueError("serial target segment crosses Controller memory banks")
        raw = bytes.fromhex(segment["hex"])
        for offset in range(segment["memory_size"]):
            address = base + offset
            if address in memory:
                raise ValueError("serial target package has overlapping segments")
            memory[address] = raw[offset] if offset < len(raw) else 0
    if document.get("entry") != profile.reset_pc:
        raise ValueError("serial target package entry differs from checked reset PC")
    status = document["oracle"]["address"]
    if type(status) is not int or status % 4:
        raise ValueError("serial target requires an aligned mapped tohost word")
    status_bank, status_offset = location(status)
    if status_offset + 8 > profile.memory_size:
        raise ValueError("serial target tohost crosses Controller memory bank")
    cycles = document["completion"]["max_cycles"]
    if type(cycles) is not int or not 0 < cycles <= 0xffffff:
        raise ValueError("serial target cycle limit exceeds Controller command width")
    if any(memory.get(status + offset, 0) for offset in range(8)):
        raise ValueError("serial target tohost must initially be zero")
    words = []
    banks = [(0, profile.instruction_base)]
    if profile.data_base is not None:
        banks.append((0x800000, profile.data_base))
    for bank, base in banks:
        for offset in range(0, profile.memory_size, 4):
            address = base + offset
            value = int.from_bytes(bytes(memory.get(address + index, 0)
                                         for index in range(4)), "little")
            if value or bank and any(address + index in memory for index in range(4)):
                words.append((bank + offset // 4, value))
    writes = tuple(words)
    if not writes:
        raise ValueError("serial target package has no program words to load")
    if len(writes) > 256:
        raise ValueError("serial target package needs more than 256 UART word writes")
    return writes


def render_serial_bench(document: dict[str, Any], *,
                        profile: SerialMemoryProfile = PICO_SERIAL_PROFILE) -> str:
    writes = package_word_writes(document, profile=profile)
    lines = []
    for command_address, value in writes:
        lines.append(f"    send_command(8'h57, 24'd{command_address});")
        lines.append(f"    send_word(32'h{value:08x});")
    status = document["oracle"]["address"]
    cycles = document["completion"]["max_cycles"]
    # A 256-word load takes at most 256 * 8 UART bytes at 110 us each.
    watchdog = max(20_000_000, len(writes) * 1_000_000 + cycles * 1000)
    bank = 0 if profile.instruction_base <= status < profile.instruction_base + profile.memory_size else 0x800000
    base = profile.instruction_base if bank == 0 else profile.data_base
    read_word = bank + (status - base) // 4
    return (_BENCH.replace("__TOP_INSTANCE__", _INTEGRATED_TOP if profile.topology == "integrated"
                           else _DIRECT_DUAL_TOP)
            .replace("__LOAD_COMMANDS__", "\n".join(lines))
            .replace("__READ_NEXT_WORD__", str(read_word + 1))
            .replace("__READ_WORD__", str(read_word))
            .replace("__STOP_WORD__", str(status // 4))
            .replace("__CYCLE_LIMIT__", str(cycles))
            .replace("__WATCHDOG_NS__", str(watchdog)))


def run_pico_serial_workload(*, handoff: WrapperHandoff, document: dict[str, Any],
                             package_path: Path, package_sha256: str,
                             source_root: Path, controller_root: Path,
                             communication_root: Path, output_root: Path) -> dict[str, Any]:
    """Execute one pinned custom package on the reviewed Pico serial profile."""
    if (handoff.source_revision != CORE_REVISION
            or handoff.component_revision not in WRAPPER_REVISIONS
            or handoff.candidate_sha256 != WRAPPER_CANDIDATE_SHA256):
        raise ValueError("serial target requires reviewed Pico Wrapper")
    return run_serial_workload(
        handoff=handoff, document=document, package_path=package_path,
        package_sha256=package_sha256, source_root=source_root,
        source_files=(("picorv32.v", CORE_SHA256),), extra_sources=(),
        profile=PICO_SERIAL_PROFILE, controller_root=controller_root,
        communication_root=communication_root, output_root=output_root,
        expected_controller_revision=CONTROLLER_REVISION,
        expected_communication_revision=COMMUNICATION_REVISION,
    )


def run_serial_workload(*, handoff: WrapperHandoff, document: dict[str, Any],
                        package_path: Path, package_sha256: str,
                        source_root: Path, source_files: tuple[tuple[str, str], ...],
                        extra_sources: tuple[tuple[Path, str], ...],
                        profile: SerialMemoryProfile, controller_root: Path,
                        communication_root: Path, output_root: Path,
                        expected_controller_revision: str,
                        expected_communication_revision: str,
                        include_dirs: tuple[str, ...] = (),
                        defines: tuple[str, ...] = ()) -> dict[str, Any]:
    """Run any fully qualified, source-pinned SV Controller-compatible target.

    The caller supplies the reviewed memory projection and exact source
    closure. The same UART bench is used for integrated and direct-dual
    wrapper topologies; no core-specific testbench logic is generated.
    """
    source_root = Path(source_root).resolve(strict=True)
    controller_root = Path(controller_root).resolve(strict=True)
    communication_root = Path(communication_root).resolve(strict=True)
    if (_revision(source_root) != handoff.source_revision
            or _revision(controller_root) != expected_controller_revision
            or _revision(communication_root) != expected_communication_revision
            or _revision(controller_root / "modules/UART") != UART_REVISION):
        raise ValueError("serial target source or component revision differs")
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or not handoff.candidate_artifact or not handoff.candidate_sha256):
        raise ValueError("serial target requires a fully qualified Wrapper")
    candidate = Path(handoff.candidate_artifact)
    if _sha(candidate) != handoff.candidate_sha256:
        raise ValueError("serial target Wrapper bytes differ")
    if not source_files:
        raise ValueError("serial target needs a checked source closure")
    selected_sources: list[Path] = []
    for relative, digest in source_files:
        path = source_root / relative
        if (Path(relative).is_absolute() or ".." in Path(relative).parts
                or path.is_symlink() or not path.resolve(strict=True).is_relative_to(source_root)
                or _sha(path) != digest):
            raise ValueError(f"serial target source pin differs: {relative}")
        selected_sources.append(path)
    for path, digest in extra_sources:
        path = Path(path).resolve(strict=True)
        if _sha(path) != digest:
            raise ValueError(f"serial target helper source differs: {path}")
        selected_sources.append(path)
    selected_includes: list[str] = []
    for relative in include_dirs:
        path = source_root / relative
        if (Path(relative).is_absolute() or ".." in Path(relative).parts
                or path.is_symlink() or not path.resolve(strict=True).is_relative_to(source_root)
                or not path.is_dir()):
            raise ValueError(f"serial target include directory differs: {relative}")
        selected_includes.append(f"-I{path}")
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(=[A-Za-z0-9_.+\-]+)?", value)
           for value in defines):
        raise ValueError("serial target defines are not bounded")
    raw = Path(package_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != package_sha256 or json.loads(raw) != document:
        raise ValueError("selected custom package bytes changed")
    bench = render_serial_bench(document, profile=profile)
    components: list[Path] = []
    for name, digest in _INPUT_SHA256.items():
        component, relative = name.split("/", 1)
        path = (controller_root if component == "controller" else communication_root) / relative
        if _sha(path) != digest:
            raise ValueError(f"serial target RTL differs: {name}")
        components.append(path)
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
    (root / "program.hex").write_text("00000000\n" * (profile.memory_size // 4))
    (root / "tb.sv").write_text(bench)
    (root / "package.json").write_bytes(raw)
    (root / "target_profile.json").write_text(json.dumps(asdict(profile) |
          {"run_timeout_seconds": 80}, sort_keys=True) + "\n")
    input_hashes = {p.name: _sha(p) for p in root.iterdir() if p.is_file()}
    mode_flags = ("-DENABLE_SECOND_MEMORY",) if profile.data_base is not None else ()
    command = ("verilator", "--binary", "--timing", "-j", "1", "-Wno-fatal",
               "--top-module", "tb", "--Mdir", str(root / "obj"), f"-I{root}",
               *mode_flags,
               *(f"-D{value}" for value in defines), *selected_includes,
               *(str(path) for path in selected_sources), str(root / "wrapper.sv"),
               *(str(path) for path in components),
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
    if any(_sha(path) != digest for path, digest in (
            *((source_root / relative, digest) for relative, digest in source_files),
            *((Path(path), digest) for path, digest in extra_sources),
            (candidate, handoff.candidate_sha256),
            *((path, digest) for path, digest in zip(components, _INPUT_SHA256.values())))):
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
            "wrapper_sha256": handoff.candidate_sha256,
            "memory_profile": asdict(profile),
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


def materialize_vex_serial_harness(*, output_root: Path, handoff: WrapperHandoff,
                                   document: dict[str, Any], package_path: Path,
                                   package_sha256: str, endpoint_path: Path) -> None:
    """Stage the exact direct-dual Controller bridge before preflight."""
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or handoff.profile != "vexriscv-wishbone-dual"
            or handoff.candidate_sha256 != VEX_PINS["wrapper"]
            or not handoff.candidate_artifact):
        raise ValueError("serial harness requires reviewed Vex dual Wrapper")
    candidate = Path(handoff.candidate_artifact)
    if (_sha(candidate) != VEX_PINS["wrapper"]
            or _sha(Path(endpoint_path)) != VEX_PINS["endpoint"]):
        raise ValueError("serial harness Wrapper or endpoint bytes differ")
    raw = Path(package_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != package_sha256 or json.loads(raw) != document:
        raise ValueError("serial harness package bytes differ")
    root = Path(output_root).absolute()
    root.mkdir(parents=True, exist_ok=False)
    (root / "tb.sv").write_text(render_serial_bench(document, profile=VEX_SERIAL_PROFILE))
    (root / "processor_ci_defines.vh").write_text(HEADER)
    (root / "wrapper.sv").write_bytes(candidate.read_bytes())
    (root / "endpoint.sv").write_bytes(Path(endpoint_path).read_bytes())
    (root / "package.json").write_bytes(raw)
    (root / "target_profile.json").write_text(json.dumps(
        asdict(VEX_SERIAL_PROFILE) | {"run_timeout_seconds": 80}, sort_keys=True) + "\n")


def vex_serial_fact_claims(*, harness_root: Path, document: dict[str, Any],
                           communication_serial_sha256: str) -> tuple:
    """Attribute one planned Vex dual target to its reviewed core and bridge."""
    from processorci.target_facts import EvidenceRef, TargetFactClaim

    root = Path(harness_root).resolve(strict=True)
    if (_sha(root / "wrapper.sv") != VEX_PINS["wrapper"]
            or _sha(root / "endpoint.sv") != VEX_PINS["endpoint"]
            or (root / "tb.sv").read_text() != render_serial_bench(
                document, profile=VEX_SERIAL_PROFILE)
            or (root / "processor_ci_defines.vh").read_text() != HEADER
            or json.loads((root / "package.json").read_bytes()) != document
            or json.loads((root / "target_profile.json").read_bytes()) !=
            (asdict(VEX_SERIAL_PROFILE) | {"run_timeout_seconds": 80})):
        raise ValueError("Vex serial target planned evidence differs")
    def art(name: str, locator: str) -> EvidenceRef:
        path = root / name
        return EvidenceRef("execution_artifact", str(path), _sha(path), locator)
    def claim(name: str, value: Any, *refs: EvidenceRef) -> TargetFactClaim:
        return TargetFactClaim(name, "verified", value, refs)
    core = EvidenceRef("core_source", "VexRiscv.v", VEX_PINS["core"],
                       "IBusCachedPlugin_fetchPc_pcReg <= 32'h80000000;")
    serial = EvidenceRef("communication", "core/serial.py",
                         communication_serial_sha256,
                         "self._send_command(0x57, address)")
    status = document["oracle"]["address"]
    cycles = document["completion"]["max_cycles"]
    read_word = 0x800000 + status // 4
    return (
        claim("reset_pc", 0x80000000, core,
              art("tb.sv", ".rst_n(~core_reset)")),
        claim("reset_sequence", {"type": "active_low", "hold_falling_edges": 8,
                                 "controller_reset_cycles": 20},
              art("tb.sv", "repeat (8) @(negedge clk);"),
              art("tb.sv", "send_command(8'h52, 24'd0);")),
        claim("memory_map", [{"start": 0x80000000, "end": 0x80001000,
                               "role": "instruction"},
                              {"start": 0, "end": 4096, "role": "data"}],
              art("tb.sv", ".data_mem_addr_i(data_mem_addr)"),
              art("processor_ci_defines.vh", "MEMORY_SIZE 4096")),
        claim("memory_size", {"instruction": 4096, "data": 4096},
              art("processor_ci_defines.vh", "MEMORY_SIZE 4096"),
              art("tb.sv", ".data_mem_cyc_i(data_mem_cyc)")),
        claim("image_loading", "sparse_load_segments", serial,
              art("tb.sv", "send_command(8'h57,")),
        claim("clocks", {"sys_period_ns": 1000, "uart_bit_clocks": 11},
              art("tb.sv", "always #500 clk = ~clk;"), art("tb.sv", "#11000;")),
        claim("cycle_limit", cycles,
              art("tb.sv", f"send_command(8'h54, 24'd{cycles});")),
        claim("wall_timeout", 80,
              art("target_profile.json", '"run_timeout_seconds": 80')),
        claim("completion_observer", {"type": "tohost_write",
              "programmable_address": True, "address": status, "pass_value": 1},
              art("tb.sv", f"send_command(8'h44, 24'd{status // 4});"),
              art("tb.sv", f"send_command(8'h4c, 24'd{read_word});")),
        claim("host_transport", {"type": "uart", "controller": True,
                                  "communication_protocol": True,
                                  "communication_used": True}, serial,
              art("tb.sv", "send_command(8'h75, 24'd0);")),
    )


def run_vex_serial_workload(*, handoff: WrapperHandoff, document: dict[str, Any],
                            package_path: Path, package_sha256: str,
                            source_root: Path, endpoint_path: Path,
                            controller_root: Path, communication_root: Path,
                            output_root: Path) -> dict[str, Any]:
    """Execute a custom package on the reviewed Vex dual Wrapper."""
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or handoff.profile != "vexriscv-wishbone-dual"
            or handoff.candidate_sha256 != VEX_PINS["wrapper"]):
        raise ValueError("serial target requires reviewed Vex dual Wrapper")
    return run_serial_workload(
        handoff=handoff, document=document, package_path=package_path,
        package_sha256=package_sha256, source_root=source_root,
        source_files=(("VexRiscv.v", VEX_PINS["core"]),),
        extra_sources=((endpoint_path, VEX_PINS["endpoint"]),),
        profile=VEX_SERIAL_PROFILE, controller_root=controller_root,
        communication_root=communication_root, output_root=output_root,
        expected_controller_revision=CONTROLLER_REVISION,
        expected_communication_revision=COMMUNICATION_REVISION,
    )
