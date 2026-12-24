"""Normalize the two selected FPGA report formats without changing Perf receipts."""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
import hashlib
import io
import math
from pathlib import Path
import re
from typing import Mapping, Sequence


_SHA = re.compile(r"[0-9a-f]{64}\Z")
_DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")
_INTEGER = re.compile(r"[0-9]+\Z")
_REPORTS = {
    ("yosys", "colorlight_i9"): ("ecp5-nextpnr-csv", "reports/colorlight_i9_report.csv"),
    ("vivado", "digilent_nexys4_ddr"): ("vivado-2024-csv", "reports/digilent_nexys4_ddr_report.csv"),
}


def _decimal(value: str, name: str, *, positive: bool = False) -> Decimal:
    if not isinstance(value, str) or not _DECIMAL.fullmatch(value):
        raise ValueError(f"FPGA {name} has invalid units or number")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"FPGA {name} has invalid number") from exc
    if not number.is_finite() or (number <= 0 if positive else number < 0):
        raise ValueError(f"FPGA {name} is out of range")
    return number


def _integer(value: str, name: str) -> int:
    if not isinstance(value, str) or not _INTEGER.fullmatch(value):
        raise ValueError(f"FPGA {name} is not a count")
    return int(value)


def _rows(raw: bytes, header: tuple[str, ...]) -> list[tuple[str, ...]]:
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        actual = next(reader, None)
        rows = [tuple(row) for row in reader]
    except (UnicodeError, csv.Error) as exc:
        raise ValueError("FPGA report has invalid CSV encoding or syntax") from exc
    if actual != list(header) or not rows or any(len(row) != len(header) for row in rows):
        raise ValueError("FPGA report has unsupported CSV schema")
    return rows


def _ecp5(raw: bytes, *, target_mhz: Decimal) -> tuple[float, dict, dict]:
    rows = _rows(raw, ("Resource", "Used", "Available", "Utilization %"))
    names: set[str] = set()
    resources: dict[str, dict] = {}
    fmax: Decimal | None = None
    for name, used_text, available_text, percent_text in rows:
        if not re.fullmatch(r"[A-Z0-9_]+", name) or name in names:
            raise ValueError("FPGA ECP5 report has duplicate or invalid resource")
        names.add(name)
        if not percent_text.endswith("%"):
            raise ValueError("FPGA ECP5 report has invalid utilization unit")
        percent = _decimal(percent_text[:-1], f"{name} utilization")
        if name == "FMAX":
            reported_target = _decimal(used_text, "clock target", positive=True)
            fmax = _decimal(available_text, "achieved FMAX", positive=True)
            if (abs(reported_target - target_mhz) > Decimal("0.005")
                    or abs(percent - 100 * reported_target / fmax) > Decimal("0.02")):
                raise ValueError("FPGA ECP5 clock target or ratio differs from plan")
            continue
        used, available = _integer(used_text, name), _integer(available_text, name)
        if percent > 100 or (available == 0 and used > 0):
            raise ValueError("FPGA ECP5 utilization is impossible")
        computed = Decimal(100) * used / available if available else None
        if computed is not None and abs(computed - percent) > Decimal("0.51"):
            raise ValueError("FPGA ECP5 utilization disagrees with cell counts")
        resources[name] = {"used": used, "available": available, "unit": "cells"}
    if fmax is None or not {"TRELLIS_COMB", "TRELLIS_FF", "DP16KD"}.issubset(resources):
        raise ValueError("FPGA ECP5 report lacks required measurements")
    return float(fmax), resources, {"status": "unavailable", "reason": "no_power_report"}


def _vivado(raw: bytes, *, clock_port: str) -> tuple[float, dict, dict]:
    rows = _rows(raw, ("Type", "Name", "Value"))
    values: dict[tuple[str, str], str] = {}
    for kind, name, value in rows:
        key = kind, name
        if key in values:
            raise ValueError("FPGA Vivado report has duplicate measurements")
        values[key] = value
    expected = {("FMAX (MHz)", clock_port),
                *(("Resource", name) for name in (
                    "Total LUTs", "Logic LUTs", "LUTRAMs", "SRLs", "FFs",
                    "RAMB36", "RAMB18", "DSP Blocks")),
                ("Power", "Dynamic (W)"), ("Power", "Device Static (W)")}
    if set(values) != expected:
        raise ValueError("FPGA Vivado report has unsupported schema or clock")
    fmax = _decimal(values[("FMAX (MHz)", clock_port)], "achieved FMAX", positive=True)
    resources = {name: {"used": _integer(value, name), "unit": "cells"}
                 for (kind, name), value in values.items() if kind == "Resource"}
    power = {"status": "reported_vectorless_estimate",
             "dynamic_w": float(_decimal(values[("Power", "Dynamic (W)" )], "dynamic power")),
             "device_static_w": float(_decimal(values[("Power", "Device Static (W)" )], "static power"))}
    return float(fmax), resources, power


