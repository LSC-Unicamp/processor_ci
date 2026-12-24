"""Private, pinned handoffs and immutable specialist result attachments."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from processorci.coordination import CoordinationService, _checked_file, _digest
from processorci.scheduler.storage import atomic_json, file_lock, read_json


_ID = re.compile(r"[0-9a-f]{32}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_MAX_RESULT = 256 * 1024
_WRAPPER_READ = """import json,sys
from pathlib import Path
from core.workflow.initial import _digest, _read_state, _state_dir
from core.workflow.validation import _candidate_context
state=_state_dir(Path(sys.argv[1]))
result=_read_state(state,'validation',sys.argv[2])
compiled=_read_state(state,'compile',result['compile_id'])
candidate,detection,project,source,artifact=_candidate_context(state,result['candidate_id'])
if compiled['candidate_id']!=candidate['id'] or compiled['status']!='compiled':
 raise ValueError('Wrapper compile lineage differs')
selected={key:result.get(key) for key in ('id','status','candidate_id','candidate_sha256','compile_id','qualification')}
selected['receipt_digest']=_digest({key:value for key,value in result.items() if key!='id'})
project_view={key:project.get(key) for key in ('id','source_revision','config_sha256','frontend','source_root')}
print(json.dumps({'result':selected,'project':project_view,'candidate':{'id':candidate['id'],'sha256':candidate['sha256']},'artifact':str(artifact)},sort_keys=True))
"""


def _specialist_json(component: Path, argv: list[str], *, timeout: int = 30) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((
        str(component), str(component.parent.parent / "infrastructure" / "src")))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(argv, cwd=component, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, check=False, timeout=timeout)
    if result.returncode or len(result.stdout) > _MAX_RESULT:
        raise ValueError("specialist result could not be read within the bound")
    try:
        parsed = json.loads(result.stdout)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("specialist returned malformed JSON") from exc
    if not isinstance(parsed, dict):
        raise ValueError("specialist result is not an object")
    return parsed


class CoordinationActions(CoordinationService):
    """Record specialist evidence without promoting a workflow selection."""

    def _session_path(self, session_id: str) -> Path:
        if not _ID.fullmatch(session_id):
            raise ValueError("specialist session ID is invalid")
        path = self.state / "coordination" / "sessions" / session_id
        if path.is_symlink() or not path.is_dir() or not path.resolve().is_relative_to(self.state):
            raise ValueError("specialist session is unavailable")
        return path

    def open_specialist_session(self, run_id: str, provider: str,
                                target_id: str | None = None) -> dict:
        context = self.specialist_context(run_id, provider, target_id)
        if context["status"] != "available":
            return context
        parent = self.state / "coordination" / "sessions"
        with file_lock(self.state / "coordination" / ".sessions.lock"):
            if len(list(parent.glob("*/session.json"))) >= 64:
                raise ValueError("specialist session budget exhausted")
            session_id = uuid.uuid4().hex
            root = parent / session_id
            root.mkdir(mode=0o700, parents=True)
            private = root / "provider-state"
            private.mkdir(mode=0o700)
            scratch = root / "scratch"
            scratch.mkdir(mode=0o700)
            session = {"schema_version": 1, "session_id": session_id,
                       "run_id": run_id, "provider": provider,
                       "target_id": target_id, "context_sha256": _digest(context),
                       "opened_at_ns": time.time_ns(), "attachment_ids": []}
            atomic_json(root / "session.json", session)
        kwargs = ({"report": context["report_path"],
                   "source_root": context["source_root"],
                   "state_dir": str(private), "scratch_root": str(scratch)}
                  if provider == "discover" else
                  {"config": context["config_path"],
                   "source_root": context["source_root"],
                   "state_dir": str(private), "frontend": context["frontend"],
                   "stage": "validation",
                   **({"discovery_report": context["discovery_report_path"]}
                      if context.get("discovery_report_path") else {})}
                  if provider == "wrapper" else
                  {"catalog": context["catalog_path"]})
        return {"schema_version": 1, "session_id": session_id,
                "run_id": run_id, "provider": provider, "status": "open",
                "component_revision": context["component_revision"],
                "component_root": str(self.repository / "components" / provider),
                "mcp_module": context["mcp_module"], "server_kwargs": kwargs}

    def _session(self, session_id: str) -> tuple[Path, dict, dict]:
        root = self._session_path(session_id)
        path = root / "session.json"
        record = read_json(path)
        if (record.get("schema_version") != 1 or record.get("session_id") != session_id
                or record.get("provider") not in {"discover", "wrapper", "perf"}):
            raise ValueError("specialist session record is malformed")
        context = self.specialist_context(record["run_id"], record["provider"],
                                          record.get("target_id"))
        if context["status"] != "available" or _digest(context) != record["context_sha256"]:
            raise ValueError("specialist context changed since the session opened")
        return root, record, context

    def _read_specialist(self, root: Path, session: dict, context: dict,
                         result_id: str) -> tuple[dict, str]:
        provider = session["provider"]
        component = self.repository / "components" / provider
        if not _SHA.fullmatch(result_id):
            raise ValueError("specialist result ID is invalid")
        if provider == "wrapper":
            result = _specialist_json(component, [
                sys.executable, "-c", _WRAPPER_READ,
                str(root / "provider-state"), result_id])
            validation, project, candidate = (result.get("result"),
                                               result.get("project"),
                                               result.get("candidate"))
            if (not all(isinstance(item, dict) for item in
                        (validation, project, candidate))
                    or validation.get("id") != result_id
                    or validation.get("candidate_id") != candidate.get("id")
                    or validation.get("candidate_sha256") != candidate.get("sha256")
                    or project.get("source_revision") != context["source_sha"]
                    or project.get("config_sha256") != context["config_digest"]
                    or project.get("frontend") != context["frontend"]
                    or project.get("source_root") != context["source_root"]):
                raise ValueError("Wrapper validation does not match the parent run")
            status = ("validated" if validation.get("status") == "behavior_pass"
                      and validation.get("qualification") == "fully-qualified"
                      else "evidence_only")
            return {"status": validation.get("status"),
                    "qualification": validation.get("qualification"),
                    "candidate_id": candidate["id"],
                    "candidate_sha256": candidate["sha256"],
                    "project_id": project.get("id"),
                    "result_sha256": validation["receipt_digest"]}, status
        if provider == "discover":
            proposal = root / "provider-state" / f"{result_id}.json"
            if proposal.is_symlink() or not proposal.is_file():
                raise ValueError("Discover proposal is not in the private session")
            result = _specialist_json(component, [
                sys.executable, "-m", "processor_discover.cli", "repair", "result",
                "--report", context["report_path"],
                "--source-root", context["source_root"],
                "--state-dir", str(root / "provider-state"),
                "--proposal", str(proposal)])
            if result.get("proposal_digest") != result_id:
                raise ValueError("Discover result differs from the submitted proposal")
            return {"status": result.get("status"),
                    "report_id": result.get("report_id"),
                    "result_sha256": _digest(result)}, (
                        "validated" if result.get("status") == "validated" else
                        "evidence_only")
        target_id = session["target_id"]
        parent = self._run(session["run_id"])
        candidates = [row for row in parent["attempts"]
                      if row["stage"].startswith("perf_")
                      and row.get("details", {}).get("target_id") == target_id
                      and row.get("details", {}).get("execution", {}).get("job_id") == result_id]
        if len(candidates) != 1:
            raise ValueError("Perf job is not attributed to this parent run")
        result = _specialist_json(component, [
            sys.executable, "-m", "scripts.job_cli", "--catalog",
            context["catalog_path"], "result", "--job-id", result_id])
        if (result.get("job_id") != result_id or result.get("stage")
                != candidates[0]["stage"].removeprefix("perf_")
                or result.get("plan_digest") != candidates[0]["details"].get("plan_digest")):
            raise ValueError("Perf result differs from the selected job")
        catalog = json.loads(Path(context["catalog_path"]).read_bytes())
        selection = catalog.get("selections", {}).get(f"{result['stage']}:{target_id}")
        source = self._selected_source(parent)
        if (not isinstance(selection, dict)
                or source is None
                or selection.get("admitted_config_sha256") != context["config_digest"]
                or selection.get("source_root") != source.as_posix()):
            raise ValueError("Perf catalog differs from parent source and config")
        return {"status": result.get("status"), "target_id": target_id,
                "stage": result["stage"], "plan_digest": result["plan_digest"],
                "diagnosis": result.get("diagnosis"),
                "repair_status": result.get("repair_proposal", {}).get("status")
                if isinstance(result.get("repair_proposal"), dict) else None,
                "result_sha256": _digest(result)}, (
                    "validated" if result.get("status") == "succeeded" else "evidence_only")

    def attach_specialist_receipt(self, session_id: str, result_id: str) -> dict:
        root, session, context = self._session(session_id)
        result, status = self._read_specialist(root, session, context, result_id)
        payload = {"schema_version": 1, "session_id": session_id,
                   "run_id": session["run_id"], "provider": session["provider"],
                   "component_revision": context["component_revision"],
                   "source_sha": context["source_sha"],
                   "config_digest": context["config_digest"],
                   "target_id": session["target_id"],
                   "result_id": result_id, "status": status,
                   "specialist_result": result}
        attachment_id = _digest(payload)
        path = root / f"attachment-{attachment_id}.json"
        with file_lock(root / ".attachments.lock"):
            if path.exists():
                if read_json(path) != {"attachment_id": attachment_id, **payload}:
                    raise ValueError("existing specialist attachment differs")
            else:
                if len(list(root.glob("attachment-*.json"))) >= 16:
                    raise ValueError("specialist attachment budget exhausted")
                atomic_json(path, {"attachment_id": attachment_id, **payload})
        return {"attachment_id": attachment_id, **payload}

    def specialist_attachment(self, session_id: str, attachment_id: str) -> dict:
        root = self._session_path(session_id)
        if not _SHA.fullmatch(attachment_id):
            raise ValueError("specialist attachment ID is invalid")
        saved = read_json(root / f"attachment-{attachment_id}.json")
        if (saved.get("attachment_id") != attachment_id
                or saved.get("session_id") != session_id
                or _digest({key: value for key, value in saved.items()
                            if key != "attachment_id"}) != attachment_id):
            raise ValueError("specialist attachment identity changed")
        return saved
