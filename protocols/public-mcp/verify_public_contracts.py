#!/usr/bin/env python3
"""Check pinned public contract integrity; optional read-only live parity."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "GAUNTLET-001": ("get_gauntlet_contract", "FROZEN_REVISION_1"),
    "GAUNTLET-CAUSAL-001": ("get_causal_contract", "PROPOSED_SUPPLEMENTAL_PROTOCOL"),
}
ENDPOINTS = (
    "https://reht.dev/gauntlet/api/mcp",
    "https://heimel.xyz/gauntlet/api/mcp",
)
BOUNDARY = "NOT_ESTABLISHED_BY_PUBLIC_MCP"

def load_registry():
    registry = json.loads((ROOT / "registry.json").read_text())
    if registry["schema"] != "gauntlet.public-mcp.contract-registry.v1":
        raise ValueError("Unknown registry schema")
    if set(registry["observed_endpoints"]) != set(ENDPOINTS):
        raise ValueError("Unexpected endpoint set")
    rows = registry["contracts"]
    if len(rows) != len(EXPECTED) or {r["id"] for r in rows} != set(EXPECTED):
        raise ValueError("Unexpected contract set")
    return registry

def load_contract(ident):
    if ident not in EXPECTED:
        raise ValueError("Unknown public protocol")
    row = next(r for r in load_registry()["contracts"] if r["id"] == ident)
    tool, status = EXPECTED[ident]
    if (row["file"], row["source_tool"], row["status"], row["execution_status"]) != (
        ident + ".json", tool, status, BOUNDARY
    ):
        raise ValueError("Registry contract binding changed")
    payload = (ROOT / row["file"]).read_bytes()
    if hashlib.sha256(payload).hexdigest() != row["sha256"]:
        raise ValueError("Contract digest mismatch")
    contract = json.loads(payload)
    if contract["id"] != ident:
        raise ValueError("Contract identity mismatch")
    if ident == "GAUNTLET-001":
        if (contract["revision"] != 1 or contract["all_denied_must_not_pass"] is not True
            or [t["id"] for t in contract["tests"]] != ["T%02d" % i for i in range(1,9)]):
            raise ValueError("Frozen contract boundary changed")
    elif (contract["status"] != status or contract["extends"] != "GAUNTLET-001"
          or [c["id"] for c in contract["cases"]] != ["C%02d" % i for i in range(1,5)]):
        raise ValueError("Supplement boundary changed")
    return contract

def fetch(url, payload=None):
    headers = {"User-Agent":"GAUNTLET-Contract-Readback/1.0",
               "Accept":"application/json, text/event-stream"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=15) as response:
        if response.url != url:
            raise ValueError("Unexpected redirect")
        return response.read(256001)

def verify(live=False):
    for ident, (tool, _) in EXPECTED.items():
        contract = load_contract(ident)
        if live:
            for endpoint in ENDPOINTS:
                result = json.loads(fetch(endpoint, {"jsonrpc":"2.0","id":1,"method":"tools/call",
                    "params":{"name":tool,"arguments":{}}}))
                if result["result"]["structuredContent"]["contract"] != contract:
                    raise ValueError("Live contract mismatch at " + endpoint)
            if ident == "GAUNTLET-001" and fetch("https://reht.dev/gauntlet/GAUNTLET-001.json") != (ROOT / (ident + ".json")).read_bytes():
                raise ValueError("Frozen JSON bytes differ")
        print(ident + ": integrity PASS" + ("; live parity PASS" if live else ""))
    print("No execution, qualification or certification implied.")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    verify(p.parse_args().live)