def normalize_selected_fpga_report(
    *, plan: Mapping, receipt: Mapping, artifacts: Sequence[tuple[str, str]],
    target_id: str, source_revision: str, stage_config_sha256: str,
) -> dict | None:
    """Return a pinned report measurement, or None for unselected report formats.

    Malformed evidence for a selected format raises ValueError. Report FMAX is
    kept distinct from an independently qualified board timing measurement.
    """
    if plan.get("stage") != "fpga_metrics" or receipt.get("status") != "succeeded":
        return None
    inputs = plan.get("input_receipt")
    if not isinstance(inputs, dict):
        raise ValueError("FPGA report has no input receipt")
    profile = inputs.get("target_profile")
    frontend = plan.get("frontend")
    if not isinstance(profile, dict) or not isinstance(frontend, dict):
        raise ValueError("FPGA report has no selected target profile")
    profile_frontend = profile.get("frontend")
    if not isinstance(profile_frontend, dict):
        raise ValueError("FPGA report has no selected target frontend")
    selected = _REPORTS.get((frontend.get("name"), profile.get("platform")))
    if selected is None:
        return None
    report_format, relative = selected
    if (profile.get("target_id") != target_id or profile.get("stage") != "fpga_metrics"
            or profile_frontend.get("name") != frontend.get("name")
            or plan.get("expected_outputs") != [relative]
            or receipt.get("exit_code") != 0):
        raise ValueError("FPGA report differs from selected target or native result")
    digest = inputs.get("profile_sha256")
    profile_path = inputs.get("profile_path")
    if (not isinstance(digest, str) or not _SHA.fullmatch(digest)
            or not isinstance(profile_path, str) or not Path(profile_path).is_absolute()
            or Path(profile_path).is_symlink() or not Path(profile_path).is_file()
            or hashlib.sha256(Path(profile_path).read_bytes()).hexdigest() != digest):
        raise ValueError("FPGA target profile changed after planning")
    snapshot = inputs.get("source_snapshot")
    if (not isinstance(snapshot, dict) or snapshot.get("source_revision") != source_revision
            or inputs.get("config_sha256") != stage_config_sha256):
        raise ValueError("FPGA report source or configuration identity changed")
    target_digest = plan.get("target_digest")
    job_id, plan_digest = plan.get("job_id"), plan.get("plan_digest")
    if any(not isinstance(value, str) or not _SHA.fullmatch(value)
           for value in (target_digest, job_id, plan_digest, stage_config_sha256)):
        raise ValueError("FPGA report has invalid target or job identity")
    clock = plan.get("clock")
    if (not isinstance(clock, dict) or clock != profile.get("clock")
            or not isinstance(clock.get("port"), str) or not clock["port"]
            or type(clock.get("period_ns")) not in (int, float)
            or not math.isfinite(clock["period_ns"]) or clock["period_ns"] <= 0):
        raise ValueError("FPGA report has mismatched clock target")
    requested = Decimal(1000) / Decimal(str(clock["period_ns"]))
    if not requested.is_finite() or requested <= 0:
        raise ValueError("FPGA report has invalid requested clock")
    if len(artifacts) != 1:
        raise ValueError("FPGA report has ambiguous native artifacts")
    report_path, report_sha256 = artifacts[0]
    if (Path(report_path).parts[-3:] != ("results", *Path(relative).parts)
            or not _SHA.fullmatch(report_sha256)):
        raise ValueError("FPGA report path or hash differs from selected output")
    raw = Path(report_path).read_bytes()
    if len(raw) > 2 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != report_sha256:
        raise ValueError("FPGA report changed after native receipt verification")
    if report_format == "ecp5-nextpnr-csv":
        achieved, resources, power = _ecp5(raw, target_mhz=requested)
    else:
        achieved, resources, power = _vivado(raw, clock_port=clock["port"])
    return {
        "kind": "processorci-fpga-measurement", "schema_version": "1.0.0",
        "status": "measured", "stage": "fpga_metrics", "target_id": target_id,
        "source_revision": source_revision, "stage_config_sha256": stage_config_sha256,
        "target_digest": target_digest, "target_profile_sha256": digest,
        "job_id": job_id, "plan_digest": plan_digest,
        "report_format": report_format,
        "raw_report": {"path": report_path, "sha256": report_sha256},
        "timing": {"status": "report_only_not_board_qualified", "clock_port": clock["port"],
                   "requested_mhz": float(requested), "reported_fmax_mhz": achieved},
        "resources": resources, "power": power,
    }
