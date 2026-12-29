"""The public Wrapper handoff may carry behavior evidence, never full qualification."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from processorci.adapters.wrapper import run_wrapper_workflow


def _git(root: Path) -> str:
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "source.sv").write_text("module source(); endmodule\n")
    subprocess.run(["git", "-C", str(root), "add", "source.sv"], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", "commit", "-qm", "pin"], check=True)
    return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()


def test_wrapper_handoff_saves_every_step_and_requires_scoped_qualification(tmp_path, monkeypatch):
    source, component = tmp_path / "source", tmp_path / "component"
    revision = _git(source)
    _git(component)
    config = tmp_path / "core.json"
    config.write_text(json.dumps({"kind": "core-config"}))
    config_hash = hashlib.sha256(config.read_bytes()).hexdigest()
    monkeypatch.setenv("FAKE_SOURCE_SHA256", hashlib.sha256((source / "source.sv").read_bytes()).hexdigest())
    monkeypatch.setenv("FAKE_SOURCE_REVISION", revision)
    monkeypatch.setenv("FAKE_CONFIG_SHA256", config_hash)
    fake = tmp_path / "wrapper_cli.py"
    fake.write_text('''
import argparse, hashlib, json, os, pathlib, subprocess
p=argparse.ArgumentParser()
p.add_argument("operation")
p.add_argument("--state-dir",required=True)
for flag in ("config", "source-root", "frontend", "stage", "project-id", "interface-id", "detection-id", "adapter-id", "selection-id", "binding-id", "candidate-id", "compile-id"):
 p.add_argument("--"+flag)
a=p.parse_args()
ids={name: (format(i,"x")*64)[:64] for i,name in enumerate(("inspect-project","inspect-interface","detect-bus","select-adapter","propose-connections","render-wrapper","compile-wrapper","validate-wrapper"),1)}
mode=os.environ.get("FAKE_WRAPPER_RESULT","behavior_pass")
status={"inspect-project":"inspected","inspect-interface":"ok","detect-bus":"identified","list-adapters":"available","select-adapter":"selected_for_binding","propose-connections":"admitted_for_render","render-wrapper":"rendered_unvalidated","compile-wrapper":"compiled","validate-wrapper":"behavior_pass" if mode in ("full","protocol") else mode}[a.operation]
row={"status":status,"id":ids.get(a.operation)}
if a.operation=="inspect-project":
 row["source_revision"]=subprocess.check_output(["git","-C",a.source_root,"rev-parse","HEAD"],text=True).strip()
 row["config_sha256"]=hashlib.sha256(pathlib.Path(a.config).read_bytes()).hexdigest()
 row["source_hashes"]=[["source.sv",hashlib.sha256((pathlib.Path(a.source_root)/"source.sv").read_bytes()).hexdigest()]]
if a.operation=="detect-bus": row["profile"]="axi4lite-master32-single"
if a.operation=="list-adapters": row["adapters"]=[{"adapter_id":"axi4lite-single-sv-v1"}]
if a.operation=="select-adapter": row["adapter"]={"adapter_id":"axi4lite-single-sv-v1"}
if a.operation=="render-wrapper":
 path=pathlib.Path(a.state_dir)/"artifacts/candidate.sv"
 path.parent.mkdir()
 path.write_text("module candidate(); endmodule\\n")
 row["artifact"]="artifacts/candidate.sv"
 row["sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
if a.operation=="compile-wrapper":
 row["candidate_id"]=ids["render-wrapper"]
 row["profile"]="axi4lite-master32-single"
if a.operation=="validate-wrapper":
 row["qualification"]="fully-qualified" if mode=="full" else "protocol-only" if mode=="protocol" else "fixed-fixture-behavior-only" if status=="behavior_pass" else "none"
 row["qualification_status"]="fully_qualified" if mode=="full" else "incomplete"
 row["candidate_id"]=ids["render-wrapper"]
 row["compile_id"]=ids["compile-wrapper"]
 row["candidate_sha256"]=hashlib.sha256((pathlib.Path(a.state_dir)/"artifacts/candidate.sv").read_bytes()).hexdigest()
 row["source_sha256"]=os.environ["FAKE_SOURCE_SHA256"]
 row["profile"]="axi4lite-master32-single"
 row["protocol_workload"]={"status":"pass","adapter_id":"axi4lite-single-sv-v1","workload_id":"adapter/axi4lite-single-sv-v1/transaction-v1"} if mode in ("full","protocol") else None
 row["selected_core_workload"]={"status":"pass","workload_id":"rv32i-load-store-completion-v1","target_id":"checked-target-v1"} if mode=="full" else {"status":"unavailable"}
 row["required_suite"]=["selected_source_and_binding_integrity", "generated_candidate_compilation", "candidate_route_protocol_behavior", "selected_core_execution_behavior"]
 row["completed_suite"]=row["required_suite"] if mode=="full" else row["required_suite"][:3] if mode=="protocol" else row["required_suite"][:2]
 row["missing_suite"]=[] if mode=="full" else row["required_suite"][3:] if mode=="protocol" else row["required_suite"][2:]
 row["qualification_scope"]={"config_sha256":os.environ["FAKE_CONFIG_SHA256"],"source_revision":os.environ["FAKE_SOURCE_REVISION"],"source_sha256":row["source_sha256"],"candidate_sha256":row["candidate_sha256"],"profile":row["profile"],"processor_workload_id":"rv32i-load-store-completion-v1","processor_target_id":"checked-target-v1"} if mode=="full" else None
 row["reason"]="no fixed oracle" if status=="unsupported" else None
print(json.dumps(row))
''')
    for mode, expected_status, expected_qualification in (
        ("behavior_pass", "behavior_only", "fixed_fixture_behavior_only"),
        ("protocol", "behavior_only", "protocol_only"),
        ("unsupported", "unsupported", "compiled_only"),
        ("full", "qualified", "fully_qualified"),
    ):
        monkeypatch.setenv("FAKE_WRAPPER_RESULT", mode)
        result = run_wrapper_workflow(
            config_path=config, source_root=source, component_root=component,
            output_root=tmp_path / f"attempt-{mode}", frontend="verilator",
            expected_source_revision=revision, expected_config_sha256=config_hash,
            command=[sys.executable, str(fake)],
        )
        assert (result.status, result.qualification) == (expected_status, expected_qualification), result.reason
        assert len(result.steps) == 9
        assert result.candidate_artifact and result.candidate_sha256
        assert all(Path(step.json_path).is_file() and Path(step.stdout_path).is_file()
                   and Path(step.stderr_path).is_file() for step in result.steps)
        assert result.as_dict()["steps"][-1]["operation"] == "validate-wrapper"
        assert result.missing_suite == (() if mode == "full" else
                                        ("selected_core_execution_behavior",) if mode == "protocol" else
                                        ("candidate_route_protocol_behavior", "selected_core_execution_behavior"))


def test_imported_handoff_runs_external_workload_without_core_port_binding(tmp_path, monkeypatch):
    source, component = tmp_path / "source", tmp_path / "component"
    revision = _git(source)
    _git(component)
    workload = component / "core/workloads/rv32i_load_store_completion.json"
    workload.parent.mkdir(parents=True)
    workload.write_text('{"test_id":"rv32i-load-store-completion"}\n')
    config = tmp_path / "core.json"
    config.write_text('{"kind":"core-config"}\n')
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "wrapper.sv").write_text("module processorci_top(); endmodule\n")
    fake = tmp_path / "imported_cli.py"
    fake.write_text('''
import argparse, hashlib, json, os, pathlib, subprocess
p=argparse.ArgumentParser(); p.add_argument("operation")
for name in ("state-dir", "config", "source-root", "frontend", "stage", "project-id", "bundle-dir"):
 p.add_argument("--"+name)
a=p.parse_args()
if a.operation == "inspect-project":
 print(json.dumps({"status":"inspected", "id":"p"*64,
  "source_revision":subprocess.check_output(["git","-C",a.source_root,"rev-parse","HEAD"],text=True).strip(),
  "config_sha256":hashlib.sha256(pathlib.Path(a.config).read_bytes()).hexdigest(),
  "source_hashes":[["source.sv",hashlib.sha256((pathlib.Path(a.source_root)/"source.sv").read_bytes()).hexdigest()]]}))
elif a.operation == "validate-imported":
 entry=pathlib.Path(a.bundle_dir)/"wrapper.sv"
 row={"path":"wrapper.sv","sha256":hashlib.sha256(entry.read_bytes()).hexdigest(),"size":entry.stat().st_size}
 root=pathlib.Path(a.state_dir).parents[1]
 source_revision=subprocess.check_output(["git","-C",str(root/"source"),"rev-parse","HEAD"],text=True).strip()
 config_hash=hashlib.sha256((root/"core.json").read_bytes()).hexdigest()
 source_hashes=[["source.sv",hashlib.sha256((root/"source/source.sv").read_bytes()).hexdigest()]]
 bundle_hash=hashlib.sha256(json.dumps([row],sort_keys=True,separators=(",",":")).encode()).hexdigest()
 program_hash=hashlib.sha256((root/"component/core/workloads/rv32i_load_store_completion.json").read_bytes()).hexdigest()
 full=os.environ.get("FAKE_ADAPTER_FULL")=="1"
 dual=os.environ.get("FAKE_ADAPTER_DUAL")=="1"
 profile="wishbone-classic-external32-"+("dual" if dual else "single")
 backing=os.environ.get("FAKE_ADAPTER_BACKING") or ("dual_separate" if dual else "single_shared")
 processor_id="rv32i-load-store-completion-v1"
 protocol_id="adapter/external-wishbone32/delayed-response-v1"
 required=["selected_source_and_wrapper_integrity","selected_core_compilation","selected_core_execution_behavior","adapter_protocol_behavior"]
 print(json.dumps({"status":"behavior_pass","project_id":a.project_id,
  "source_revision":source_revision,"config_sha256":config_hash,
  "selected_source_hashes":source_hashes,
  "imported_file":"wrapper.sv","imported_files":[row],"candidate_sha256":row["sha256"],
  "imported_bundle_sha256":bundle_hash,"profile":profile,"memory_backing":backing,"required_suite":required,
  "completed_suite":required if full else required[:-1],
  "missing_suite":[] if full else required[-1:],
  "qualification_status":"fully_qualified" if full else "incomplete",
  "processor_workload_sha256":program_hash,
  "processor_workload":{"status":"pass","workload_id":processor_id},
  "protocol_workload":{"status":"pass" if full else "blocked","workload_id":protocol_id},
  "qualification_scope":{"config_sha256":config_hash,"source_revision":source_revision,
   "source_hashes":source_hashes,"candidate_sha256":row["sha256"],
   "imported_bundle_sha256":bundle_hash,"frontend":"verilator","profile":profile,
   "memory_backing":backing,
   "processor_workload_id":processor_id,"processor_workload_sha256":program_hash,
   "protocol_workload_id":protocol_id}}))
else: raise SystemExit("imported route attempted core binding")
''')
    result = run_wrapper_workflow(
        config_path=config, source_root=source, component_root=component,
        output_root=tmp_path / "attempt", frontend="verilator",
        import_bundle_path=bundle, command=(sys.executable, str(fake)))
    assert (result.status, result.qualification) == ("behavior_only", "processor_workload_only")
    assert [step.operation for step in result.steps] == ["inspect-project", "validate-imported"]
    assert result.missing_suite == ("adapter_protocol_behavior",)
    monkeypatch.setenv("FAKE_ADAPTER_FULL", "1")
    qualified = run_wrapper_workflow(
        config_path=config, source_root=source, component_root=component,
        output_root=tmp_path / "qualified", frontend="verilator",
        import_bundle_path=bundle, command=(sys.executable, str(fake)))
    assert (qualified.status, qualified.qualification) == ("qualified", "fully_qualified")
    monkeypatch.setenv("FAKE_ADAPTER_DUAL", "1")
    dual = run_wrapper_workflow(
        config_path=config, source_root=source, component_root=component,
        output_root=tmp_path / "qualified-dual", frontend="verilator",
        import_bundle_path=bundle, command=(sys.executable, str(fake)))
    assert (dual.status, dual.qualification) == ("qualified", "fully_qualified")
    monkeypatch.setenv("FAKE_ADAPTER_BACKING", "single_shared")
    mismatch = run_wrapper_workflow(
        config_path=config, source_root=source, component_root=component,
        output_root=tmp_path / "dual-backing-mismatch", frontend="verilator",
        import_bundle_path=bundle, command=(sys.executable, str(fake)))
    assert mismatch.status == "failed"
