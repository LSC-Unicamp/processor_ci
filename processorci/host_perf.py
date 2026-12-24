"""Build selected Perf jobs from available host platforms and checked core RTL."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from processorci.contracts import contract_api
from processorci.perf_targets import PerfTarget, PerfTargetSet, STAGES


_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*\Z")
_VERILOG = {".v", ".sv"}
_BUILTIN = (
    ("fpga_metrics", "colorlight-i9-ecp5", "profiles/fpga_metrics/picorv32_ecp5_45f.json"),
    ("fpga_metrics", "nexys4-vivado", "profiles/fpga_metrics/picorv32_vivado_nexys4_ooc.json"),
    ("asic", "asap7-orfs", "profiles/asic/picorv32_asap7.json"),
)


@dataclass(frozen=True)
class HostPerfTargets:
    selected: PerfTargetSet
    unavailable: tuple[dict[str, str], ...]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_once(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    if path.exists():
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError(f"host Perf selection changed: {path}")
    else:
        path.write_bytes(data)


def _top_has_clock(source_root: Path, names: list[str], top: str, port: str) -> bool:
    if not _IDENT.fullmatch(top) or not _IDENT.fullmatch(port):
        return False
    found = []
    for name in names:
        path = source_root / name
        if path.suffix.lower() not in _VERILOG or path.is_symlink() or not path.is_file():
            return False
        data = path.read_text(encoding="utf-8", errors="replace")
        for match in re.finditer(r"\bmodule\s+" + re.escape(top) + r"\b", data):
            body = data[match.end():]
            end = body.find("endmodule")
            if end < 0:
                return False
            found.append(body[:end])
    if len(found) != 1:
        return False
    # A declaration is source evidence. A mere mention in logic is not.
    return bool(re.search(r"\binput\b[^;]*\b" + re.escape(port) + r"\b", found[0]))


def _platform_rows(state: Path, perf_root: Path) -> list[tuple[str, str, Path]]:
    rows = [(stage, target, perf_root / relative) for stage, target, relative in _BUILTIN]
    host_file = state / "admin" / "perf-host-targets.json"
    if not host_file.exists():
        return rows
    if host_file.is_symlink() or not host_file.is_file():
        raise ValueError("host Perf inventory is not a regular file")
    value = json.loads(host_file.read_bytes())
    if (not isinstance(value, dict) or set(value) != {"schema_version", "targets"}
            or value["schema_version"] != 1 or not isinstance(value["targets"], list)):
        raise ValueError("host Perf inventory is malformed")
    for row in value["targets"]:
        if (not isinstance(row, dict) or set(row) != {"stage", "target_id", "profile"}
                or row["stage"] not in STAGES or not isinstance(row["target_id"], str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]+", row["target_id"])
                or not isinstance(row["profile"], str)):
            raise ValueError("host Perf target entry is malformed")
        relative = Path(row["profile"])
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError("host Perf profile escapes component")
        profile = perf_root / relative
        if not profile.resolve(strict=False).is_relative_to(perf_root):
            raise ValueError("host Perf profile escapes component")
        rows.append((row["stage"], row["target_id"], profile))
    identities = [(stage, target) for stage, target, _ in rows]
    if len(identities) != len(set(identities)):
        raise ValueError("host Perf target ID is duplicated")
    return rows


def _vivado_binary() -> Path | None:
    candidates = [Path(path) for path in (shutil.which("vivado"),) if path]
    candidates.extend(sorted(Path("/opt/Xilinx/Vivado").glob("*/bin/vivado"), reverse=True))
    candidates.extend(sorted(Path("/run/media").glob("*/*/opt/Xilinx/Vivado/*/bin/vivado"),
                             reverse=True))
    for path in candidates:
        if path.is_file() and path.stat().st_mode & 0o111:
            return path.resolve(strict=True)
    return None


def _yosys_version() -> str | None:
    tool = Path("/opt/oss-cad-suite/bin/yosys")
    if not tool.is_file():
        return None
    result = subprocess.run([str(tool), "-V"], capture_output=True, text=True,
                            check=False, timeout=15)
    match = re.search(r"\bYosys\s+([^\s]+)", result.stdout)
    return match.group(1) if result.returncode == 0 and match else None


def _frontend_pins(profile: dict) -> list[Path]:
    if profile["backend"] == "yosys":
        return [Path("/opt/oss-cad-suite/bin/yosys"),
                Path("/opt/oss-cad-suite/bin/nextpnr-ecp5")]
    if profile["backend"] == "vivado":
        tool = _vivado_binary()
        if tool is None:
            raise ValueError("selected Vivado disappeared")
        return [tool]
    return []


def _available(profile: dict) -> str | None:
    backend = profile.get("backend")
    if backend == "yosys":
        if not (_yosys_version()
                and Path("/opt/oss-cad-suite/bin/nextpnr-ecp5").is_file()):
            return "Yosys or nextpnr-ecp5 is unavailable"
        if profile.get("platform") != "colorlight_i9":
            return "no command builder for this FPGA platform"
        return None
    if backend == "orfs":
        if not shutil.which("docker"):
            return "Docker is unavailable"
        image = subprocess.run(["docker", "image", "inspect", "rv-bench:cf84007"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               check=False, timeout=15)
        if image.returncode:
            return "pinned ORFS image is unavailable"
        if profile.get("platform") != "asap7":
            return "no command builder for this ASIC platform"
        return None
    if backend == "vivado":
        tool = _vivado_binary()
        if tool is None:
            return "Vivado is unavailable"
        version = subprocess.run([str(tool), "-version"], capture_output=True,
                                 text=True, check=False, timeout=15)
        if version.returncode or f"vivado v{profile['frontend']['version']}" not in version.stdout:
            return "Vivado version differs from target profile"
        return None
    return "no command builder for this backend"


def _fpga_command(perf: Path, source: Path, job: dict, constraint: Path,
                  profile: dict) -> tuple[list[str], dict[str, str], list[str]]:
    files = [str(source / name) for name in job["rtl_files"]]
    platform, backend = profile["platform"], profile["backend"]
    argv = [str(Path(sys.executable).resolve(strict=True)), str(perf / "main.py"),
            "--flow", "fpga", "--technology", platform,
            "--top", job["top"], "--files", *files,
            "--no-bitstream", "--constraint", str(constraint),
            "--reports", "--report-path", "reports"]
    if backend == "yosys":
        argv.extend(["--fpga-frontend", "yosys", "--nextpnr-timeout", "600",
                     "--omit-pnr-json"])
    defines = job.get("tool_options", {}).get("defines", [])
    if defines:
        argv.extend(["--defines", *defines])
    if job.get("include_dirs"):
        argv.extend(["--include-dirs", *(str(source / x) for x in job["include_dirs"])])
    env = {"PYTHONPATH": str(perf), "HOME": str(Path.home())}
    if backend == "yosys":
        env.update({"PATH": "/opt/oss-cad-suite/bin:/usr/bin:/bin",
                    "YOSYS_EXE": "/opt/oss-cad-suite/bin/yosys",
                    "NEXTPNR_ECP5_EXE": "/opt/oss-cad-suite/bin/nextpnr-ecp5"})
    else:
        tool = _vivado_binary()
        if tool is None:
            raise ValueError("selected Vivado disappeared")
        env["PATH"] = f"{tool.parent}:/usr/bin:/bin"
    return argv, env, [f"reports/{platform}_report.csv"]


def _asic_command(perf: Path, source: Path, job: dict) -> tuple[list[str], dict[str, str], list[str]]:
    # The reviewed ORFS image contains the exact pinned toolchain and ASAP7 PDK.
    files = ["/source/" + name for name in job["rtl_files"]]
    if any(not re.fullmatch(r"[A-Za-z0-9_./-]+", name) or ".." in Path(name).parts
           for name in job["rtl_files"]):
        raise ValueError("ASIC source path cannot be mounted safely")
    import shlex
    extras = []
    defines = job.get("tool_options", {}).get("defines", [])
    if defines:
        extras.extend(["--defines", *defines])
    if job.get("include_dirs"):
        extras.extend(["--include-dirs", *("/source/" + name for name in job["include_dirs"])])
    script = ("set -e\n" +
              "printf '%s\\n' " + " ".join(shlex.quote(name) for name in files) +
              " > /work/rtl.f\n" +
              "timeout 1740 python /perf/main.py --flow asic --technology asap7" +
              " --top " + shlex.quote(job["top"]) +
              " --reports --report-path /work/reports --filelist /work/rtl.f" +
              (" " + " ".join(shlex.quote(arg) for arg in extras) if extras else ""))
    argv = ["/usr/bin/docker", "run", "--rm", "--init", "--memory=28g",
            "--memory-swap=60g", "--cpus=2", "--user=1000:1000",
            "--env", "HOME=/work/home", "--env", "XDG_CACHE_HOME=/work/cache",
            "--env", "NUM_CORES=1", "--env", "CLK_PORT=" + job["clock_port"],
            "--mount", "type=bind,source={scratch},target=/work",
            "--mount", f"type=bind,source={perf},target=/perf,readonly",
            "--mount", f"type=bind,source={source},target=/source,readonly",
            "--workdir", "/work",
            "sha256:7aebc8b99f99d4d516b79edb7d0d39d2b1cb1fb6db412712bb550a7e1d697e2c",
            "bash", "-c", script]
    return argv, {"PATH": "/usr/bin:/bin", "MAKEFLAGS": "-j1",
                  "OMP_NUM_THREADS": "1"}, ["synthesis_stages.json"]


def discover_host_perf_targets(
    *, state_root: Path, run_id: str, core_key: str, config_path: Path,
    stage_config_path: Path, source_root: Path, discover_report_path: Path,
    perf_root: Path, repository_url: str, source_revision: str,
    config_sha256: str, perf_revision: str,
) -> HostPerfTargets:
    """Select every available compatible platform; never reuse a core-specific job."""
    contracts = contract_api()
    ContractError, load_core, resolve_job = (
        contracts.ContractError, contracts.load_core, contracts.resolve_job)
    state = Path(state_root).resolve(strict=True)
    perf = Path(perf_root).resolve(strict=True)
    source = Path(source_root).resolve(strict=True)
    raw = json.loads(Path(stage_config_path).read_bytes())
    core = load_core(raw)
    output = state / "host-perf" / run_id
    unavailable: list[dict[str, str]] = []
    selected: list[PerfTarget] = []
    for stage, target_id, template_path in _platform_rows(state, perf):
        if stage == "fpga_hardware":
            unavailable.append({"stage": stage, "target_id": target_id,
                                "reason": "core-only RTL has no board-level pin binding"})
            continue
        if template_path.is_symlink() or not template_path.is_file():
            unavailable.append({"stage": stage, "target_id": target_id,
                                "reason": "target profile is unavailable"})
            continue
        profile = json.loads(template_path.read_bytes())
        if profile.get("stage") != stage:
            raise ValueError("host Perf target stage differs from profile")
        reason = _available(profile)
        if reason:
            unavailable.append({"stage": stage, "target_id": target_id, "reason": reason})
            continue
        profile = dict(profile)
        profile["target_id"] = target_id
        if profile["backend"] == "yosys":
            profile["frontend"] = dict(profile["frontend"])
            profile["frontend"]["version"] = _yosys_version()
        profile["execution_limits"] = dict(profile["execution_limits"])
        if stage == "fpga_metrics":
            profile["execution_limits"]["wall_seconds"] = max(
                900, profile["execution_limits"]["wall_seconds"])
        derived_profile = output / f"{stage}-{target_id}-profile.json"
        _write_once(derived_profile, profile)
        try:
            job = resolve_job(core, stage=stage, source_revision=source_revision,
                              source_root=source, catalog=None,
                              defaults=profile["execution_defaults"],
                              request={"frontend": profile["frontend"]["name"],
                                       "frontend_version": profile["frontend"]["version"]},
                              consumer="perf").raw
        except ContractError as exc:
            unavailable.append({"stage": stage, "target_id": target_id,
                                "reason": f"neutral stage is unavailable: {exc.code}"})
            continue
        rtl = job["rtl_files"]
        if (job.get("design", {}).get("verilog_params")
                or job.get("tool_options", {}).get("flags")):
            unavailable.append({"stage": stage, "target_id": target_id,
                                "reason": "selected parameter or tool flag needs a reviewed command mapping"})
            continue
        port = profile["clock"]["port"]
        if not rtl or not _top_has_clock(source, rtl, job["top"], port):
            unavailable.append({"stage": stage, "target_id": target_id,
                                "reason": "selected top has no unique declared target clock"})
            continue
        job["clock_port"] = port
        assets = profile["assets"]
        constraint_asset = next((item for item in assets if item.get("role") == "constraint"), None)
        if constraint_asset is None:
            raise ValueError("host Perf target has no constraint")
        constraint = perf / constraint_asset["path"]
        if (constraint.is_symlink() or not constraint.is_file()
                or _sha(constraint) != constraint_asset["sha256"]):
            raise ValueError("host Perf target constraint changed")
        if stage == "fpga_metrics":
            argv, environment, expected = _fpga_command(perf, source, job, constraint, profile)
            tool_path = str(Path(sys.executable).resolve(strict=True))
        else:
            argv, environment, expected = _asic_command(perf, source, job)
            tool_path = "/usr/bin/docker"
        entry = {"config": str(Path(stage_config_path).resolve(strict=True)),
                 "target_profile": str(derived_profile), "source_root": str(source),
                 "target_root": str(perf), "tool_path": tool_path,
                 "argv": argv, "environment": environment,
                 "expected_outputs": expected}
        checked_files = [perf / "main.py", perf / "core" /
                         ("fpga.py" if stage == "fpga_metrics" else "asic.py")]
        checked_files.extend(_frontend_pins(profile))
        entry["staged_inputs"] = [
            {"source_path": str(path), "source_sha256": _sha(path),
             "scratch_path": f"host_pins/{index}-{path.name}"}
            for index, path in enumerate(checked_files)
        ]
        if isinstance(raw.get("preparation"), dict) and raw["preparation"].get("generator"):
            entry.update({"discovery_report": str(discover_report_path),
                          "discovery_report_sha256": _sha(discover_report_path),
                          "admitted_config_sha256": config_sha256})
        catalog = {"kind": "perf-phase1-catalog", "schema_version": "1.0.0",
                   "state_root": str(state / "perf-jobs"),
                   "selections": {f"{stage}:{target_id}": entry}}
        catalog_path = output / f"{stage}-{target_id}-catalog.json"
        _write_once(catalog_path, catalog)
        selection = {"kind": "processorci-perf-selection", "schema_version": "1.0.0",
                     "repository_url": repository_url, "source_revision": source_revision,
                     "config_sha256": config_sha256, "component_revision": perf_revision,
                     "stage_config_sha256": _sha(stage_config_path),
                     "catalog_path": str(catalog_path), "catalog_sha256": _sha(catalog_path),
                     "stage": stage, "target_id": target_id}
        selection_path = output / f"{stage}-{target_id}-selection.json"
        _write_once(selection_path, selection)
        selected.append(PerfTarget(stage, target_id, selection_path, _sha(selection_path)))
    inventory_path = output / "host-targets.json"
    _write_once(inventory_path, {"schema_version": 1,
                                 "targets": [{"stage": row.stage, "target_id": row.target_id,
                                              "selection_sha256": row.selection_sha256}
                                             for row in selected],
                                 "unavailable": unavailable})
    return HostPerfTargets(PerfTargetSet(inventory_path, _sha(inventory_path),
                                        tuple(selected)), tuple(unavailable))
