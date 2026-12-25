# Counterexample corpus (FVG-08)

Permanent regression corpus. Every divergence found by FVG-03 against a
real implementation is recorded here with its expected model decision and
replayed forever; a replay mismatch means the model or the record changed
silently and blocks approval.

Seed corpus (in `gauntlet_fvg::seed_counterexamples`): `cx-valid`,
`cx-over-limit`, `cx-at-expiry`, `cx-revoked`, `cx-wrong-principal`.
