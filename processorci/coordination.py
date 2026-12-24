"""Bounded, read-only workflow view shared by the CLI and optional MCP."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any

from processorci.registry import CoreRegistry
from processorci.results import RunStore
from processorci.scheduler import Plan


_RUN_ID = re.compile(r"[0-9a-f]{32}\Z")
_PLAN_ID = re.compile(r"[0-9a-f]{64}\Z")
_TARGET_FACTS = {
    "reset_pc", "reset_sequence", "memory_map", "memory_size",
    "image_loading", "clocks", "cycle_limit", "wall_timeout",
    "completion_observer", "host_transport",
}
_LOG_EXCERPT_BYTES = 4096
_MAX_ARTIFACT_BYTES = 64 * 1024 * 1024


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def _checked_file(path: Path, expected: str, *, excerpt: bool = False,
                  maximum: int | None = None) -> tuple[int, bytes] | None:
    if path.is_symlink() or not path.is_file():
        return None
    if maximum is not None and path.stat().st_size > maximum:
        return None
    digest = hashlib.sha256()
    size = 0
    prefix = bytearray()
    with path.open("rb") as stream:
        while chunk := stream.read(64 * 1024):
            digest.update(chunk)
            size += len(chunk)
            if excerpt and len(prefix) < _LOG_EXCERPT_BYTES:
                prefix.extend(chunk[:_LOG_EXCERPT_BYTES - len(prefix)])
            if maximum is not None and size > maximum:
                return None
    return (size, bytes(prefix)) if digest.hexdigest() == expected else None


def _last(receipt: dict, stage: str) -> dict | None:
    return next((row for row in reversed(receipt["attempts"])
                 if row["stage"] == stage), None)


def _owner(reason: str) -> str:
    name = reason.split(":", 1)[0]
    if name in _TARGET_FACTS or name == "target":
        return "processorci_target"
    if name in {"package", "image", "reference"}:
        return "tests"
    if name in {"source", "discover"}:
        return "discover"
    if name in {"wrapper", "bus"}:
        return "wrapper"
    if name in {"perf", "asic", "fpga_metrics", "fpga_hardware"}:
        return "perf"
    return "unclassified"


def _git(root: Path, *args: str) -> str | None:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                            text=True, check=False, timeout=10)
    return result.stdout.strip() if result.returncode == 0 else None


def _component_pin(repository: Path, provider: str) -> str | None:
    row = _git(repository, "ls-files", "--stage", "--", f"components/{provider}")
    if row is None:
        return None
    match = re.fullmatch(r"160000 ([0-9a-f]{40}) 0\tcomponents/" + provider, row)
    return match.group(1) if match else None


class CoordinationService:
    """Read saved identities and identify the existing specialist that owns a gap."""

    def __init__(self, state_root: Path, repository_root: Path):
        self.state = Path(state_root).resolve()
        self.repository = Path(repository_root).resolve()

    def _run(self, run_id: str) -> dict:
        if not _RUN_ID.fullmatch(run_id):
            raise ValueError("run ID is invalid")
        path = self.state / "runs" / run_id / "receipt.json"
        if (path.is_symlink() or path.parent.is_symlink() or not path.is_file()
                or not path.resolve(strict=True).is_relative_to(self.state / "runs")):
            raise ValueError("run receipt is unavailable")
        receipt = RunStore(self.state).get_run(run_id)
        if (receipt.get("schema_version") != 1 or receipt.get("run_id") != run_id
                or not isinstance(receipt.get("attempts"), list)
                or not isinstance(receipt.get("artifacts"), list)
                or not isinstance(receipt.get("component_pins"), dict)):
            raise ValueError("run receipt is malformed")
        return receipt

    def inspect_core(self, core_key: str) -> dict:
        entry = CoreRegistry(self.state / "registry.json").get(core_key)
        if entry is None:
            raise ValueError("core is not tracked")
        recent = []
        for path in (self.state / "runs").glob("*/receipt.json"):
            if (not _RUN_ID.fullmatch(path.parent.name) or path.is_symlink()
                    or path.parent.is_symlink()
                    or not path.is_file()):
                continue
            row = json.loads(path.read_bytes())
            if row.get("core_key") == core_key and row.get("run_id") == path.parent.name:
                recent.append((row.get("started_at_ns", 0), row["run_id"],
                               row.get("status")))
        recent.sort(reverse=True)
        return {"schema_version": 1, "core_key": core_key, "registry": entry,
                "recent_runs": [{"run_id": run_id, "status": status}
                                for _, run_id, status in recent[:3]]}

    def inspect_run(self, run_id: str) -> dict:
        receipt = self._run(run_id)
        cases = receipt.get("summary", {}).get("cases", {})
        if not isinstance(cases, dict):
            raise ValueError("run case summary is malformed")
        targets = receipt.get("summary", {}).get("perf_targets", {})
        if not isinstance(targets, dict):
            raise ValueError("run target summary is malformed")
        stages = []
        for attempt in receipt["attempts"]:
            details = attempt.get("details", {})
            stages.append({"attempt_id": attempt["attempt_id"],
                           "stage": attempt["stage"], "status": attempt["status"],
                           "target_id": details.get("target_id") if isinstance(details, dict) else None,
                           "case_id": details.get("case_id") if isinstance(details, dict) else None})
        fact = _last(receipt, "target_facts")
        return {"schema_version": 1, "run_id": run_id,
                "core_key": receipt["core_key"], "branch": receipt["branch"],
                "source_sha": receipt["source_sha"],
                "config_digest": receipt["config_digest"],
                "component_pins": receipt["component_pins"],
                "target_digest": receipt.get("target_digest"),
                "package_count": len(receipt.get("package_digests", {})),
                "status": receipt["status"], "stages": stages[:256],
                "stages_truncated": len(stages) > 256,
                "case_statuses": dict(Counter(row.get("status") for row in cases.values()
                                              if isinstance(row, dict))),
                "perf_targets": {key: row.get("status") for key, row in sorted(targets.items())},
                "target_facts_digest": (fact.get("details", {}).get("digest")
                                        if fact else None),
                "raw_logs_available": receipt.get("raw_logs_available"),
                "raw_artifacts_available": receipt.get("raw_artifacts_available")}

    def inspect_plan(self, plan_id: str) -> dict:
        if not _PLAN_ID.fullmatch(plan_id):
            raise ValueError("plan ID is invalid")
        path = self.state / "plans" / f"{plan_id}.json"
        if (path.is_symlink() or not path.is_file()
                or not path.resolve(strict=True).is_relative_to(self.state / "plans")):
            raise ValueError("plan is unavailable")
        plan = Plan.from_dict(json.loads(path.read_bytes()))
        if plan.plan_id != plan_id:
            raise ValueError("plan identity changed")
        return {"schema_version": 1, "plan_id": plan_id,
                "job_count": len(plan.jobs), "truncated": len(plan.jobs) > 128,
                "jobs": [{"job_id": job.job_id, "name": job.name,
                          "stage": job.stage, "target_id": job.target_id,
                          "dependencies": list(job.dependencies),
                          "resources": job.resources.as_dict()}
                         for job in plan.jobs[:128]]}

    def list_unresolved(self, run_id: str) -> dict:
        receipt = self._run(run_id)
        rows: dict[tuple[str, str], dict] = {}

        def add(owner: str, key: str, status: str, case_id: str | None = None) -> None:
            row = rows.setdefault((owner, key), {"owner": owner, "key": key,
                                                 "status": status, "affected_cases": 0,
                                                 "case_examples": []})
            if case_id is not None:
                row["affected_cases"] += 1
                if len(row["case_examples"]) < 5:
                    row["case_examples"].append(case_id)

        facts = _last(receipt, "target_facts")
        if facts is not None:
            for name, fact in sorted(facts.get("details", {}).get("facts", {}).items()):
                status = fact.get("status") if isinstance(fact, dict) else None
                if status != "verified":
                    add("processorci_target", name, status or "unknown")
        inspector = _last(receipt, "inspector")
        if inspector is not None and inspector["status"] != "passed":
            add("inspector", "checked_isa", inspector["status"])
        cases = receipt.get("summary", {}).get("cases", {})
        if not cases:
            tests = _last(receipt, "tests")
            cases = {row["case_id"]: row for row in tests.get("details", {}).get(
                "case_outcomes", [])} if tests else {}
        for case_id, case in sorted(cases.items()):
            if case.get("status") == "passed":
                continue
            for reason in sorted(set(case.get("reasons", []))):
                add(_owner(reason), reason, case.get("status", "blocked"), case_id)
        for attempt in receipt["attempts"]:
            stage = attempt["stage"]
            if attempt["status"] not in {"failed", "blocked", "unsupported", "crashed"}:
                continue
            if stage in {"discover", "wrapper"} or stage.startswith("perf_"):
                owner = "perf" if stage.startswith("perf_") else stage
                target = attempt.get("details", {}).get("target_id")
                add(owner, f"{stage}:{target}" if target else stage,
                    attempt["status"])
        ordered = [rows[key] for key in sorted(rows)]
        return {"schema_version": 1, "run_id": run_id,
                "requirements": ordered[:256], "truncated": len(ordered) > 256}

    def plan_work(self, run_id: str, *, offset: int = 0, limit: int = 128) -> dict:
        """Page the entire saved Tests selection without changing its membership."""
        if (type(offset) is not int or offset < 0 or type(limit) is not int
                or not 1 <= limit <= 128):
            raise ValueError("work view page is invalid")
        receipt = self._run(run_id)
        tests = _last(receipt, "tests")
        selected = tests.get("details", {}).get("case_outcomes", []) if tests else []
        if not isinstance(selected, list) or len(selected) > 10000:
            raise ValueError("saved Tests selection is malformed")
        cases = []
        seen = set()
        for row in selected:
            if (not isinstance(row, dict) or not isinstance(row.get("case_id"), str)
                    or row["case_id"] in seen or not isinstance(row.get("status"), str)
                    or not isinstance(row.get("reasons", []), list)):
                raise ValueError("saved Tests case is malformed or duplicated")
            seen.add(row["case_id"])
            cases.append({"case_id": row["case_id"], "family": row.get("family"),
                          "status": row["status"],
                          "reasons": row.get("reasons", []),
                          "owners": sorted({_owner(reason) for reason in row.get("reasons", [])})})
        cases.sort(key=lambda row: row["case_id"])
        discovery = _last(receipt, "discover")
        target = _last(receipt, "target_facts")
        identity = {"run_id": run_id, "source_sha": receipt["source_sha"],
                    "config_digest": receipt["config_digest"],
                    "component_pins": receipt["component_pins"],
                    "target_digest": receipt.get("target_digest"),
                    "package_digests": receipt.get("package_digests", {}),
                    "selected_cases": [row["case_id"] for row in cases]}
        return {"schema_version": 1, "run_id": run_id,
                "work_view_digest": _digest(identity),
                "selected_case_count": len(cases), "offset": offset, "limit": limit,
                "next_offset": min(offset + limit, len(cases))
                if offset + limit < len(cases) else None,
                "cases": cases[offset:offset + limit],
                "target_fact_statuses": {
                    name: value.get("status") for name, value in sorted(
                        target.get("details", {}).get("facts", {}).items())
                } if target else {},
                "discover_alternatives": (discovery.get("details", {}).get(
                    "candidate_top_modules", [])[:32] if discovery else []),
                "requirements": self.list_unresolved(run_id)["requirements"]}

    def collect_evidence(self, run_id: str, attempt_id: str) -> dict:
        if not _RUN_ID.fullmatch(attempt_id):
            raise ValueError("attempt ID is invalid")
        receipt = self._run(run_id)
        rows = [row for row in receipt["attempts"] if row["attempt_id"] == attempt_id]
        if len(rows) != 1:
            raise ValueError("stage attempt is unavailable")
        row = rows[0]
        details = row.get("details", {})
        selected = {key: details[key] for key in (
            "reason", "first_diagnostic", "target_id", "case_id", "status",
            "source_revision", "config_sha256", "candidate_sha256",
            "report_sha256", "catalog_sha256", "digest") if key in details}
        streams = {}
        for stream in ("stdout", "stderr"):
            ref = row[stream]
            relative = f"logs/{attempt_id}/{stream}.log"
            path = self.state / "runs" / run_id / relative
            if receipt.get("raw_logs_available") and ref.get("path") == relative:
                if (path.is_symlink() or not path.is_file()
                        or not path.resolve(strict=True).is_relative_to(
                            self.state / "runs" / run_id / "logs")):
                    raise ValueError("retained log is missing or unsafe")
                checked = _checked_file(path, ref["sha256"], excerpt=True)
                if checked is None or checked[0] != ref["bytes"]:
                    raise ValueError("retained log digest changed")
                size, prefix = checked
                streams[stream] = {"available": True, "sha256": ref["sha256"],
                                   "bytes": size,
                                   "excerpt": prefix.decode("utf-8", "replace"),
                                   "truncated": size > _LOG_EXCERPT_BYTES}
            else:
                streams[stream] = {"available": False, "sha256": ref["sha256"],
                                   "bytes": ref["bytes"]}
        return {"schema_version": 1, "run_id": run_id, "attempt_id": attempt_id,
                "stage": row["stage"], "status": row["status"],
                "details_sha256": _digest(details), "details": selected,
                "streams": streams}

    def compare(self, old_id: str, new_id: str) -> dict:
        self._run(old_id)
        self._run(new_id)
        return RunStore(self.state).compare_runs(old_id, new_id)

    def _admitted_config(self, receipt: dict) -> Path | None:
        entry = CoreRegistry(self.state / "registry.json").get(receipt["core_key"])
        selected = entry.get("config") if isinstance(entry, dict) else None
        if (not isinstance(selected, dict)
                or selected.get("digest") != receipt["config_digest"]):
            return None
        relative = Path(selected.get("path", ""))
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            return None
        path = self.state / relative
        if (path.is_symlink() or not path.is_file()
                or not path.resolve(strict=True).is_relative_to(self.state)
                or _checked_file(path, receipt["config_digest"],
                                 maximum=_MAX_ARTIFACT_BYTES) is None):
            return None
        return path

    def _selected_source(self, receipt: dict) -> Path | None:
        stage = _last(receipt, "source")
        selected = stage.get("details", {}).get("checkout") if stage else None
        if not isinstance(selected, str):
            return None
        path = Path(selected)
        if (not path.is_absolute() or path.is_symlink() or not path.is_dir()
                or not path.resolve(strict=True).is_relative_to(
                    self.state / "repositories" / "sources")):
            return None
        if (_git(path, "rev-parse", "HEAD") != receipt["source_sha"]
                or _git(path, "status", "--porcelain", "--untracked-files=all") != ""):
            return None
        return path

    def _artifact_path(self, run_id: str, artifact: dict) -> Path | None:
        artifact_id = artifact.get("artifact_id")
        if not isinstance(artifact_id, str) or not _RUN_ID.fullmatch(artifact_id):
            return None
        if artifact.get("path") != f"artifacts/{artifact_id}/data":
            return None
        path = self.state / "runs" / run_id / artifact["path"]
        if (not path.resolve(strict=False).is_relative_to(
                self.state / "runs" / run_id / "artifacts")
                or _checked_file(path, artifact.get("sha256", ""),
                                 maximum=_MAX_ARTIFACT_BYTES) is None):
            return None
        return path

    def specialist_context(self, run_id: str, provider: str,
                           target_id: str | None = None) -> dict:
        """Name a pinned existing specialist MCP without duplicating its tools."""
        if provider not in {"discover", "wrapper", "perf"}:
            raise ValueError("specialist provider is unsupported")
        receipt = self._run(run_id)
        pin = receipt["component_pins"].get(provider)
        if not isinstance(pin, str) or not re.fullmatch(r"[0-9a-f]{40}", pin):
            raise ValueError("specialist component pin is absent")
        result = {"schema_version": 1, "run_id": run_id,
                  "provider": provider, "component_revision": pin,
                  "source_sha": receipt["source_sha"],
                  "config_digest": receipt["config_digest"],
                  "status": "unsupported", "reason": "no_selected_specialist_context"}
        if provider == "discover":
            stage = _last(receipt, "discover")
            if stage is not None and stage["status"] != "passed":
                reports = [row for row in receipt["artifacts"]
                           if row["stage"] == "discover" and row["name"] == "report.json"]
                report = self._artifact_path(run_id, reports[0]) if len(reports) == 1 else None
                source = self._selected_source(receipt)
                details = stage.get("details", {})
                if (report is not None and source is not None
                        and reports[0]["sha256"] == details.get("report_sha256")
                        and receipt["source_sha"] == details.get("source_revision")):
                    result.update(status="available", reason=None,
                                  report_artifact_id=reports[0]["artifact_id"],
                                  report_sha256=reports[0]["sha256"],
                                  report_path=str(report), source_root=str(source),
                                  mcp_module="processor_discover.repair_mcp")
                else:
                    result["reason"] = "retained_report_or_clean_source_unavailable"
            elif stage is not None:
                result["reason"] = "discover_successful_report_mcp_view_unavailable"
        elif provider == "wrapper":
            stage = _last(receipt, "wrapper")
            config = self._admitted_config(receipt)
            source = self._selected_source(receipt)
            discover = _last(receipt, "discover")
            if (config is not None and source is not None and discover is not None
                    and discover["status"] == "passed"):
                from processorci.workflow import _frontend
                frontend = _frontend(config)
                config_object = json.loads(config.read_bytes())
                preparation = config_object.get("preparation")
                generated = (isinstance(preparation, dict)
                             and isinstance(preparation.get("generator"), dict))
                report = None
                if generated:
                    reports = [row for row in receipt["artifacts"]
                               if row.get("stage") == "discover"
                               and row.get("name") == "report.json"
                               and row.get("sha256") == discover.get("details", {}).get(
                                   "report_sha256")]
                    report = (self._artifact_path(run_id, reports[0])
                              if len(reports) == 1 else None)
                details = stage.get("details", {}) if stage else {}
                candidate_sha = details.get("candidate_sha256")
                recorded = candidate_sha is not None
                if (frontend in {"verilator", "ghdl"}
                        and (not generated or report is not None)
                        and (not recorded or (
                            details.get("source_revision") == receipt["source_sha"]
                            and details.get("config_sha256") == receipt["config_digest"]
                            and details.get("component_revision") == pin
                            and details.get("frontend") == frontend
                            and isinstance(candidate_sha, str)
                            and re.fullmatch(r"[0-9a-f]{64}", candidate_sha)))):
                    result.update(status="available", reason=None,
                                  config_path=str(config), source_root=str(source),
                                  frontend=frontend,
                                  discovery_report_path=str(report) if report else None,
                                  candidate_sha256=candidate_sha if recorded else None,
                                  parent_wrapper_status=stage["status"] if stage else "not_started",
                                  mcp_module="core.workflow_mcp",
                                  state_requirement="new_private_state_from_admitted_config")
                else:
                    result["reason"] = "frontend_publication_or_wrapper_pin_unavailable"
            else:
                result["reason"] = "admitted_config_clean_source_or_discover_unavailable"
        else:
            candidates = [row for row in receipt["attempts"]
                          if row["stage"].startswith("perf_")
                          and row["stage"] != "perf"
                          and row.get("details", {}).get("target_id") == target_id]
            if target_id is None or not candidates:
                result["reason"] = "select_one_retained_perf_target"
            else:
                row = candidates[-1]
                details = row.get("details", {})
                argv = details.get("argv", [])
                if (isinstance(argv, list) and "--catalog" in argv
                        and argv.index("--catalog") + 1 < len(argv)):
                    catalog = Path(argv[argv.index("--catalog") + 1])
                    expected = details.get("catalog_sha256")
                    if (catalog.is_absolute() and catalog.is_file()
                            and not catalog.is_symlink()
                            and catalog.resolve(strict=True).is_relative_to(self.state)
                            and isinstance(expected, str)
                            and _checked_file(catalog, expected,
                                              maximum=_MAX_ARTIFACT_BYTES) is not None):
                        result.update(status="available", reason=None,
                                      target_id=target_id, catalog_sha256=expected,
                                      catalog_path=str(catalog),
                                      mcp_module="mcp_server")
                    else:
                        result["reason"] = "perf_catalog_missing_or_changed"
        component = self.repository / "components" / provider
        if result["status"] == "available":
            if (_component_pin(self.repository, provider) != pin
                    or _git(component, "rev-parse", "HEAD") != pin):
                result.update(status="blocked", reason="specialist_pin_not_materialized")
        return result
