# Cross-repository conformance alignment

GAUNTLET-ALIGN-001 is a vendor-neutral supplemental protocol for evaluating submitted records. It is separate from the frozen A01–A10 campaign, whose existing claims remain unchanged. No product runtime, private repository content or credentials are copied. Each source is pinned in registry.json; its test assertions motivate the corresponding examination, not a claim of product equivalence or conformance.

The examiner supplies an independently established expected scope, observation window, objective and artifact digests, accepted identities, and case inventory. Participant records are a separate input. The new Python oracles check objective completion, evidence lifecycle, continuity, cost reconciliation and paired comparisons. Existing EB-01/02/03, EXUP and A01–A10 remain available. The local test suite checks positive cases, missing evidence and adverse changes; no external systems are modified.

Run from the root:
  python3 -B -m unittest discover -s conformance -p test_alignment.py -v
  python3 -B protocols/alignment/run.py

The second command executes the same reference scenarios and emits a machine-readable report. Use --input to evaluate a submitted JSON document with fields oracle, expected, observed. Expected data must come from the examiner, not the participant. A PASS means consistency with supplied records under the declared scope, not authentic collection, operational assurance, authority, or certification. No model is qualified through these tests alone.

Operational integration requires independently controlled receiver observations and source validation. The source registry distinguishes existing coverage, new record-level checks and unqualified runtime adapters. Product teams retain implementation ownership; Gauntlet owns neutral test definitions.

## Actual pinned-library probe

`agent_harness_probe.py` tests the exact public Agent Harness module at the source commit in the registry. Supply the approved module as a local file. The probe rejects other bytes before importing it; no network, credentials or external business effects are needed. It uses synthetic SQLite effects and examiner readback, not worker claims, to check five cases (claim-only, completion after continued work, negative worker claim with a real readback, incomplete work, and resume). The checked-in report records the observed run. The same operator supplies both callbacks, so this is not independent product qualification.

Other source mappings remain record-level only; their runtime probes have not been implemented. The public MCP contract interface is unchanged.
