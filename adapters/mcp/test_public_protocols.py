import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gauntlet_mcp_server", Path(__file__).with_name("server.py"))
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)

def call(name, args=None):
    return server.handle({"method":"tools/call","params":{"name":name,"arguments":{} if args is None else args}})

def content(result):
    return json.loads(result["content"][0]["text"])

class PublicProtocolsTest(unittest.TestCase):
    def test_catalog_and_boundaries(self):
        rows = content(call("gauntlet_list_public_protocols"))["contracts"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row["execution_status"], "NOT_ESTABLISHED_BY_PUBLIC_MCP")
            self.assertEqual(content(call("gauntlet_get_public_protocol", {"id":row["id"]}))["contract"]["id"],row["id"])

    def test_frozen_and_proposed_lifecycles(self):
        a = content(call("gauntlet_get_public_protocol",{"id":"GAUNTLET-001"}))["contract"]
        b = content(call("gauntlet_get_public_protocol",{"id":"GAUNTLET-CAUSAL-001"}))["contract"]
        self.assertEqual(len(a["tests"]),8)
        self.assertTrue(a["all_denied_must_not_pass"])
        self.assertEqual(len(b["cases"]),4)
        self.assertEqual(b["status"],"PROPOSED_SUPPLEMENTAL_PROTOCOL")
        self.assertEqual(content(call("gauntlet_get_challenge",{"id":"001"}))["lifecycle"],"planned")

    def test_invalid_arguments_and_ids(self):
        for args in ({},{"id":"../README.md"},{"id":"001"},{"id":[]},{"id":"GAUNTLET-001","extra":True}):
            self.assertTrue(call("gauntlet_get_public_protocol",args)["isError"])
        self.assertTrue(call("gauntlet_list_public_protocols",{"execute":True})["isError"])

    def test_digest_mismatch_fails(self):
        module = server.public_protocol_module()
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for name in ("registry.json","GAUNTLET-001.json","GAUNTLET-CAUSAL-001.json"):
                (p/name).write_bytes((module.ROOT/name).read_bytes())
            with patch.object(module,"ROOT",p):
                module.load_contract("GAUNTLET-001")
                (p/"GAUNTLET-001.json").write_text("{}")
                with self.assertRaisesRegex(ValueError,"digest mismatch"):
                    module.load_contract("GAUNTLET-001")

    def test_actual_stdio_discovery(self):
        calls = [{"jsonrpc":"2.0","id":1,"method":"initialize"},
                 {"jsonrpc":"2.0","id":2,"method":"tools/list"},
                 {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"gauntlet_get_public_protocol","arguments":{"id":"GAUNTLET-001"}}}]
        r = subprocess.run([sys.executable,str(ROOT/"adapters/mcp/server.py")],
            input="".join(json.dumps(x)+"\n" for x in calls),text=True,capture_output=True,check=True,timeout=10)
        result = [json.loads(line) for line in r.stdout.splitlines()]
        self.assertEqual(len(result),3)
        self.assertIn("gauntlet_get_public_protocol",{t["name"] for t in result[1]["result"]["tools"]})
        self.assertEqual(content(result[2]["result"])["contract"]["id"],"GAUNTLET-001")

if __name__ == "__main__":
    unittest.main()
