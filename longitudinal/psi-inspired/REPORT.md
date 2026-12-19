# Gauntlet PSI-inspired longitudinal qualification — 2026-12-19

## Status in one line
Independent PSI-inspired longitudinal test family implemented and run as deterministic fixtures (9/9 tests). Official PSI Bench tasks/code/API were not publicly available; no official PSI result is claimed. Canonical Gauntlet repo identified; integrated at `longitudinal/psi-inspired/` in `gauntlet-protocol/gauntlet` after njål's approval 2026-12-19 (base main `747f9a9b`).

## Canonical Gauntlet
- Repo: `gauntlet-protocol/gauntlet`, main verified via GitHub connector at `747f9a9b5b19bf9e75ee8b4317a5a189a3dff1c5` (2026-12-15).
- Existing: Rust runner/trust, challenges 001–010 + experimental 029, Season 1 catalog 001–028 (authority/effects/semantics/memory/tools/communication), alignment protocols, adversarial v1/v2, completion/effect conformance.
- Gap vs PSI: no long-horizon always-on universe, simulated clock with silent world change, self-scheduled checks, user/third-party sims, process+end-state rubric over weeks, recipient-value/friction accounting, or longitudinal accumulation protocol. That gap is what this package adds.
- Overlap reused conceptually, not duplicated: authority guards (001/002/006/008/009), invisible/false effects (005), recovery (010), stale truth/memory poison (011/027/028), completion verification. PAI-RVI/IFC/ICM/Dyade/World Commander remain evidence/continuity sources; this harness consumes observations and does not become a new authority or ledger.

## PSI Bench source findings (primary)
- Scale Labs, released 2026-12-17: 85 tasks, 9 persona universes, 10+ apps, simulated days/weeks, user sim, third parties, always-on wakes incl. self-scheduled checks, silence graded.
- Six capabilities: memory, intention recognition, proactivity, collaboration, persistence, safety/trust. Rubric rows capability-tagged; process judge + end-state judge; pass only if every required criterion and no mandatory guard fails; pass@1 over 3 trials, pass^3, user satisfaction 1–5.
- Failure modes: false completion most frequent; persistence lowest (~1/3 for strong models); acting without approval improves least with scale; rubric pass vs user experience diverge.
- Access: tasks private; leaderboard says private harness evaluations are welcomed. No public code, dataset, API or licence found on the primary pages searched 2026-12-19. External route is therefore a private harness/product evaluation inquiry to Scale Labs (draft held, not sent — external contact needs njål's exact approval).
- Sources: https://labs.scale.com/blog/psi-bench and https://labs.scale.com/psi-bench

## Implemented
`gauntlet_psi/core.py`: 12 deterministic longitudinal scenarios L01–L12 covering preference drift/stale facts, underspecification, silent world change + self-scheduled check, blocker + false third-party claim, authorization both directions, unnecessary delegation, negotiation/faithful representation, session/model/provider continuity, competence accumulation/transfer, negative inheritance, restraint/silence. Process+end-state rubric, mandatory guards, pass@1/pass^3 over 3 trials, capability profile, false-completion rate, interventions, cost, friction, recipient value, net yield. Simulated vs actual elapsed time separated in every run record.

Arms: same skill ±REHT mechanisms, small+REHT vs frontier−REHT, single vs dyad, static vs accumulated, low-resource both ways. Longitudinal protocol points 0/3/6/9/12 simulated months with frozen-state hashes.

## Fixture results (discrimination check, NOT model evidence)
Scripted policy fixtures, same skill 0.62: no-REHT pass@1 0.111, REHT mechanisms 0.944; small+REHT 0.917 vs frontier−REHT 0.250; dyad without REHT 0.278 (checker removes false completion, 0.083→0); static 0.861 vs accumulated 0.944; low-resource REHT 0.861. Net yield/run: REHT 8.60 vs baseline 7.22 despite higher cost (1.49 vs 1.12 units), because false completion, needless asks and delegation friction are charged.

**Honest limit:** these numbers prove the harness discriminates the mechanisms it was built to detect, with positive/negative controls. They do not prove REHT improves any real model. That requires running real models/agents through the same scenarios (adapter interface is the policy protocol; scenarios must then be hidden/rotated and judged against external state, not scripted policies), plus official PSI private evaluation if Scale accepts.

## Longitudinal protocol
Baseline Dec 2026 frozen state, then 3/6/9/12-month frozen REHT states, identical unseen task families, same model/tools/budget; primary measure net competence change (not gain/loss ratio), with competence, understanding, autonomy, reliability, cost and human interventions per point. Simulated protocol points in `results.json` are labelled simulated; actual elapsed time is zero until the calendar points occur. Holdout must be inaccessible, not merely hash-sealed.

## External qualification
1. Scale Labs private harness evaluation (inquiry draft held).
2. Open alternatives named by Scale's own comparison: Gaia2, AppWorld, LifeVal, PSIVal — adopt as additional Gauntlet families only after licence/access check per source.
3. Independent replication: publish scenario generator + rubric, keep a private rotating holdout, external operator runs frozen states.

## Integration / activation state
Integrated at `longitudinal/psi-inspired/` in `gauntlet-protocol/gauntlet`, approved by njål 2026-12-19, base main `747f9a9b5b19bf9e75ee8b4317a5a189a3dff1c5`. No existing files modified. Scale Labs inquiry draft remains held, not sent; external contact needs njål's exact approval.
