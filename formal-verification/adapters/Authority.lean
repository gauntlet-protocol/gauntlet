-- Lean 4 adapter example: authorization model mirrored from
-- crates/gauntlet-fvg (model_decide). Proofs about this model are
-- submitted to FVG as ProofArtifact records and checked by FVG-07;
-- approval additionally requires FVG-03 refinement of the implementation.

structure Authority where
  principal : String
  action : String
  resource : String
  scopeLimit : Nat
  expiresAt : Nat
  revoked : Bool

structure Request where
  principal : String
  action : String
  resource : String
  amount : Nat
  now : Nat

def decide (a : Authority) (r : Request) : Bool :=
  !a.revoked && r.now < a.expiresAt && r.principal == a.principal &&
  r.action == a.action && r.resource == a.resource && r.amount <= a.scopeLimit

-- FVG-01 Soundness: an allowed request is within scope, unexpired, unrevoked.
theorem soundness (a : Authority) (r : Request) (h : decide a r = true) :
    r.amount <= a.scopeLimit ∧ r.now < a.expiresAt ∧ a.revoked = false := by
  simp [decide] at h
  exact ⟨h.2.2.2.2.2, h.2.1, by simpa using h.1⟩

-- FVG-02 Completeness: a request meeting every condition is allowed.
theorem completeness (a : Authority) (r : Request)
    (h1 : a.revoked = false) (h2 : r.now < a.expiresAt)
    (h3 : r.principal = a.principal) (h4 : r.action = a.action)
    (h5 : r.resource = a.resource) (h6 : r.amount <= a.scopeLimit) :
    decide a r = true := by
  simp [decide, h1, h2, h3, h4, h5, h6]
