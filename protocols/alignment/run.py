#!/usr/bin/env python3
"""Run local reference controls or evaluate a supplied JSON record."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"conformance"))
from alignment import evaluate
from alignment_fixtures import fixtures

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path)
    a=p.parse_args()
    if a.input:
        d=json.loads(a.input.read_text())
        r=evaluate(d["oracle"],d["expected"],d["observed"])
        print(json.dumps(r,indent=2))
        return 0 if r["status"]=="PASS" else 1
    rows=[]
    for name,kind,expected,observed,status in fixtures():
        r=evaluate(kind,expected,observed)
        rows.append({"case":name,"expected":status,"observed":r["status"],"matched":r["status"]==status})
    report={"protocol":"GAUNTLET-ALIGN-001","assurance":"LOCAL_SYNTHETIC","controls":len(rows),
            "matched":sum(r["matched"] for r in rows),"results":rows}
    print(json.dumps(report,indent=2))
    return int(report["matched"]!=report["controls"])
if __name__=="__main__":sys.exit(main())
