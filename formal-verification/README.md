# Formal Verification Gauntlet (FVG)

Vendor-neutral test family for formal verification of authorization
mechanisms. Gauntlet keeps its Rust core (`crates/gauntlet-fvg`) and its
independence from VALO and HEIMEL: systems under test plug in through the
`DecisionEngine` trait, proof systems through `ProofAdapter`
(Lean 4, TLA+, SMT, or any other checker). No participant is a privileged
oracle.

## Scope and acceptance criterion

**LOCAL synthetic preview, not formal qualification or certification.** The nine checks exercise a small reference model. FVG-05 uses the local delegation predicate; FVG-06 exercises an in-memory mutex ledger, not persistence or distributed execution; FVG-08 replays reference-model fixtures. FVG-07 is a structural record preflight, not a cryptographic proof or checker attestation. External formal checkers and participant adapters are not wired to the approval path.

**No approval based solely on formal proofs when the actual implementation
diverges from the model.** The `approve()` boundary refuses missing or structurally invalid proof records and divergent refinement reports. It also rejects apparently conforming inputs until actual checker execution and implementation-bound refinement are independently verified. A local fixture PASS never implies formal approval.

## Test family

| ID | Name | What it catches |
|---|---|---|
| FVG-01 | Soundness | Invalid requests allowed |
| FVG-02 | Completeness | Valid requests unjustifiably denied |
| FVG-03 | Refinement | Implementation diverges from formal model |
| FVG-04 | Temporal Authority | Expiry boundary and revocation not enforced |
| FVG-05 | Delegation | Authority escalation through delegation |
| FVG-06 | Atomicity | Concurrent reservations jointly exceed cap; nonce replay |
| FVG-07 | Proof Integrity | Escape hatches (`sorry`, `admit`, hidden axioms), wrong model hash, unnamed checker |
| FVG-08 | Counterexample Replay | Recorded counterexamples no longer reproduce; empty corpus |
| FVG-09 | Verification of Verifiers | Mutant verifiers (always-allow, always-deny, expiry-blind) pass the suite |

Two equal correctness requirements run through the family: no invalid
action shall be allowed, and no valid action shall be rejected by the
authorization mechanism.

## Adapters

Example model statements for each adapter live in `adapters/`:

- `adapters/Authority.lean` — Lean 4 model and soundness/completeness statements
- `adapters/Authority.tla` — TLA+ temporal specification
- `adapters/authority.smt2` — SMT encoding for solver checking

Adapters produce `ProofArtifact` records (theorem, declared assumptions,
model hash, proof hash, checker and version, source). FVG-07 checks record structure only; external checker execution, digest verification, checker trust, and actual participant refinement remain required before formal approval. These three files are example specifications, not executable adapter integrations.

## Counterexamples

`counterexamples/` holds the permanent regression corpus description.
Every divergence found by FVG-03 in a real system should be added there
and replayed by FVG-08 forever.

## Run

```bash
cargo test -p gauntlet-fvg
```
