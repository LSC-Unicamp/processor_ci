"""Run Discover in an isolated directory and verify its v1 JSON handoff."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence

from processorci.generator_profiles import GeneratorProfile


_EXIT_STATUS = {
    0: "validated",
    10: "no_success",
    11: "blocked",
    12: "tool_failure",
    13: "unsupported_version",
}


@dataclass(frozen=True)
class DiscoveryResult:
    status: str
    reason: str
    source_revision: str
    repository_url: str
    validation_level: str
    selected_candidate_id: str | None
    diagnostic_count: int
    config_path: str | None
    config_sha256: str | None
    report_path: str | None
    report_sha256: str | None
    stdout_path: str
    stderr_path: str
    argv: tuple[str, ...]
    return_code: int | None
    selected_top_module: str | None = None
    candidate_top_modules: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return asdict(self) | {"argv": list(self.argv),
                               "candidate_top_modules": list(self.candidate_top_modules)}


@dataclass(frozen=True)
class RevalidationResult:
    status: str
    reason: str
    source_revision: str
    config_sha256: str
    prior_report_sha256: str
    receipt_path: str | None
    log_path: str | None
    stdout_path: str
    stderr_path: str
    argv: tuple[str, ...]
    return_code: int | None

    def as_dict(self) -> dict:
        return asdict(self) | {"argv": list(self.argv)}


@dataclass(frozen=True)
class ConfigValidationResult:
    status: str
    reason: str
    config_sha256: str
    source_revision: str
    frontend: str
    receipt_path: str | None
    stdout_path: str
    stderr_path: str
    argv: tuple[str, ...]
    return_code: int | None

    def as_dict(self) -> dict:
        return asdict(self) | {"argv": list(self.argv)}


def validate_submitted_config(*, config_path: Path, source_root: Path,
                              output_root: Path, component_root: Path,
                              frontend: str, timeout_seconds: int = 120,
                              extra_python_paths: Sequence[Path] = ()) -> ConfigValidationResult:
    """Ask Discover to lint the exact supplied neutral job and retain its logs."""
    config_path = Path(config_path).resolve(strict=True)
    source_root = Path(source_root).resolve(strict=True)
    component_root = Path(component_root).resolve(strict=True)
    output_root = Path(output_root).absolute()
    output_root.mkdir(parents=True, exist_ok=False)
    lint_root = output_root / "lint"
    argv = (sys.executable, "-m", "processor_discover.cli", "validate-config",
            "--config", str(config_path), "--local-repo", str(source_root),
            "--output-dir", str(lint_root), "--frontend", frontend,
            "--timeout", str(timeout_seconds))
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        [*(str(Path(path).resolve(strict=True)) for path in extra_python_paths),
         str(component_root)])
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONPYCACHEPREFIX"] = str(output_root / "pycache")
    try:
        run = subprocess.run(argv, cwd=output_root, env=environment,
                             stdin=subprocess.DEVNULL, capture_output=True,
                             timeout=timeout_seconds + 30, check=False)
        stdout, stderr, return_code = run.stdout, run.stderr, run.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or b""
        stderr = (exc.stderr or b"") + b"\nDiscover config validation timed out.\n"
        return_code = None
    except OSError as exc:
        stdout, stderr, return_code = b"", str(exc).encode(), None
    stdout_path = output_root / "discover.stdout.log"
    stderr_path = output_root / "discover.stderr.log"
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)
    selected_sha = _sha256(config_path)
    revision = _source_revision(source_root)
    try:
        envelope = _json_object(stdout.decode("utf-8"), "Discover validation result")
    except (ValueError, UnicodeError):
        envelope = {"status": "tool_failure", "error": "Discover returned no JSON result"}
    receipt = lint_root / "receipt.json"
    accepted = (return_code == 0 and envelope.get("status") == "validated"
                and envelope.get("config_sha256") == selected_sha
                and envelope.get("source_revision") == revision
                and envelope.get("frontend") == frontend
                and envelope.get("receipt_path") == str(receipt)
                and receipt.is_file() and not receipt.is_symlink())
    if accepted:
        payload = json.loads(receipt.read_bytes())
        accepted = (payload.get("status") == "validated"
                    and payload.get("config_sha256") == selected_sha
                    and payload.get("source_revision") == revision
                    and payload.get("frontend") == frontend
                    and payload.get("source_unchanged") is True)
    return ConfigValidationResult(
        status="validated" if accepted else "failed",
        reason="selected source lint passed" if accepted else str(
            envelope.get("error") or "Discover lint did not validate the selected job"),
        config_sha256=selected_sha, source_revision=revision, frontend=frontend,
        receipt_path=str(receipt) if receipt.is_file() else None,
        stdout_path=str(stdout_path), stderr_path=str(stderr_path),
        argv=argv, return_code=return_code)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _artifact(path_value: object, output_root: Path, label: str) -> Path:
    if not isinstance(path_value, str) or not path_value:
        raise ValueError(f"{label} path is missing")
    path = Path(path_value)
    if not path.is_absolute():
        path = output_root / path
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is not a regular file")
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(output_root.resolve(strict=True)):
        raise ValueError(f"{label} escapes the Discover output directory")
    return resolved


def _json_object(raw: str, label: str) -> dict:
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{label} is not one JSON object") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} is not a JSON object")
    return value


def _top_options(report: dict | None) -> tuple[str | None, tuple[str, ...]]:
    if report is None:
        return None, ()
    selected = report.get("successful_candidate")
    selected_top = selected.get("top_module") if isinstance(selected, dict) else None
    options = []
    for key in ("candidates", "untried_candidates"):
        for row in report.get(key, ()):
            top = row.get("top_module") if isinstance(row, dict) else None
            if isinstance(top, str) and top and top not in options:
                options.append(top)
    if isinstance(selected_top, str) and selected_top and selected_top not in options:
        options.append(selected_top)
    return selected_top if isinstance(selected_top, str) else None, tuple(options)


def _source_revision(source_root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(source_root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True, check=False, timeout=10,
    )
    revision = result.stdout.strip()
    if result.returncode or len(revision) != 40 or any(c not in "0123456789abcdef" for c in revision):
        raise ValueError("source_root must be a Git checkout at an exact commit")
    return revision


def run_discover(
    *,
    repository_url: str,
    source_root: Path,
    output_root: Path,
    component_root: Path,
    core_name: str,
    timeout_seconds: int = 900,
    max_candidates: int = 3,
    command: Sequence[str] | None = None,
    extra_python_paths: Sequence[Path] = (),
    generator_profile: GeneratorProfile | None = None,
    top_module: str | None = None,
) -> DiscoveryResult:
    """Run one Discover attempt; never infer a config from an unvalidated result.

    ``output_root`` must be new. This prevents a previous report or config from
    being mistaken for an artifact of this invocation. The command override is
    for a pinned launcher or a test fixture; ordinary use invokes the public
    ``processor_discover.cli`` module from ``component_root``.
    """
    source_root = Path(source_root).resolve(strict=True)
    component_root = Path(component_root).resolve(strict=True)
    output_root = Path(output_root).absolute()
    if not source_root.is_dir() or not component_root.is_dir():
        raise ValueError("source_root and component_root must be directories")
    if not repository_url or not core_name or timeout_seconds <= 0 or max_candidates <= 0:
        raise ValueError("repository URL, core name, timeout and candidate limit are required")
    if top_module is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", top_module):
        raise ValueError("requested top module is invalid")
    if (top_module is not None and generator_profile is not None
            and top_module != generator_profile.top_module):
        raise ValueError("requested top differs from pinned generator profile")
    revision = _source_revision(source_root)
    output_root.mkdir(parents=True, exist_ok=False)
    config_root = output_root / "config"
    tool_args: tuple[str, ...] = ()
    if generator_profile is not None:
        source = generator_profile.manifest_path
        if source.is_symlink() or not source.is_file():
            raise ValueError("generator tool manifest is unavailable")
        raw_tools = source.read_bytes()
        if hashlib.sha256(raw_tools).hexdigest() != generator_profile.manifest_sha256:
            raise ValueError("generator tool manifest changed before Discover")
        selected_tools = output_root / "generator-tools.json"
        selected_tools.write_bytes(raw_tools)
        tool_args = ("--generator-tools", str(selected_tools))
    argv = tuple(command or (sys.executable, "-m", "processor_discover.cli")) + (
        "--processor-url", repository_url,
        "--local-repo", str(source_root),
        "--config-path", str(config_root),
        "--core-name", core_name,
        "--max-candidates", str(generator_profile.max_candidates if generator_profile else max_candidates),
        "--run-timeout", str(timeout_seconds),
        "--output-mode", "json",
        "--result-version", "1.0",
    ) + tool_args + (("--top-module", top_module or generator_profile.top_module)
                     if top_module or generator_profile else ())
    env = os.environ.copy()
    roots = [*(str(Path(p).resolve(strict=True)) for p in extra_python_paths),
             str(component_root)]
    env["PYTHONPATH"] = os.pathsep.join(roots)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(output_root / "pycache")
    stdout_path, stderr_path = output_root / "discover.stdout.log", output_root / "discover.stderr.log"
    return_code: int | None = None
    try:
        proc = subprocess.run(argv, cwd=output_root, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=timeout_seconds + 30, check=False)
        return_code = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        stdout, stderr = exc.stdout or b"", exc.stderr or b""
        stderr += b"\nProcessorCI: Discover process timed out.\n"
    except OSError as exc:
        stdout, stderr = b"", f"ProcessorCI: could not launch Discover: {exc}\n".encode()
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)

    def result(status: str, reason: str, *, validation_level: str = "none",
               selected_candidate_id: str | None = None, diagnostic_count: int = 0,
               config_path: Path | None = None, report_path: Path | None = None,
               selected_top_module: str | None = None,
               candidate_top_modules: tuple[str, ...] = ()) -> DiscoveryResult:
        return DiscoveryResult(
            status=status, reason=reason, source_revision=revision,
            repository_url=repository_url, validation_level=validation_level,
            selected_candidate_id=selected_candidate_id, diagnostic_count=diagnostic_count,
            config_path=str(config_path) if config_path else None,
            config_sha256=_sha256(config_path) if config_path else None,
            report_path=str(report_path) if report_path else None,
            report_sha256=_sha256(report_path) if report_path else None,
            stdout_path=str(stdout_path), stderr_path=str(stderr_path),
            argv=argv, return_code=return_code,
            selected_top_module=selected_top_module,
            candidate_top_modules=candidate_top_modules,
        )

    if return_code is None:
        return result("tool_failure", "Discover did not complete")
    try:
        envelope = _json_object(stdout.decode("utf-8"), "Discover CLI result")
        expected_status = _EXIT_STATUS.get(return_code)
        if expected_status is None or envelope.get("status") != expected_status:
            raise ValueError("Discover exit code and result status disagree")
        if envelope.get("result_schema_version") != "1.0":
            raise ValueError("Discover result schema is not v1.0")
        level = envelope.get("validation_level")
        candidate = envelope.get("selected_candidate_id")
        diagnostics = envelope.get("diagnostic_count")
        if not isinstance(level, str) or (candidate is not None and not isinstance(candidate, str)) or (
            not isinstance(diagnostics, int) or isinstance(diagnostics, bool) or diagnostics < 0
        ):
            raise ValueError("Discover result has invalid fields")
        report_path = None
        if envelope.get("report_path") is not None:
            report_path = _artifact(envelope["report_path"], output_root, "report")
        report = _json_object(report_path.read_text(encoding="utf-8"), "Discover report") if report_path else None
        selected_top, top_options = _top_options(report)
        if report is not None:
            report_revision = report.get("source_revision")
            if report_revision != revision:
                raise ValueError("Discover report source revision differs from checkout")
            report_status = {"validated": "success", "no_success": "no_success", "blocked": "blocked"}.get(expected_status)
            if report_status is not None and report.get("final_status") != report_status:
                raise ValueError("Discover report and CLI status disagree")
        if expected_status == "validated":
            if report is None:
                raise ValueError("validated result has no report")
            config_path = _artifact(envelope.get("canonical_config_path"), output_root, "config")
            config = _json_object(config_path.read_text(encoding="utf-8"), "Discover config")
            if config.get("kind") != "core-config" or config.get("repository") != repository_url:
                raise ValueError("Discover config identity differs from request")
            # Ordinary Discover publication may leave this optional neutral
            # field unset. The same-run report, checked above, owns the pin.
            if config.get("source_revision") not in (None, revision):
                raise ValueError("Discover config source revision differs from checkout")
            if report.get("canonical_config_artifact", {}).get("sha256") != _sha256(config_path):
                raise ValueError("Discover config digest differs from report")
            chosen = report.get("successful_candidate")
            if not isinstance(chosen, dict) or chosen.get("candidate_id") != candidate:
                raise ValueError("Discover selected candidate differs from report")
            configured_top = config.get("elaboration", {}).get("top")
            if configured_top is not None and selected_top is not None and configured_top != selected_top:
                raise ValueError("Discover config top differs from selected candidate")
            if top_module is not None and selected_top != top_module:
                return result("blocked", "Discover did not validate the requested top",
                              validation_level=level, selected_candidate_id=candidate,
                              diagnostic_count=diagnostics, report_path=report_path,
                              selected_top_module=selected_top,
                              candidate_top_modules=top_options)
            if report.get("source_dirty") is True or report.get("source_pin_reusable") is False:
                return result("blocked", "Discover source pin is not reusable", validation_level=level,
                              selected_candidate_id=candidate, diagnostic_count=diagnostics,
                              report_path=report_path,
                              selected_top_module=selected_top,
                              candidate_top_modules=top_options)
            return result("validated", "frontend validation passed", validation_level=level,
                          selected_candidate_id=candidate, diagnostic_count=diagnostics,
                          config_path=config_path, report_path=report_path,
                          selected_top_module=selected_top,
                          candidate_top_modules=top_options)
        if envelope.get("canonical_config_path") is not None:
            raise ValueError("nonvalidated Discover result named a config")
        return result(expected_status, str(envelope.get("stop_reason") or expected_status),
                      validation_level=level, selected_candidate_id=candidate,
                      diagnostic_count=diagnostics, report_path=report_path,
                      selected_top_module=selected_top,
                      candidate_top_modules=top_options)
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        return result("invalid_result", str(exc))


def revalidate_discover(
    *, config_path: Path, prior_report_path: Path, source_root: Path,
    output_root: Path, component_root: Path, timeout_seconds: int = 120,
    command: Sequence[str] | None = None,
    extra_python_paths: Sequence[Path] = (),
) -> RevalidationResult:
    """Replay a prior neutral frontend job on a new checkout without changing it."""
    config_path = Path(config_path).resolve(strict=True)
    prior_report_path = Path(prior_report_path).resolve(strict=True)
    source_root = Path(source_root).resolve(strict=True)
    component_root = Path(component_root).resolve(strict=True)
    output_root = Path(output_root).absolute()
    if timeout_seconds <= 0 or timeout_seconds > 300:
        raise ValueError("revalidation timeout must be in (0, 300] seconds")
    revision = _source_revision(source_root)
    config_sha = _sha256(config_path)
    report_sha = _sha256(prior_report_path)
    output_root.mkdir(parents=True, exist_ok=False)
    receipt_root = output_root / "revalidation"
    argv = tuple(command or (sys.executable, "-m", "processor_discover.cli")) + (
        "revalidate", "--config", str(config_path), "--prior-report", str(prior_report_path),
        "--local-repo", str(source_root), "--output-dir", str(receipt_root),
        "--timeout", str(timeout_seconds),
    )
    env = os.environ.copy()
    roots = [*(str(Path(p).resolve(strict=True)) for p in extra_python_paths),
             str(component_root)]
    env["PYTHONPATH"] = os.pathsep.join(roots)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(output_root / "pycache")
    stdout_path, stderr_path = output_root / "revalidate.stdout.log", output_root / "revalidate.stderr.log"
    code: int | None = None
    try:
        proc = subprocess.run(argv, cwd=output_root, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=timeout_seconds + 30, check=False)
        code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        stdout, stderr = exc.stdout or b"", (exc.stderr or b"") + b"\nProcessorCI: Discover revalidation timed out.\n"
    except OSError as exc:
        stdout, stderr = b"", f"ProcessorCI: cannot start Discover revalidation: {exc}\n".encode()
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)

    def result(status: str, reason: str, receipt: Path | None = None,
               log: Path | None = None) -> RevalidationResult:
        return RevalidationResult(status, reason, revision, config_sha, report_sha,
                                  str(receipt) if receipt else None,
                                  str(log) if log else None, str(stdout_path),
                                  str(stderr_path), argv, code)

    if code is None:
        return result("tool_failure", "Discover revalidation did not complete")
    try:
        envelope = _json_object(stdout.decode("utf-8"), "Discover revalidation result")
        status = envelope.get("status")
        if (envelope.get("result_schema_version") != "1.0"
                or (code, status) not in {(0, "validated"), (11, "blocked"), (2, "input_error")}):
            raise ValueError("Discover revalidation exit code and status disagree")
        if status == "input_error":
            return result("blocked", str(envelope.get("error") or "revalidation input rejected"))
        receipt = _artifact(envelope.get("receipt_path"), output_root, "revalidation receipt")
        log = _artifact(envelope.get("log_path"), output_root, "revalidation log")
        record = _json_object(receipt.read_text(encoding="utf-8"), "revalidation receipt")
        if (record.get("kind") != "core-revalidation" or record.get("schema_version") != "1.0"
                or record.get("status") != status
                or record.get("new_source_revision") != revision
                or envelope.get("new_source_revision") != revision
                or record.get("config_sha256") != config_sha
                or envelope.get("config_sha256") != config_sha
                or record.get("prior_report_sha256") != report_sha
                or record.get("prior_source_revision") != envelope.get("prior_source_revision")
                or record.get("frontend", {}).get("log_sha256") != _sha256(log)
                or record.get("checkout_unchanged_during_run") is not True
                or record.get("inputs_unchanged_during_run") is not True):
            raise ValueError("Discover revalidation receipt differs from selected inputs")
        if status == "validated" and (record.get("frontend", {}).get("exit_code") != 0
                                      or record.get("frontend", {}).get("outcome") != "success"):
            raise ValueError("Discover revalidation frontend did not pass")
        return result(status, "frontend revalidation passed" if status == "validated"
                      else "frontend revalidation blocked", receipt, log)
    except (ValueError, OSError, TypeError, AttributeError, UnicodeDecodeError) as exc:
        return result("invalid_result", str(exc))
