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

The public MCP contract interface is unchanged.


## Pinned cross-repository replay matrix

The matrix covers all 14 remaining source mappings: twelve selected upstream runtime test replays and two static standards/schema checks. It preserves the difference between a product's own test assertions, Gauntlet-owned receiver readback, and independent assurance.

- `python3 -B protocols/alignment/fetch_runtime_sources.py NEW_DIRECTORY` fetches only the pinned public repositories and checks extracted file hashes against the immutable source lock.
- Install dependencies in a disposable environment using runtime-python-requirements.txt. Use Node v22.23.3 and an explicitly approved tsx 4.23.13 loader. The local replay was performed with these versions. The runner accepts explicit paths to the Node executable and tsx loader.
- `python -B protocols/alignment/runtime_matrix.py DIRECTORY --node /path/to/node --tsx-loader /path/to/tsx/dist/loader.mjs --approve-local-sources`
- `python -B protocols/alignment/receiver_probes.py DIRECTORY --approve-local-sources`
- `python3 -B protocols/alignment/verify_runtime_reports.py` checks the committed report inventory and assurance labels.

The local matrix report has thirteen passing source checks and one incomplete check (PR Verification Lab: seven passed, two skipped because Node is absent from the host default path). A separate GitHub Actions check executes the pinned PR Verification Lab on a disposable runner with Node available in the default path; its status is recorded by CI, not substituted into the local report. The receiver probe report adds twelve Gauntlet-owned checks against the actual Heimel and Dyade libraries with direct SQLite readback. All are synthetic and under the same operator. No sandbox or independent assurance is inferred from environment sanitization. Only trusted public source is approved for local execution. No live model campaign, external production effect, or independently operated verifier is implied.

The REHT and RACS checks are static conformance, not runtime implementations. The runtime source lock is an integrity snapshot of the extracted public sources, not an independently authenticated statement of publisher identity. Runtime reports preserve skips and errors; no silent retries or status promotion.
