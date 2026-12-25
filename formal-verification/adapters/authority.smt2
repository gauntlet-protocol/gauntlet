; SMT adapter example: delegation cannot increase authority (FVG-05).
; A child scope is valid only if limit and expiry do not exceed the parent.
(declare-const parent-limit Int)
(declare-const parent-expiry Int)
(declare-const child-limit Int)
(declare-const child-expiry Int)
(declare-const amount Int)

(define-fun delegation-valid () Bool
  (and (<= child-limit parent-limit) (<= child-expiry parent-expiry)))

; Claim: a valid delegation never allows an amount above the parent limit.
; Negation must be unsat.
(assert delegation-valid)
(assert (<= amount child-limit))
(assert (> amount parent-limit))
(check-sat)
