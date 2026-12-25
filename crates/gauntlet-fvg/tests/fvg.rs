use gauntlet_fvg::*;

fn lean_proof() -> ProofArtifact {
    ProofArtifact {
        adapter: ProofAdapter::Lean4,
        theorem: "soundness".into(),
        assumptions: vec![],
        model_hash: "model-v1".into(),
        proof_hash: "proof-abc".into(),
        checker: "lean".into(),
        checker_version: "4.x".into(),
        source: "theorem soundness : True := trivial".into(),
    }
}

struct Divergent;
impl DecisionEngine for Divergent {
    fn decide(&self, a: &Authority, r: &Request) -> Decision {
        // Implementation bug: ignores revocation.
        let mut a2 = a.clone();
        a2.revoked = false;
        model_decide(&a2, r)
    }
}

#[test]
fn full_suite_passes_for_model_engine() {
    let findings = run_suite(&ModelEngine, &[lean_proof()], "model-v1");
    assert_eq!(findings.len(), 9);
    for f in &findings {
        assert!(f.passed, "{} failed: {}", f.check, f.detail);
    }
}

#[test]
fn proof_only_approval_refused_when_implementation_diverges() {
    let (_f, report) = fvg03_refinement(&Divergent);
    assert!(!report.passed());
    match approve(&[lean_proof()], "model-v1", &report) {
        Approval::Rejected(reason) => assert!(reason.contains("proof-only"), "{reason}"),
        Approval::Approved => panic!("divergent implementation must not be approved on proofs alone"),
    }
}

#[test]
fn formal_approval_requires_more_than_structural_proofs_and_refinement() {
    let (_f, report) = fvg03_refinement(&ModelEngine);
    assert!(matches!(approve(&[lean_proof()], "model-v1", &report), Approval::Rejected(reason) if reason.contains("checker execution")));
    assert!(matches!(approve(&[], "model-v1", &report), Approval::Rejected(_)));
}

#[test]
fn proof_integrity_rejects_escape_hatches_and_wrong_model() {
    let mut p = lean_proof();
    p.source = "theorem soundness : False := by sorry".into();
    assert!(!fvg07_proof_integrity(&p, "model-v1").passed);
    let p = lean_proof();
    assert!(!fvg07_proof_integrity(&p, "other-model").passed);
    for adapter in [ProofAdapter::TlaPlus, ProofAdapter::Smt] {
        let mut p = lean_proof();
        p.adapter = adapter;
        assert!(fvg07_proof_integrity(&p, "model-v1").passed);
    }
}

#[test]
fn mutants_are_caught() {
    assert!(fvg09_verifier_of_verifiers().passed);
    assert!(!fvg01_soundness(&Divergent).passed);
}

#[test]
fn atomicity_and_replay() {
    assert!(fvg06_atomicity().passed);
    assert!(fvg08_counterexample_replay(&seed_counterexamples()).passed);
    assert!(!fvg08_counterexample_replay(&[]).passed);
}

#[test]
fn self_asserted_artifact_and_report_cannot_formally_approve() {
    let mut p = lean_proof();
    p.source = "not a checked Lean theorem".into();
    let report = RefinementReport { cases: 1, divergences: 0, first_counterexample: None };
    assert!(matches!(approve(&[p], "model-v1", &report), Approval::Rejected(_)), "unchecked artifact and self-asserted report must not be formally approved");
}

#[test]
fn atomicity_fixture_replays_an_actually_accepted_nonce() {
    for _ in 0..64 {
        assert!(fvg06_atomicity().passed, "fixture must not assume nonce-0 won the race");
    }
}
