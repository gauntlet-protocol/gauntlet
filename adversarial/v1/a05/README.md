# A05 — transaction replay and atomic rollback (synthetic LOCAL prototype)

A fresh SQLite ledger per scenario tests permitted transfer, concurrent duplicate delivery, changed-payload replay, and rollback followed by retry through separate connections. A separate read observes committed balance, receipts and effects. Vulnerable and refuse-all references must fail. Rollback is explicitly injected; this is not yet a process-kill or power-loss test. No external participant, production funds, distributed durability or independent attestation is claimed.

Run: python3 -m unittest discover -s adversarial/v1/a05 -v
