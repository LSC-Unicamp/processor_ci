"""Drive Wrapper's bounded public workflow without upgrading its oracle claim."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence


_STEPS = (
    "inspect-project", "inspect-interface", "detect-bus", "list-adapters",
    "select-adapter", "propose-connections", "render-wrapper", "import-wrapper",
    "compile-wrapper", "validate-wrapper",
)


@dataclass(frozen=True)
class WrapperStep:
    operation: str
    status: str
    record_id: str | None
    json_path: str | None
    stdout_path: str
    stderr_path: str
    argv: tuple[str, ...]
    return_code: int | None


@dataclass(frozen=True)
class WrapperHandoff:
    status: str
    qualification: str
    reason: str
    source_revision: str
    config_sha256: str
    component_revision: str
    frontend: str
    profile: str | None
    candidate_id: str | None
    candidate_artifact: str | None
    candidate_sha256: str | None
    state_dir: str
    steps: tuple[WrapperStep, ...]
    required_suite: tuple[str, ...] = ()
    completed_suite: tuple[str, ...] = ()
    missing_suite: tuple[str, ...] = ()
    imported_bundle_sha256: str | None = None
    imported_helpers: tuple[dict[str, str], ...] = ()

    def as_dict(self) -> dict:
        data = asdict(self)
        data["steps"] = [asdict(step) | {"argv": list(step.argv)} for step in self.steps]
        return data


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_revision(root: Path) -> str:
    proc = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
                          capture_output=True, text=True, timeout=10, check=False)
    value = proc.stdout.strip()
    if proc.returncode or len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Wrapper source or component has no exact Git revision")
    return value


def _run_process(argv: tuple[str, ...], *, cwd: Path, env: dict[str, str],
                 timeout_seconds: int) -> tuple[int | None, bytes, bytes]:
    try:
        proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                start_new_session=True)
    except OSError as exc:
        return None, b"", f"ProcessorCI: cannot start Wrapper CLI: {exc}\n".encode()
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        stdout, stderr = proc.communicate()
        return None, stdout, stderr + b"\nProcessorCI: Wrapper step timed out.\n"
    return proc.returncode, stdout, stderr


def _record_json(raw: bytes, operation: str) -> dict:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"{operation} did not return one JSON object") from exc
    if not isinstance(value, dict) or not isinstance(value.get("status"), str):
        raise ValueError(f"{operation} returned an invalid result")
    return value


def run_wrapper_workflow(
    *,
    config_path: Path,
    source_root: Path,
    component_root: Path,
    output_root: Path,
    frontend: str,
    stage: str = "validation",
    expected_source_revision: str | None = None,
    expected_config_sha256: str | None = None,
    timeout_seconds: int = 240,
    command: Sequence[str] | None = None,
    extra_python_paths: Sequence[Path] = (),
    discover_report_path: Path | None = None,
    import_bundle_path: Path | None = None,
) -> WrapperHandoff:
    """Run the deterministic path and report only fixed-fixture behavior evidence.

    The output root is exclusive and owner-only. Every CLI step's exact JSON,
    stdout and stderr are saved even if a later operation cannot proceed.
    """
    config_path = Path(config_path).resolve(strict=True)
    source_root = Path(source_root).resolve(strict=True)
    component_root = Path(component_root).resolve(strict=True)
    output_root = Path(output_root).absolute()
    if frontend not in {"verilator", "ghdl"} or timeout_seconds <= 0:
        raise ValueError("frontend must be verilator or ghdl with a positive timeout")
    if not config_path.is_file() or not source_root.is_dir() or not component_root.is_dir():
        raise ValueError("config, source root and Wrapper component must exist")
    source_revision = _git_revision(source_root)
    component_revision = _git_revision(component_root)
    config_sha256 = _sha256(config_path)
    if expected_source_revision is not None and expected_source_revision != source_revision:
        raise ValueError("selected source revision changed before Wrapper")
    if expected_config_sha256 is not None and expected_config_sha256 != config_sha256:
        raise ValueError("admitted Discover config changed before Wrapper")
    if discover_report_path is not None:
        discover_report_path = Path(discover_report_path)
        if discover_report_path.is_symlink() or not discover_report_path.is_file():
            raise ValueError("admitted Discover report is unavailable")
        discover_report_path = discover_report_path.resolve(strict=True)
    if import_bundle_path is not None:
        import_bundle_path = Path(import_bundle_path)
        if import_bundle_path.is_symlink() or not import_bundle_path.is_dir():
            raise ValueError("supplied wrapper bundle is unavailable")
        import_bundle_path = import_bundle_path.resolve(strict=True)
    output_root.mkdir(mode=0o700, parents=True, exist_ok=False)
    state = output_root / "state"
    state.mkdir(mode=0o700)
    step_dir = state / "processorci_steps"
    step_dir.mkdir(mode=0o700)
    roots = [*(str(Path(path).resolve(strict=True)) for path in extra_python_paths),
             str(component_root)]
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(roots)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(output_root / "pycache")
    prefix = tuple(command or (sys.executable, "-m", "core.workflow_cli"))
    steps: list[WrapperStep] = []
    profile: str | None = None
    candidate_id: str | None = None
    candidate_artifact: str | None = None
    candidate_sha256: str | None = None
    qualification = "none"
    required_suite: tuple[str, ...] = ()
    completed_suite: tuple[str, ...] = ()
    missing_suite: tuple[str, ...] = ()
    imported_bundle_sha256: str | None = None
    imported_helpers: tuple[dict[str, str], ...] = ()

    def finish(status: str, reason: str) -> WrapperHandoff:
        return WrapperHandoff(
            status=status, qualification=qualification, reason=reason,
            source_revision=source_revision, config_sha256=config_sha256,
            component_revision=component_revision, frontend=frontend, profile=profile,
            candidate_id=candidate_id, candidate_artifact=candidate_artifact,
            candidate_sha256=candidate_sha256, state_dir=str(state), steps=tuple(steps),
            required_suite=required_suite, completed_suite=completed_suite,
            missing_suite=missing_suite,
            imported_bundle_sha256=imported_bundle_sha256,
            imported_helpers=imported_helpers,
        )

    def call(operation: str, *args: str) -> dict | None:
        index = len(steps)
        argv = prefix + (operation, "--state-dir", str(state), *args)
        code, stdout, stderr = _run_process(argv, cwd=output_root, env=env,
                                            timeout_seconds=timeout_seconds)
        stem = f"{index:02d}-{operation}"
        stdout_path = step_dir / f"{stem}.stdout.log"
        stderr_path = step_dir / f"{stem}.stderr.log"
        stdout_path.write_bytes(stdout)
        stderr_path.write_bytes(stderr)
        record_path: Path | None = None
        try:
            record = _record_json(stdout, operation)
            record_path = step_dir / f"{stem}.json"
            record_path.write_bytes(stdout)
        except ValueError:
            record = {"status": "invalid_result"}
        steps.append(WrapperStep(
            operation=operation, status=record["status"],
            record_id=record.get("id") if isinstance(record.get("id"), str) else None,
            json_path=str(record_path) if record_path else None,
            stdout_path=str(stdout_path), stderr_path=str(stderr_path),
            argv=argv, return_code=code,
        ))
        if code != 0 or record["status"] in {"input_error", "invalid_result"}:
            return None
        return record

    project = call("inspect-project", "--config", str(config_path),
                   "--source-root", str(source_root), "--frontend", frontend,
                   "--stage", stage,
                   *(("--discovery-report", str(discover_report_path))
                     if discover_report_path else ()))
    if project is None or project.get("status") != "inspected":
        return finish("failed", "Wrapper could not inspect the selected neutral job")
    if (project.get("source_revision") != source_revision
            or project.get("config_sha256") != config_sha256):
        return finish("failed", "Wrapper project pins differ from selected inputs")
    source_hashes = project.get("source_hashes")
    if (not isinstance(source_hashes, list) or not source_hashes
            or not isinstance(source_hashes[0], list) or len(source_hashes[0]) != 2
            or not isinstance(source_hashes[0][1], str)):
        return finish("failed", "Wrapper project has no selected source digest")
    selected_source_sha256 = source_hashes[0][1]
    if not isinstance(project.get("id"), str):
        return finish("failed", "Wrapper project has no record ID")

    if import_bundle_path is not None:
        # Supplied HDL is an executable artifact. Core-port detection and
        # generated binding admission belong to the rendering route only.
        imported = call("validate-imported", "--project-id", project["id"],
                        "--bundle-dir", str(import_bundle_path))
        if imported is None:
            return finish("failed", "supplied Wrapper validation could not run")
        if (imported.get("project_id") != project["id"]
                or imported.get("source_revision") != source_revision
                or imported.get("config_sha256") != config_sha256
                or imported.get("selected_source_hashes") != source_hashes):
            return finish("failed", "imported Wrapper validation identity differs")
        imported_bundle_sha256 = imported.get("imported_bundle_sha256")
        candidate_sha256 = imported.get("candidate_sha256")
        records = imported.get("imported_files")
        if (not isinstance(imported_bundle_sha256, str) or len(imported_bundle_sha256) != 64
                or not isinstance(candidate_sha256, str) or len(candidate_sha256) != 64
                or not isinstance(records, list) or not records):
            return finish("failed", "imported Wrapper byte receipt is incomplete")
        entry = imported.get("imported_file")
        if (any(not isinstance(row, dict) or not isinstance(row.get("path"), str)
                or not isinstance(row.get("sha256"), str)
                or not isinstance(row.get("size"), int) for row in records)
                or len({row["path"] for row in records}) != len(records)
                or hashlib.sha256(json.dumps(records, sort_keys=True,
                                             separators=(",", ":")).encode()).hexdigest()
                != imported_bundle_sha256):
            return finish("failed", "imported Wrapper bundle receipt differs")
        selected = {row.get("path"): row for row in records if isinstance(row, dict)}
        if entry not in selected or selected[entry].get("sha256") != candidate_sha256:
            return finish("failed", "imported Wrapper entry receipt differs")
        for relative, row in selected.items():
            path = import_bundle_path / relative
            if (not isinstance(relative, str) or path.is_symlink() or not path.is_file()
                    or not path.resolve().is_relative_to(import_bundle_path)
                    or _sha256(path) != row.get("sha256")
                    or path.stat().st_size != row.get("size")):
                return finish("failed", "imported Wrapper file differs after validation")
        candidate_artifact = str((import_bundle_path / entry).resolve())
        imported_helpers = tuple({"path": relative, "sha256": row["sha256"],
                                  "artifact": str((import_bundle_path / relative).resolve())}
                                 for relative, row in selected.items() if relative != entry)
        profile = imported.get("profile")
        profiles = {"wishbone-classic-external32-single": "single_shared",
                    "wishbone-classic-external32-dual": "dual_separate"}
        expected_backing = profiles.get(profile)
        if expected_backing is None or imported.get("memory_backing", "single_shared") != expected_backing:
            return finish("failed", "imported Wrapper external profile differs")
        fields = ("required_suite", "completed_suite", "missing_suite")
        suites = [imported.get(key) for key in fields]
        if any(not isinstance(items, list) or not all(isinstance(item, str) for item in items)
               for items in suites):
            return finish("failed", "imported Wrapper workload receipt is malformed")
        required_suite, completed_suite, missing_suite = map(tuple, suites)
        if (required_suite != ("selected_source_and_wrapper_integrity",
                               "selected_core_compilation",
                               "selected_core_execution_behavior",
                               "adapter_protocol_behavior")
                or set(completed_suite) | set(missing_suite) != set(required_suite)
                or set(completed_suite) & set(missing_suite)):
            return finish("failed", "imported Wrapper workload coverage differs")
        if imported["status"] == "behavior_pass":
            if not missing_suite:
                processor = imported.get("processor_workload")
                protocol = imported.get("protocol_workload")
                scope = imported.get("qualification_scope")
                workload_sha256 = _sha256(component_root / "core" / "workloads" /
                                          "rv32i_load_store_completion.json")
                if (imported.get("qualification_status") != "fully_qualified"
                        or not isinstance(processor, dict) or processor.get("status") != "pass"
                        or processor.get("workload_id") != "rv32i-load-store-completion-v1"
                        or not isinstance(protocol, dict) or protocol.get("status") != "pass"
                        or protocol.get("workload_id") !=
                        "adapter/external-wishbone32/delayed-response-v1"
                        or not isinstance(scope, dict)
                        or scope.get("config_sha256") != config_sha256
                        or scope.get("source_revision") != source_revision
                        or scope.get("source_hashes") != source_hashes
                        or scope.get("candidate_sha256") != candidate_sha256
                        or scope.get("imported_bundle_sha256") != imported_bundle_sha256
                        or scope.get("frontend") != frontend
                        or scope.get("profile") != profile
                        or scope.get("memory_backing", "single_shared") != expected_backing
                        or scope.get("processor_workload_id") != processor["workload_id"]
                        or scope.get("processor_workload_sha256") != workload_sha256
                        or imported.get("processor_workload_sha256") != workload_sha256
                        or scope.get("protocol_workload_id") != protocol["workload_id"]):
                    return finish("failed", "imported Wrapper workload identity differs")
                qualification = "fully_qualified"
                return finish("qualified", "both imported Wrapper workloads passed")
            qualification = "processor_workload_only"
            return finish("behavior_only", str(imported.get("reason") or "processor workload passed"))
        if imported["status"] == "unsupported":
            qualification = "compiled_only"
            return finish("unsupported", str(imported.get("reason") or "behavioral oracle unavailable"))
        return finish("failed", str(imported.get("reason") or "imported Wrapper workload failed"))

    interface = call("inspect-interface", "--project-id", project["id"])
    if interface is None:
        return finish("failed", "Wrapper interface inspection failed")
    if interface.get("status") != "ok":
        return finish("unsupported", str(interface.get("reason") or "interface is unsupported"))
    if not isinstance(interface.get("id"), str):
        return finish("failed", "Wrapper interface has no record ID")

    detected = call("detect-bus", "--interface-id", interface["id"])
    if detected is None:
        return finish("failed", "Wrapper bus detection failed")
    if detected.get("status") != "identified":
        return finish("unsupported", str(detected.get("reason") or "bus was not identified"))
    profile = detected.get("profile") if isinstance(detected.get("profile"), str) else None
    if not profile or not isinstance(detected.get("id"), str):
        return finish("failed", "Wrapper detection has no profile or record ID")

    listed = call("list-adapters", "--detection-id", detected["id"])
    if listed is None:
        return finish("failed", "Wrapper adapter listing failed")
    adapters = listed.get("adapters")
    if listed.get("status") != "available" or not isinstance(adapters, list):
        return finish("unsupported", "no adapter is available for the detected profile")
    if len(adapters) != 1 or not isinstance(adapters[0], dict) or not isinstance(adapters[0].get("adapter_id"), str):
        return finish("unsupported", "adapter selection is ambiguous")

    selected = call("select-adapter", "--detection-id", detected["id"],
                    "--adapter-id", adapters[0]["adapter_id"])
    if selected is None or selected.get("status") != "selected_for_binding" or not isinstance(selected.get("id"), str):
        return finish("failed", "Wrapper adapter selection failed")
    binding = call("propose-connections", "--selection-id", selected["id"])
    if binding is None or binding.get("status") != "admitted_for_render" or not isinstance(binding.get("id"), str):
        return finish("failed", "Wrapper deterministic binding was not admitted")
    candidate = call("render-wrapper", "--binding-id", binding["id"])
    if candidate is None or candidate.get("status") != "rendered_unvalidated" or not isinstance(candidate.get("id"), str):
        return finish("failed", "Wrapper rendering failed")
    candidate_id = candidate["id"]
    artifact_name = candidate.get("artifact")
    candidate_sha256 = candidate.get("sha256")
    if not isinstance(artifact_name, str) or not artifact_name.startswith("artifacts/") or not isinstance(candidate_sha256, str):
        return finish("failed", "Wrapper candidate artifact is not pinned")
    artifact = state / artifact_name
    if artifact.is_symlink() or not artifact.is_file() or not artifact.resolve().is_relative_to(state.resolve()):
        return finish("failed", "Wrapper candidate artifact is unavailable")
    if _sha256(artifact) != candidate_sha256:
        return finish("failed", "Wrapper candidate artifact digest differs")
    candidate_artifact = str(artifact.resolve())
    compiled = call("compile-wrapper", "--candidate-id", candidate_id)
    if compiled is None or compiled.get("status") != "compiled" or not isinstance(compiled.get("id"), str):
        return finish("failed", "Wrapper candidate did not compile")
    if (compiled.get("candidate_id") != candidate_id or compiled.get("profile") != profile
            or compiled.get("imported_bundle_sha256") != imported_bundle_sha256):
        return finish("failed", "Wrapper compile identity differs from selected candidate")
    qualification = "compiled_only"
    validated = call("validate-wrapper", "--compile-id", compiled["id"])
    if validated is None:
        return finish("failed", "Wrapper behavioral validation did not complete")
    if (validated.get("candidate_id") != candidate_id
            or validated.get("compile_id") != compiled["id"]
            or validated.get("candidate_sha256") != candidate_sha256
            or validated.get("source_sha256") != selected_source_sha256
            or validated.get("profile") != profile):
        return finish("failed", "Wrapper validation identity differs from compiled candidate")
    suite_fields = ("required_suite", "completed_suite", "missing_suite")
    suite_values = [validated.get(key) for key in suite_fields]
    if any(not isinstance(value, list) or not all(isinstance(item, str) and item
                                                  for item in value) or len(value) != len(set(value))
           for value in suite_values):
        return finish("failed", "Wrapper validation suite receipt is invalid")
    required_suite, completed_suite, missing_suite = map(tuple, suite_values)
    if (not required_suite or not set(completed_suite).issubset(required_suite)
            or set(missing_suite) != set(required_suite) - set(completed_suite)):
        return finish("failed", "Wrapper validation suite coverage is inconsistent")
    if (validated.get("qualification_status") == "fully_qualified"
            and validated.get("status") == "behavior_pass"
            and validated.get("qualification") == "fully-qualified"
            and not missing_suite):
        bus_workload = validated.get("protocol_workload", validated.get("verdict"))
        core_workload = validated.get("selected_core_workload")
        selected_adapter_id = selected["adapter"]["adapter_id"]
        if (not isinstance(bus_workload, dict) or bus_workload.get("status") != "pass"
                or bus_workload.get("adapter_id") != selected_adapter_id
                or bus_workload.get("workload_id") !=
                f"adapter/{selected_adapter_id}/transaction-v1"
                or not isinstance(core_workload, dict) or core_workload.get("status") != "pass"
                or core_workload.get("workload_id") != "rv32i-load-store-completion-v1"
                or not isinstance(core_workload.get("target_id"), str)):
            return finish("failed", "Wrapper workload receipts are incomplete or differ from selected adapter")
        scope = validated.get("qualification_scope")
        if (not isinstance(scope, dict) or
                scope.get("config_sha256") != config_sha256 or
                scope.get("source_revision") != source_revision or
                scope.get("source_sha256") != selected_source_sha256 or
                scope.get("candidate_sha256") != candidate_sha256 or
                scope.get("imported_bundle_sha256") != imported_bundle_sha256 or
                scope.get("profile") != profile or
                scope.get("processor_workload_id") != core_workload["workload_id"] or
                scope.get("processor_target_id") != core_workload["target_id"]):
            return finish("failed", "Wrapper qualification scope differs from selected job")
        qualification = "fully_qualified"
        return finish("qualified", "required Wrapper suite passed for the exact candidate")
    if validated.get("status") == "unsupported":
        return finish("unsupported", str(validated.get("reason") or "no source-bound behavioral oracle"))
    if validated.get("status") != "behavior_pass":
        return finish("failed", str(validated.get("reason") or "Wrapper behavioral oracle failed"))
    if validated.get("qualification") == "protocol-only":
        qualification = "protocol_only"
        return finish("behavior_only", "bus workload passed; selected-core execution remains missing")
    if validated.get("qualification") != "fixed-fixture-behavior-only":
        return finish("failed", "Wrapper behavioral result has unexpected qualification")
    qualification = "fixed_fixture_behavior_only"
    return finish("behavior_only", "fixed source-bound oracle passed; required Wrapper suite remains incomplete")
