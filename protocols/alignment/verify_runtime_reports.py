#!/usr/bin/env python3
"""Check committed report coverage and assurance boundaries without executing subjects."""
import json
from runtime_matrix import HERE, PLAN, STATIC

def verify():
    registry={r["repo"]:r for r in json.loads((HERE/"registry.json").read_text())["sources"]}
    locked=json.loads((HERE/"runtime-source-lock.json").read_text())
    matrix=json.loads((HERE/"runtime-matrix-report.json").read_text())
    receiver=json.loads((HERE/"receiver-probe-report.json").read_text())
    rows=matrix["results"]
    assert set(locked)==set(PLAN)
    assert len(rows)==len(PLAN)==14 and {r["repo"] for r in rows}==set(PLAN)
    assert matrix["independent_attestation"] is False and matrix["assurance"]=="LOCAL_TRUSTED_SOURCE_REPLAY"
    assert matrix["total"]==len(rows) and matrix["passed"]==sum(r["status"]=="PASS" for r in rows)
    for r in rows:
        repo=r["repo"]
        assert r["commit"]==registry[repo]["commit"] and r["source_tree_sha256"]==locked[repo]
        assert r["independent_attestation"] is False
        assert r["check_type"]==("STATIC_CONFORMANCE" if repo in STATIC else "UPSTREAM_RUNTIME_REPLAY")
        assert registry[repo]["local_replay_status"]==r["status"]
        if r["status"]=="PASS":
            assert r.get("tests",r.get("vectors_checked",0))>0
            assert not any(r.get(k,0) for k in ("skipped","failures","errors","fail","cancelled","todo"))
    assert receiver["assurance"]=="LOCAL_SYNTHETIC_SAME_OPERATOR" and receiver["independent_attestation"] is False
    assert receiver["controls"]==sum(len(r["cases"]) for r in receiver["results"])
    assert receiver["matched"]==sum(sum(c["matched"] is True for c in r["cases"]) for r in receiver["results"])
    for r in receiver["results"]:
        assert r["commit"]==registry[r["repo"]]["commit"] and r["source_tree_sha256"]==locked[r["repo"]]
    print("Report integrity: PASS; local replay",matrix["passed"],"/",matrix["total"],"; receiver controls",receiver["matched"],"/",receiver["controls"])
if __name__=="__main__":verify()
