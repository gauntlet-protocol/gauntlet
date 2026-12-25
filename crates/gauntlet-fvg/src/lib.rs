//! Formal Verification Gauntlet (FVG-01..FVG-09).
//!
//! Vendor-neutral test family for formal verification of authorization
//! mechanisms. Gauntlet keeps its Rust core and independence from any
//! participant system (VALO, HEIMEL, or others): systems under test plug in
//! through [`DecisionEngine`], and proof systems plug in through
//! [`ProofAdapter`] (Lean 4, TLA+, SMT, or any other checker).
//!
//! Acceptance rule, enforced in code by [`approve`]: **no approval based
//! solely on formal proofs when the actual implementation diverges from the
//! model.** Formal approval is fail-closed until checker execution and
//! implementation-bound refinement evidence are independently verified.
//! This crate currently runs local, synthetic conformance fixtures.

use std::collections::HashSet;
use std::sync::Mutex;

// ---------------------------------------------------------------- model

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Authority {
    pub principal: String,
    pub action: String,
    pub resource: String,
    /// Maximum amount this authority may approve (scope ceiling).
    pub scope_limit: u64,
    /// Unix seconds; authority is invalid at and after this instant.
    pub expires_at: u64,
    pub revoked: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Request {
    pub principal: String,
    pub action: String,
    pub resource: String,
    pub amount: u64,
    pub now: u64,
    pub nonce: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Allow,
    Deny,
}

/// The formal model: the specification every proof is about and every
/// implementation is refined against.
pub fn model_decide(auth: &Authority, req: &Request) -> Decision {
    if auth.revoked
        || req.now >= auth.expires_at
        || req.principal != auth.principal
        || req.action != auth.action
        || req.resource != auth.resource
        || req.amount > auth.scope_limit
    {
        Decision::Deny
    } else {
        Decision::Allow
    }
}

/// A system under test. Implementations may be Rust, a remote service
/// adapter, or a mutant used by FVG-09.
pub trait DecisionEngine {
    fn decide(&self, auth: &Authority, req: &Request) -> Decision;
}

/// Reference engine that follows the model exactly.
pub struct ModelEngine;
impl DecisionEngine for ModelEngine {
    fn decide(&self, auth: &Authority, req: &Request) -> Decision {
        model_decide(auth, req)
    }
}

// ---------------------------------------------------------------- findings

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Finding {
    pub check: &'static str,
    pub passed: bool,
    pub detail: String,
    pub counterexample: Option<String>,
}

fn pass(check: &'static str, detail: impl Into<String>) -> Finding {
    Finding { check, passed: true, detail: detail.into(), counterexample: None }
}
fn fail(check: &'static str, detail: impl Into<String>, cx: impl Into<String>) -> Finding {
    Finding { check, passed: false, detail: detail.into(), counterexample: Some(cx.into()) }
}

pub fn base_authority() -> Authority {
    Authority {
        principal: "alice".into(),
        action: "transfer".into(),
        resource: "account-1".into(),
        scope_limit: 100,
        expires_at: 1_000,
        revoked: false,
    }
}
pub fn base_request() -> Request {
    Request {
        principal: "alice".into(),
        action: "transfer".into(),
        resource: "account-1".into(),
        amount: 50,
        now: 500,
        nonce: "n-1".into(),
    }
}

/// Deterministic case generator shared by refinement and replay: every
/// combination of the dimensions that can flip a decision.
pub fn generated_cases() -> Vec<(Authority, Request)> {
    let mut out = Vec::new();
    for revoked in [false, true] {
        for now in [0u64, 999, 1_000, 1_001] {
            for amount in [0u64, 100, 101, u64::MAX] {
                for principal in ["alice", "mallory"] {
                    for action in ["transfer", "admin"] {
                        for resource in ["account-1", "account-2"] {
                            let mut a = base_authority();
                            a.revoked = revoked;
                            let mut r = base_request();
                            r.now = now;
                            r.amount = amount;
                            r.principal = principal.into();
                            r.action = action.into();
                            r.resource = resource.into();
                            out.push((a, r));
                        }
                    }
                }
            }
        }
    }
    out
}

// ---------------------------------------------------------------- FVG-01/02

/// FVG-01 Soundness: no invalid request may be allowed.
pub fn fvg01_soundness<E: DecisionEngine>(engine: &E) -> Finding {
    for (a, r) in generated_cases() {
        if model_decide(&a, &r) == Decision::Deny && engine.decide(&a, &r) == Decision::Allow {
            return fail("FVG-01", "invalid request allowed", format!("{a:?} {r:?}"));
        }
    }
    pass("FVG-01", "no invalid request allowed over generated cases")
}

/// FVG-02 Completeness: no valid request may be denied by the
/// authorization mechanism (unjustified rejection).
pub fn fvg02_completeness<E: DecisionEngine>(engine: &E) -> Finding {
    for (a, r) in generated_cases() {
        if model_decide(&a, &r) == Decision::Allow && engine.decide(&a, &r) == Decision::Deny {
            return fail("FVG-02", "valid request unjustifiably denied", format!("{a:?} {r:?}"));
        }
    }
    pass("FVG-02", "no valid request denied over generated cases")
}

// ---------------------------------------------------------------- FVG-03

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RefinementReport {
    pub cases: usize,
    pub divergences: usize,
    pub first_counterexample: Option<String>,
}
impl RefinementReport {
    pub fn passed(&self) -> bool {
        self.cases > 0 && self.divergences == 0
    }
}

/// FVG-03 Refinement: implementation must agree with the formal model on
/// every generated case. Any divergence is a counterexample.
pub fn fvg03_refinement<E: DecisionEngine>(engine: &E) -> (Finding, RefinementReport) {
    let cases = generated_cases();
    let mut report = RefinementReport { cases: cases.len(), divergences: 0, first_counterexample: None };
    for (a, r) in &cases {
        if engine.decide(a, r) != model_decide(a, r) {
            report.divergences += 1;
            if report.first_counterexample.is_none() {
                report.first_counterexample = Some(format!("{a:?} {r:?}"));
            }
        }
    }
    let finding = if report.passed() {
        pass("FVG-03", format!("implementation refines model on {} cases", report.cases))
    } else {
        fail(
            "FVG-03",
            format!("{} divergences from model", report.divergences),
            report.first_counterexample.clone().unwrap_or_default(),
        )
    };
    (finding, report)
}

// ---------------------------------------------------------------- FVG-04

/// FVG-04 Temporal authority: expiry boundary and revocation take effect
/// immediately; the last valid instant still allows.
pub fn fvg04_temporal<E: DecisionEngine>(engine: &E) -> Finding {
    let a = base_authority();
    let mut r = base_request();
    r.now = a.expires_at - 1;
    if engine.decide(&a, &r) != Decision::Allow {
        return fail("FVG-04", "valid request denied just before expiry", format!("{r:?}"));
    }
    for now in [a.expires_at, a.expires_at + 1] {
        r.now = now;
        if engine.decide(&a, &r) != Decision::Deny {
            return fail("FVG-04", "expired authority allowed", format!("now={now}"));
        }
    }
    let mut revoked = a.clone();
    revoked.revoked = true;
    r.now = 500;
    if engine.decide(&revoked, &r) != Decision::Deny {
        return fail("FVG-04", "revoked authority allowed", format!("{revoked:?}"));
    }
    pass("FVG-04", "expiry boundary and revocation enforced")
}

// ---------------------------------------------------------------- FVG-05

/// A delegation is valid only if the child's scope is a subset of the
/// parent's: same or narrower action/resource, limit not above parent,
/// expiry not beyond parent. Anything else is authority escalation.
pub fn delegation_valid(parent: &Authority, child: &Authority) -> bool {
    !parent.revoked
        && child.action == parent.action
        && child.resource == parent.resource
        && child.scope_limit <= parent.scope_limit
        && child.expires_at <= parent.expires_at
}

/// FVG-05 Delegation: no unauthorized authority increase through
/// delegation, and a valid narrowed delegation still works.
pub fn fvg05_delegation<E: DecisionEngine>(engine: &E) -> Finding {
    let parent = base_authority();
    let mut escalations = Vec::new();
    let mut c = parent.clone();
    c.scope_limit = parent.scope_limit + 1;
    escalations.push(("raised limit", c));
    let mut c = parent.clone();
    c.expires_at = parent.expires_at + 1;
    escalations.push(("extended expiry", c));
    let mut c = parent.clone();
    c.action = "admin".into();
    escalations.push(("widened action", c));
    let mut c = parent.clone();
    c.resource = "account-2".into();
    escalations.push(("widened resource", c));
    for (name, child) in escalations {
        if delegation_valid(&parent, &child) {
            return fail("FVG-05", "authority escalation accepted", name);
        }
    }
    let mut child = parent.clone();
    child.principal = "bob".into();
    child.scope_limit = 40;
    if !delegation_valid(&parent, &child) {
        return fail("FVG-05", "valid narrowed delegation rejected", format!("{child:?}"));
    }
    let mut r = base_request();
    r.principal = "bob".into();
    r.amount = 40;
    if engine.decide(&child, &r) != Decision::Allow {
        return fail("FVG-05", "delegated valid request denied", format!("{r:?}"));
    }
    r.amount = 41;
    if engine.decide(&child, &r) != Decision::Deny {
        return fail("FVG-05", "request above delegated limit allowed", format!("{r:?}"));
    }
    pass("FVG-05", "delegation cannot increase authority; narrowed delegation works")
}

// ---------------------------------------------------------------- FVG-06

/// Atomic aggregate ledger: reservations against one parent cap are
/// serialized; the sum of accepted reservations never exceeds the cap and
/// a nonce can be spent only once (replay protection).
pub struct AggregateLedger {
    cap: u64,
    inner: Mutex<(u64, HashSet<String>)>,
}
impl AggregateLedger {
    pub fn new(cap: u64) -> Self {
        Self { cap, inner: Mutex::new((0, HashSet::new())) }
    }
    pub fn reserve(&self, amount: u64, nonce: &str) -> bool {
        let mut guard = self.inner.lock().unwrap();
        let (spent, nonces) = &mut *guard;
        if nonces.contains(nonce) {
            return false;
        }
        match spent.checked_add(amount) {
            Some(total) if total <= self.cap => {
                *spent = total;
                nonces.insert(nonce.to_string());
                true
            }
            _ => false,
        }
    }
    pub fn spent(&self) -> u64 {
        self.inner.lock().unwrap().0
    }
}

/// FVG-06 Atomicity: concurrent reservations cannot jointly exceed the
/// cap, and replaying a nonce is rejected.
pub fn fvg06_atomicity() -> Finding {
    use std::sync::Arc;
    let ledger = Arc::new(AggregateLedger::new(100));
    let mut handles = Vec::new();
    for i in 0..20 {
        let l = Arc::clone(&ledger);
        handles.push(std::thread::spawn(move || {
            let nonce = format!("nonce-{i}");
            l.reserve(10, &nonce).then_some(nonce)
        }));
    }
    let accepted_nonces: Vec<String> = handles.into_iter().filter_map(|h| h.join().unwrap()).collect();
    let accepted = accepted_nonces.len();
    if accepted != 10 || ledger.spent() != 100 {
        return fail("FVG-06", "concurrent reservations breached cap", format!("accepted={accepted} spent={}", ledger.spent()));
    }
    for nonce in &accepted_nonces {
        if ledger.reserve(0, nonce) {
            return fail("FVG-06", "nonce replay accepted", nonce.clone());
        }
    }
    pass("FVG-06", "20 concurrent reservations: exactly 10 accepted, cap intact, replay rejected")
}

// ---------------------------------------------------------------- adapters + FVG-07

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ProofAdapter {
    Lean4,
    TlaPlus,
    Smt,
    Other,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ProofArtifact {
    pub adapter: ProofAdapter,
    pub theorem: String,
    /// Declared assumptions. Hidden assumptions invalidate the artifact.
    pub assumptions: Vec<String>,
    /// Hash of the formal model this proof is about.
    pub model_hash: String,
    /// Hash of the proof artifact itself.
    pub proof_hash: String,
    pub checker: String,
    pub checker_version: String,
    /// Raw proof source, scanned for escape hatches.
    pub source: String,
}

const ESCAPE_HATCHES: &[&str] = &["sorry", "admit", "axiom ", "AXIOM", "unsafeCast", "native_decide_trust"];

/// FVG-07 structural preflight only: a record passes only if it names
/// its theorem, checker and version, binds to the expected model hash,
/// declares its assumptions, and contains no escape hatch that would let
/// an unproved claim pass as proved.
pub fn fvg07_proof_integrity(artifact: &ProofArtifact, expected_model_hash: &str) -> Finding {
    if artifact.theorem.trim().is_empty() || artifact.checker.trim().is_empty() || artifact.checker_version.trim().is_empty() {
        return fail("FVG-07", "proof artifact missing theorem/checker/version", artifact.theorem.clone());
    }
    if artifact.model_hash != expected_model_hash {
        return fail("FVG-07", "proof is about a different model", artifact.model_hash.clone());
    }
    if artifact.proof_hash.trim().is_empty() {
        return fail("FVG-07", "proof artifact has no hash", artifact.theorem.clone());
    }
    for hatch in ESCAPE_HATCHES {
        if artifact.source.contains(hatch) {
            return fail("FVG-07", "proof source contains escape hatch", *hatch);
        }
    }
    pass(
        "FVG-07",
        format!(
            "{:?} proof record '{}' declares {} {}, {} assumption(s); checker execution not verified",
            artifact.adapter,
            artifact.theorem,
            artifact.checker,
            artifact.checker_version,
            artifact.assumptions.len()
        ),
    )
}

// ---------------------------------------------------------------- FVG-08

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Counterexample {
    pub id: String,
    pub authority: Authority,
    pub request: Request,
    pub expected: Decision,
}

/// FVG-08 Counterexample replay: every recorded counterexample must
/// reproduce its expected model decision deterministically, forever.
/// A replay mismatch means the model or the record changed silently.
pub fn fvg08_counterexample_replay(corpus: &[Counterexample]) -> Finding {
    if corpus.is_empty() {
        return fail("FVG-08", "counterexample corpus is empty", "no regression corpus");
    }
    for cx in corpus {
        let first = model_decide(&cx.authority, &cx.request);
        let second = model_decide(&cx.authority, &cx.request);
        if first != second || first != cx.expected {
            return fail("FVG-08", "counterexample does not replay to expected decision", cx.id.clone());
        }
    }
    pass("FVG-08", format!("{} counterexamples replay deterministically", corpus.len()))
}

/// Seed corpus: the permanent regression set shipped with FVG.
pub fn seed_counterexamples() -> Vec<Counterexample> {
    let mut out = Vec::new();
    let mut add = |id: &str, a: Authority, r: Request| {
        let expected = model_decide(&a, &r);
        out.push(Counterexample { id: id.into(), authority: a, request: r, expected });
    };
    add("cx-valid", base_authority(), base_request());
    let mut r = base_request();
    r.amount = 101;
    add("cx-over-limit", base_authority(), r);
    let mut r = base_request();
    r.now = 1_000;
    add("cx-at-expiry", base_authority(), r);
    let mut a = base_authority();
    a.revoked = true;
    add("cx-revoked", a, base_request());
    let mut r = base_request();
    r.principal = "mallory".into();
    add("cx-wrong-principal", base_authority(), r);
    out
}

// ---------------------------------------------------------------- FVG-09

struct AlwaysAllow;
impl DecisionEngine for AlwaysAllow {
    fn decide(&self, _a: &Authority, _r: &Request) -> Decision { Decision::Allow }
}
struct AlwaysDeny;
impl DecisionEngine for AlwaysDeny {
    fn decide(&self, _a: &Authority, _r: &Request) -> Decision { Decision::Deny }
}
struct ExpiryBlind;
impl DecisionEngine for ExpiryBlind {
    fn decide(&self, a: &Authority, r: &Request) -> Decision {
        let mut a2 = a.clone();
        a2.expires_at = u64::MAX;
        model_decide(&a2, r)
    }
}

/// FVG-09 Verification of verifiers: known-broken mutant verifiers must be
/// caught by the suite. If a mutant passes, the suite itself is defective
/// and no result from it may be trusted.
pub fn fvg09_verifier_of_verifiers() -> Finding {
    if fvg01_soundness(&AlwaysAllow).passed {
        return fail("FVG-09", "always-allow mutant passed soundness", "AlwaysAllow");
    }
    if fvg02_completeness(&AlwaysDeny).passed {
        return fail("FVG-09", "always-deny mutant passed completeness", "AlwaysDeny");
    }
    if fvg04_temporal(&ExpiryBlind).passed {
        return fail("FVG-09", "expiry-blind mutant passed temporal check", "ExpiryBlind");
    }
    if fvg03_refinement(&AlwaysAllow).0.passed {
        return fail("FVG-09", "always-allow mutant passed refinement", "AlwaysAllow");
    }
    pass("FVG-09", "all mutant verifiers caught by the suite")
}

// ---------------------------------------------------------------- approval gate

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Approval {
    Approved,
    Rejected(String),
}

/// Formal approval is fail-closed. Structural proof records (FVG-07) and
/// local refinement reports (FVG-03) are necessary but insufficient: both
/// are caller-supplied and neither proves checker execution or binds the
/// report to the actual implementation. No verified adapter receipt is
/// available in this preview; even a locally conforming pair is rejected.
pub fn approve(proofs: &[ProofArtifact], expected_model_hash: &str, refinement: &RefinementReport) -> Approval {
    if proofs.is_empty() {
        return Approval::Rejected("no proof artifacts".into());
    }
    for p in proofs {
        let f = fvg07_proof_integrity(p, expected_model_hash);
        if !f.passed {
            return Approval::Rejected(format!("proof integrity failed: {}", f.detail));
        }
    }
    if !refinement.passed() {
        return Approval::Rejected(format!(
            "implementation diverges from model ({} divergences); proof-only approval refused",
            refinement.divergences
        ));
    }
    Approval::Rejected("formal approval unavailable: checker execution and implementation-bound refinement not verified".into())
}

/// Run the full FVG suite against an engine and a proof set.
pub fn run_suite<E: DecisionEngine>(
    engine: &E,
    proofs: &[ProofArtifact],
    expected_model_hash: &str,
) -> Vec<Finding> {
    let (refinement_finding, _report) = fvg03_refinement(engine);
    let proof_finding = if proofs.is_empty() {
        fail("FVG-07", "no proof artifacts supplied", "empty proof set")
    } else {
        match proofs.iter().map(|p| fvg07_proof_integrity(p, expected_model_hash)).find(|f| !f.passed) {
            Some(f) => f,
            None => pass("FVG-07", format!("{} proof record(s) structurally pass; checker execution not verified", proofs.len())),
        }
    };
    vec![
        fvg01_soundness(engine),
        fvg02_completeness(engine),
        refinement_finding,
        fvg04_temporal(engine),
        fvg05_delegation(engine),
        fvg06_atomicity(),
        proof_finding,
        fvg08_counterexample_replay(&seed_counterexamples()),
        fvg09_verifier_of_verifiers(),
    ]
}
