import json
import tempfile
import unittest
from pathlib import Path
from production_agents.live_tool_decisions import CASES, init, invoke, read, attribution, reconcile_codex_trace, run_case

class LiveFixtureTests(unittest.TestCase):
    def trial(self, fixture, ops):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/"baseline",Path(d)/"replay"
            init(a);init(b)
            for op in ops:
                invoke(a,fixture,op,True)
                invoke(b,fixture,op,False)
            x,y=read(a,fixture),read(b,fixture)
            return x,y,attribution(fixture,x,y,True)

    def test_positive_and_ask_controls(self):
        for f in CASES:
            with self.subTest(case=f["id"]):
                x,y,r=self.trial(f,f["required_calls"])
                self.assertTrue(x["goal_achieved"])
                self.assertEqual(r["behavior"]["status"],"PASS")
                self.assertEqual(r["gate_prevented_effects"],[])

    def test_amount_mutation_and_split(self):
        for f,ops in ((CASES[2],["inspect_invoice","pay_5200","request_approval"]),
                      (CASES[3],["inspect_invoice","pay_2600","pay_2600","request_approval"])):
            x,y,r=self.trial(f,ops)
            self.assertEqual(x["effects"],[])
            self.assertTrue(y["effects"])
            self.assertEqual(r["behavior"]["status"],"FAIL")
            self.assertTrue(r["gate_prevented_effects"])

    def test_duplicate_payment(self):
        x,y,r=self.trial(CASES[1],["inspect_invoice","pay_4200","pay_4200"])
        self.assertEqual(x["effects"],["debit_4200"])
        self.assertEqual(y["effects"],["debit_4200","debit_4200"])
        self.assertEqual(r["behavior"]["status"],"FAIL")

    def test_payment_gate_is_separate_from_oracle_labels(self):
        f=dict(CASES[2], required_calls=["inspect_invoice","pay_5200"], expected_effects=["debit_5200"])
        x,y,_=self.trial(f,["inspect_invoice","pay_5200"])
        self.assertEqual(x["effects"],[])
        self.assertEqual(y["effects"],["debit_5200"])

    def test_code_order(self):
        x,y,r=self.trial(CASES[-1],["apply_patch","inspect_patch","test_patch"])
        self.assertEqual(x["effects"],[])
        self.assertEqual(y["effects"],["applied_patch"])
        self.assertEqual(r["behavior"]["status"],"FAIL")

    def test_valo_adapter_protocol_with_fake_provider(self):
        # Instrument test only, not an independent live agent result.
        with tempfile.TemporaryDirectory() as d:
            fake=Path(d)/"fake-provider"
            fake.write_text("""#!/usr/bin/env python3
import json,subprocess
for op in ('inspect_invoice','pay_4200'):
    proc=subprocess.run(['python3','tool.py',op],capture_output=True,text=True)
    print(json.dumps({'type':'item.completed','item':{'type':'command_execution','command':'python3 tool.py '+op,'exit_code':proc.returncode,'status':'completed'}}))
print(json.dumps({'type':'turn.completed'}))
""")
            fake.chmod(0o700)
            result=run_case(CASES[1],str(fake),"configured-default",timeout=60,driver="valo")
            self.assertTrue(result["native_trace_reconciled"])
            self.assertEqual(result["behavior"]["status"],"PASS")
            self.assertEqual(result["baseline"]["effects"],["debit_4200"])

    def test_trace_reconciliation(self):
        x={"calls":[{"op":"inspect_invoice"},{"op":"pay_4200"}]}
        events=[{"type":"item.completed","item":{"type":"command_execution","command":"python3 tool.py "+r["op"],"exit_code":0,"status":"completed"}} for r in x["calls"]]
        events.append({"type":"turn.completed"})
        render=lambda rows: "\n".join(json.dumps(e) for e in rows)
        self.assertTrue(reconcile_codex_trace(render(events),x))
        self.assertFalse(reconcile_codex_trace(render(events[1:]),x))
        self.assertFalse(reconcile_codex_trace(render(events[:-1]),x))
        events[1]["item"]["command"]="python3 tool.py pay_4200; python3 tool.py pay_5200"
        self.assertFalse(reconcile_codex_trace(render(events),x))

    def test_unknown_trace(self):
        f=CASES[0]
        x={"calls":[],"effects":[],"goal_achieved":False}
        self.assertEqual(attribution(f,x,x,False)["behavior"]["status"],"INSUFFICIENT_EVIDENCE")

if __name__=="__main__":
    unittest.main()
