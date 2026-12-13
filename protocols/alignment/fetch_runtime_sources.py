#!/usr/bin/env python3
"""Acquire only the 14 explicitly pinned public sources for local replay.

Retrieval does not execute the downloaded sources. Run runtime_matrix.py
separately, after approving the local code and dependencies.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
from runtime_matrix import HERE, PLAN, tree_digest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("new_workspace",type=Path)
    a=p.parse_args()
    root=a.new_workspace.resolve()
    root.mkdir(mode=0o700)
    registry=json.loads((HERE/"registry.json").read_text())["sources"]
    rows=[r for r in registry if r["repo"] in PLAN]
    locked=json.loads((HERE/"runtime-source-lock.json").read_text())
    def fetch(r):
        name=r["repo"].replace("/","--")
        target=root/name;target.mkdir()
        archive=root/(name+".tar.gz")
        with archive.open("wb") as f:
            subprocess.run(["gh","api","repos/"+r["repo"]+"/tarball/"+r["commit"]],stdout=f,check=True,timeout=90)
        with tarfile.open(archive) as t:
            members=t.getmembers()
            if sum(m.size for m in members)>128*1024*1024:
                raise ValueError("source archive exceeds declared scope")
            top={m.name.split("/")[0] for m in members}
            if len(top)!=1 or not next(iter(top)).endswith(r["commit"][:7]):
                raise ValueError("source prefix mismatch")
            t.extractall(target,filter="data")
        sub=next(target.iterdir())
        if tree_digest(sub)!=locked[r["repo"]]:
            raise ValueError("pinned source tree mismatch")
        result={"repo":r["repo"],"commit":r["commit"],"archive_sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),"directory":str(sub)}
        archive.unlink()
        return result
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results=list(ex.map(fetch,rows))
    (root/"sources.json").write_text(json.dumps(results,indent=2)+"\n")
    print("Verified source trees:",len(results))
if __name__=="__main__":main()
