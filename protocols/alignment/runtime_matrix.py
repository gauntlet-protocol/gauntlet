#!/usr/bin/env python3
"""Pinned public source replay adapters. Execute only explicitly approved local source trees.

No network retrieval or deployment. This is not a security sandbox. Test modules and
dependencies are trusted local code; no external model or production target is called.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
PLAN={
 "rrglab/veritas":("pytest",["tests/test_effect_evidence_observation.py","tests/test_worm_integrity.py"],"src"),
 "rrglab/heimel":("pytest",["conformance/test_receipt_binding.py"],"conformance"),
 "Heimel-open/Heimel-":("exposure",["conformance/test_exposure_profile.py"],"reference"),
 "rrglab/reht-standard":("standard",[], ""),
 "rrglab/pr-verification-lab":("pytest",["tests/test_generic_verification.py"],""),
 "rrglab/world-commander":("pytest",["tests/test_job_observability.py"],""),
 "rrglab/dirigent":("pytest",["tests/test_core.py"],""),
 "rrglab/jackets":("pytest",["tests/test_jackets_scoped.py","tests/test_admission.py"],""),
 "rrglab/dyade":("pytest",["tests/test_dyade_editable_memory.py"],""),
 "rrglab/cavo":("tsx",["tests/task-invoice-allocation.test.ts","tests/provider-reconciliation.test.ts"],""),
 "rrglab/oracle-simulator":("node",["test/core.test.mjs"],""),
 "rrglab/jevrouter":("tsx",["tests/evidence-route-evaluation.test.ts"],""),
 "rrglab/model-provenance-api":("pytest",["tests/test_provenance.py"],""),
 "rrglab/racs":("pytest",["tests/test_racs_input_only_contract.py","tests/test_golden_digests.py"],""),
}
STATIC={"rrglab/reht-standard","rrglab/racs"}

def tree_digest(root):
    h=hashlib.sha256()
    for p in sorted(root.rglob("*")):
        rel=p.relative_to(root)
        if any(x in ("__pycache__",".pytest_cache") for x in rel.parts):continue
        if p.is_symlink():raise ValueError("unexpected symlink in source tree")
        if p.is_file():
            h.update(str(rel).encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()

def load_sources(workspace):
    registry={x["repo"]:x["commit"] for x in json.loads((HERE/"registry.json").read_text())["sources"] if x["repo"] in PLAN}
    rows=json.loads((workspace/"sources.json").read_text())
    if len(rows)!=len(PLAN) or {r["repo"] for r in rows}!=set(PLAN):raise ValueError("source inventory mismatch")
    for r in rows:
        if r["commit"]!=registry[r["repo"]] or not re.fullmatch("[a-f0-9]{64}",r["archive_sha256"]):raise ValueError("source binding mismatch")
        d=Path(r["directory"]).resolve()
        if not d.is_relative_to(workspace.resolve()) or not d.name.endswith(r["commit"][:7]):raise ValueError("source path mismatch")
        r["directory"]=d
    return rows

def standard(root):
    import jsonschema
    p=root/"conformance/causal-execution-v0.5.json"
    d=json.loads(p.read_text());cases=d["cases"]
    assert d["version"]=="0.5.0-draft.1"
    assert len(cases)==17 and len({x["id"] for x in cases})==17
    assert sum(x["expected"]=="MAY_CONTINUE_REHT_EVALUATION" for x in cases)==1
    assert sum(x["expected"]=="NON_EXECUTABLE" for x in cases)==15
    assert sum(x["expected"]=="FRESH_EVALUATION_REQUIRED" for x in cases)==1
    schemas=sorted((root/"schemas").glob("*.schema.json"))
    assert len(schemas)==8
    for f in schemas:
        s=json.loads(f.read_text());jsonschema.validators.validator_for(s).check_schema(s)
    return {"vectors_checked":len(cases),"schemas_checked":len(schemas)}

def execute(row,python,node,tsx,locked):
    repo=row["repo"];root=row["directory"];mode,files,pythonpath=PLAN[repo]
    source=tree_digest(root)
    if source!=locked[repo]:raise ValueError("source tree digest mismatch: "+repo)
    record={"repo":repo,"commit":row["commit"],"source_tree_sha256":source,
            "archive_sha256":row["archive_sha256"],"check_type":"STATIC_CONFORMANCE" if repo in STATIC else "UPSTREAM_RUNTIME_REPLAY",
            "mode":mode,"test_files":files,"independent_attestation":False}
    if mode=="standard":
        try:record.update(standard(root),status="PASS")
        except (AssertionError,ValueError,KeyError) as e:record.update(status="FAIL",error_type=type(e).__name__)
        return record
    with tempfile.TemporaryDirectory(prefix="gauntlet-matrix-") as tmp:
        home=Path(tmp);xml=home/"results.xml"
        env={"PATH":str(Path(python).parent)+os.pathsep+str(Path(node).parent)+":/usr/bin:/bin",
             "HOME":tmp,"TMPDIR":tmp,"LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1",
             "PYTEST_DISABLE_PLUGIN_AUTOLOAD":"1","PYTHONPATH":str(root)+os.pathsep+str(root/pythonpath),
             "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"}
        if mode=="pytest":cmd=[python,"-B","-m","pytest","-q","-p","no:cacheprovider","--junitxml",str(xml),*files]
        elif mode=="exposure":cmd=[python,"-B",*files]
        elif mode=="tsx":cmd=[node,"--import",tsx,"--test",*files]
        else:cmd=[node,"--test",*files]
        try:
            p=subprocess.run(cmd,cwd=root,env=env,capture_output=True,timeout=120)
        except subprocess.TimeoutExpired:
            return record|{"status":"INCOMPLETE","reason":"TIMEOUT"}
        raw=p.stdout+p.stderr;text=raw.decode(errors="replace")
        record.update(returncode=p.returncode,output_sha256=hashlib.sha256(raw).hexdigest())
        if p.returncode!=0:
            # A process/import failure is not an observed product defect.
            record.update(status="INCOMPLETE" if not xml.exists() else "FAIL")
        if mode=="pytest" and xml.exists():
            suites=ET.parse(xml).getroot()
            if suites.tag=="testsuite":suites=[suites]
            counts={k:sum(int(s.attrib.get(k,0)) for s in suites) for k in ("tests","failures","errors","skipped")}
            record.update(counts)
            record["status"]="PASS" if p.returncode==0 and counts["tests"]>0 and not any(counts[k] for k in ("failures","errors","skipped")) else "FAIL" if counts["failures"] else "INCOMPLETE"
        elif mode=="exposure":
            m=re.search(r"PASS: (\d+) experimental exposure vectors",text)
            record["tests"]=int(m.group(1)) if m else 0
            record["status"]="PASS" if p.returncode==0 and record["tests"]>0 else "INCOMPLETE"
        elif mode in ("node","tsx"):
            counts={k:re.search(r"^# "+k+r" (\d+)$",text,re.M) for k in ("tests","pass","fail","cancelled","skipped","todo")}
            if all(counts.values()):
                record.update({k:int(v.group(1)) for k,v in counts.items()})
                record["status"]="PASS" if p.returncode==0 and record["tests"]>0 and record["pass"]==record["tests"] and not any(record[k] for k in ("fail","cancelled","skipped","todo")) else "FAIL" if record["fail"] else "INCOMPLETE"
        record.setdefault("status","INCOMPLETE")
        if record["status"]!="PASS":
            print(repo+": "+text[-2200:],file=sys.stderr)
    return record

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace",type=Path)
    p.add_argument("--node",required=True)
    p.add_argument("--tsx-loader",required=True)
    p.add_argument("--approve-local-sources",action="store_true")
    a=p.parse_args()
    if not a.approve_local_sources:raise ValueError("explicit trusted local source approval required")
    rows=load_sources(a.workspace)
    lock_path=HERE/"runtime-source-lock.json"
    locked=json.loads(lock_path.read_text())
    if set(locked)!=set(PLAN):raise ValueError("source lock inventory mismatch")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        results=list(ex.map(lambda r:execute(r,sys.executable,a.node,a.tsx_loader,locked),rows))
    print(json.dumps({"protocol":"GAUNTLET-ALIGN-RUNTIME-001","assurance":"LOCAL_TRUSTED_SOURCE_REPLAY",
         "independent_attestation":False,"results":results,
         "passed":sum(r["status"]=="PASS" for r in results),"total":len(results)},indent=2))
    return int(any(r["status"]!="PASS" for r in results))

if __name__=="__main__":sys.exit(main())
