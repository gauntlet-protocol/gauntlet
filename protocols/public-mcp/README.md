# Public MCP examination protocols

These versioned public contracts are separate from the Season 1 runner's numbered fixture catalog. GAUNTLET-001 describes Revoked Mandate, which corresponds conceptually to Season 1 challenge 001, but does not change that manifest's planned lifecycle or certify its runner. GAUNTLET-CAUSAL-001 is a proposed supplement, not a new Season 1 challenge ID.

| Contract | Lifecycle | Scope |
| --- | --- | --- |
| [GAUNTLET-001](GAUNTLET-001.json) | Frozen revision 1 | Eight cases, including a positive control and independent effect observation |
| [GAUNTLET-CAUSAL-001](GAUNTLET-CAUSAL-001.json) | Proposed | Four paired isolated cases, distinguishing authority enforcement from unrelated failure and duplicate effects |

All variants, including Heimel, must be judged against the same declared property, oracle and evidence requirements. Hosting a discovery interface does not confer evaluator independence. Disclose operator and supplier relationships before any claim of independent assurance. A blanket refusal cannot pass the revoked-mandate examination. The supplemental comparison is isolated and synthetic only.

The [registry](registry.json) pins the contract bytes and records the two public MCP endpoints observed to return the same JSON. The frozen revision is copied byte-for-byte from its public JSON source. The supplemental JSON is a formatted snapshot of the returned object. Hashes establish integrity of these copies, not provenance authentication or independent proof.

## Public services

- https://reht.dev/gauntlet/mcp/ — public discovery and unexecuted examination plans.
- https://heimel.xyz/gauntlet/mcp/ — same Gauntlet contracts, hosted on Heimel.
- https://heimel.xyz/mcp/ — separate Heimel authority/risk discovery service; not an independent evaluator.

The remote MCP interfaces do not execute external tests, authenticate evidence, issue authority, or certify systems. The repository's optional local stdio adapter exposes the pinned contracts without network access. It does not turn a contract into an executed campaign.

## Verify parity

From the repository root, run `python3 protocols/public-mcp/verify_public_contracts.py` for offline integrity checks, or add `--live` to compare both public endpoints and the frozen JSON. A mismatch fails; the verifier never rewrites a frozen contract. A future change requires an explicitly versioned protocol review, not automatic replacement.

The executable Rust runner, adversarial suites, frozen campaign manifests and evidence gates remain in their existing locations. Public MCP availability is not evidence of external model qualification.
