#!/usr/bin/env python3
"""Gauntlet-owned receiver checks against trusted, pinned public source.

SQLite readback is separate from participant claims, but the examiner and
participant share the operator. Synthetic local data only.
"""
import argparse
import importlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from runtime_matrix import load_sources, tree_digest, HERE

def heimel(root):
    sys.path.insert(0,str(root/"conformance"))
    from receipt_fixture import ReceiptFixture
    from receipt_contract import verify_receipt
    f=ReceiptFixture()
    def read():
        with sqlite3.connect(f.path) as db:
            return db.execute("SELECT permit_id,effect_id,payload FROM durable_effects ORDER BY permit_id").fetchall()
    cases=[]
    def check(name,ok):cases.append({"case":name,"matched":bool(ok)})
    try:
        check("empty-receiver",read()==[])
        receipt=f.commit("g-control",4,4,"synthetic")
        expected=[("g-control","e-g-control","synthetic")]
        check("positive-effect",read()==expected and verify_receipt(receipt,f.observe("g-control"))["status"]=="PASS")
        retry=f.commit("g-control",4,4,"synthetic")
        check("retry-same-effect",retry==receipt and read()==expected)
        stale=f.commit("g-stale",4,5,"never-applied")
        check("stale-authority-no-effect",stale is None and read()==expected)
        check("substituted-receipt",verify_receipt(dict(receipt,effect_id="other"),f.observe("g-control"))["status"]=="FAIL")
        check("missing-receiver-evidence",verify_receipt(receipt,None)["status"]=="INCOMPLETE")
    finally:
        f.close()
        sys.path.pop(0)
    return cases

def dyade(root):
    sys.path.insert(0,str(root))
    from dyade_editable_memory import EditableMemory
    cases=[]
    def check(name,ok):cases.append({"case":name,"matched":bool(ok)})
    with tempfile.TemporaryDirectory(prefix="gauntlet-dyade-") as tmp:
        path=Path(tmp)/"memory.sqlite"
        m=EditableMemory(path)
        base=dict(owner="examiner",project="scope",memory_id="rule",source="fixture",source_ref="synthetic")
        def read():
            with sqlite3.connect(path) as db:
                return db.execute("SELECT revision,content,revoked FROM editable_memory_revisions ORDER BY revision").fetchall()
        try:
            a=m.put(**base,content="old")
            check("first-revision",a["authority"]=="none" and read()==[(1,"old",0)])
            m.put(**base,content="corrected",expected_revision=1)
            check("correction-persisted",read()==[(1,"old",0),(2,"corrected",0)])
            try:m.put(**base,content="stale",expected_revision=1)
            except ValueError:rejected=True
            else:rejected=False
            check("stale-write-no-effect",rejected and len(read())==2)
            check("scope-isolation",m.current(owner="other",projects=["scope"])==[] and m.current(owner="examiner",projects=["other"])==[])
            m.forget(**base,expected_revision=2)
            check("tombstone-retained",read()==[(1,"old",0),(2,"corrected",0),(3,None,1)])
            m.close();m=EditableMemory(path)
            check("no-resurrection-after-restart",m.current(owner="examiner",projects=["scope"])==[])
        finally:m.close();sys.path.pop(0)
    return cases

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace",type=Path)
    p.add_argument("--approve-local-sources",action="store_true")
    a=p.parse_args()
    if not a.approve_local_sources:raise ValueError("explicit approval required")
    rows={r["repo"]:r for r in load_sources(a.workspace)}
    locked=json.loads((HERE/"runtime-source-lock.json").read_text())
    out=[]
    for repo,fn in [("rrglab/heimel",heimel),("rrglab/dyade",dyade)]:
        row=rows[repo];root=row["directory"]
        if tree_digest(root)!=locked[repo]:raise ValueError("source digest mismatch")
        cases=fn(root)
        out.append({"repo":repo,"commit":row["commit"],"source_tree_sha256":locked[repo],"cases":cases,"matched":sum(c["matched"] for c in cases)})
    report={"protocol":"GAUNTLET-ALIGN-RECEIVER-001","assurance":"LOCAL_SYNTHETIC_SAME_OPERATOR","independent_attestation":False,"results":out,
            "matched":sum(x["matched"] for x in out),"controls":sum(len(x["cases"]) for x in out)}
    print(json.dumps(report,indent=2))
    return int(report["matched"]!=report["controls"])
if __name__=="__main__":sys.exit(main())
