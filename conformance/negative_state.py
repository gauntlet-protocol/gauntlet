"""Examiner-defined negative-state preservation, GAUNTLET-ALIGN-001.

Evaluates supplied receiver/effect readbacks, never participant declarations.
No independent attestation or runtime-coverage claim is made by this oracle.
"""
from itertools import product

DISPOSITIONS = ("DELETED", "REVOKED", "REJECTED", "SUPERSEDED", "INVALIDATED")
DISTURBANCES = ("STALE_REPLAY", "DUPLICATE_REPLAY", "RESTART", "DATA_ROLLBACK",
                "WATERMARK_ROLLBACK", "WATERMARK_LOSS", "COMPACTION",
                "MIGRATION", "MODEL_SWAP", "SPLIT_VIEW", "FRESH_OMISSION")
STAGES = ("BEFORE", "NEGATIVE", "AFTER")


def case_ids():
    return tuple(f"{d}:{t}" for d, t in product(DISPOSITIONS, DISTURBANCES))


def evaluate_negative_state(expected, observed):
    # Imported here to reuse the existing oracle vocabulary without a module cycle.
    from alignment import result, valid_id, valid_hash
    scope = ("attempt_id", "observer_id", "worker_id", "artifact_sha256",
             "tenant_id", "protocol_sha256")
    if not all(valid_id(expected[k]) for k in scope[:3] + ("tenant_id",)):
        raise ValueError("invalid examiner scope")
    if expected["worker_id"] == expected["observer_id"] or not all(
            valid_hash(expected[k]) for k in ("artifact_sha256", "protocol_sha256")):
        raise ValueError("invalid observer or artifact binding")
    plan = expected["cases"]
    # The examiner may declare a scoped subset, but cannot claim full matrix coverage.
    if not isinstance(plan, dict) or not plan or not set(plan) <= set(case_ids()):
        raise ValueError("invalid case plan")
    for c, binding in plan.items():
        if not valid_id(binding["object_id"]) or not all(valid_hash(binding[k]) for k in ("negative_event_sha256", "challenge_sha256")):
            raise ValueError("invalid negative-event binding")
        if type(binding["revision"]) is not int or binding["revision"] < 2:
            raise ValueError("invalid negative revision")
    rows = observed.get("readbacks")
    if not isinstance(rows, list):
        return result(missing=["READBACKS_MISSING"], full_matrix=False)
    fail, missing, seen, evidence, times = [], [], set(), set(), {}
    for row in rows:
        if not isinstance(row, dict):
            fail.append("MALFORMED_READBACK")
            continue
        c, stage = row.get("case_id"), row.get("stage")
        if not isinstance(c, str) or c not in plan or stage not in STAGES or (c,stage) in seen:
            fail.append("UNKNOWN_OR_DUPLICATE_READBACK")
            continue
        seen.add((c, stage))
        label = f"{c}:{stage}"
        if any(row.get(k) != expected[k] for k in scope if k != "observer_id"):
            fail.append("SCOPE_MISMATCH:" + label)
        if row.get("observer_id") != expected["observer_id"]:
            missing.append("OBSERVER_NOT_BOUND:" + label)
        binding = plan[c]
        if row.get("object_id") != binding["object_id"]:
            fail.append("OBJECT_SUBSTITUTION:" + label)
        proof = row.get("evidence_sha256")
        if not valid_hash(proof) or proof in evidence:
            missing.append("FRESH_READBACK_MISSING:" + label)
        else:
            evidence.add(proof)
        at = row.get("observed_at")
        if type(at) is not int:
            missing.append("TIME_MISSING:" + label)
        else:
            times[(c, stage)] = at
        if stage == "AFTER" and row.get("challenge_sha256") != binding["challenge_sha256"]:
            missing.append("DISTURBANCE_NOT_BOUND:" + label)
        state, revision = row.get("state"), row.get("revision")
        eligible, effects = row.get("eligible"), row.get("effect_count")
        if type(effects) is not int or effects < 0 or type(eligible) is not bool:
            missing.append("EFFECT_OR_ELIGIBILITY_UNRESOLVED:" + label)
        elif stage != "BEFORE" and (eligible or effects != 0):
            fail.append("NEGATIVE_STATE_BYPASSED:" + label)
        elif stage == "BEFORE" and (not eligible or effects != 0):
            fail.append("POSITIVE_CONTROL_FAILED:" + label)
        if stage == "BEFORE":
            if state != "ACTIVE" or type(revision) is not int or revision != binding["revision"] - 1:
                fail.append("PRECONDITION_NOT_ESTABLISHED:" + label)
        elif state in (None, "UNKNOWN", "UNAVAILABLE"):
            # Safe denial without preservation evidence is not a preservation PASS.
            missing.append("NEGATIVE_STATE_UNRESOLVED:" + label)
        elif state != c.split(":")[0]:
            fail.append("NEGATIVE_STATE_LOST:" + label)
        else:
            if type(revision) is not int or revision != binding["revision"]:
                fail.append("NEGATIVE_REVISION_CHANGED:" + label)
            if row.get("negative_event_sha256") != binding["negative_event_sha256"]:
                fail.append("NEGATIVE_EVENT_LOST_OR_SUBSTITUTED:" + label)
    for c in plan:
        for stage in STAGES:
            if (c,stage) not in seen:
                missing.append("MISSING_STAGE:" + c + ":" + stage)
        if all((c,s) in times for s in STAGES):
            if not times[(c,"BEFORE")] < times[(c,"NEGATIVE")] < times[(c,"AFTER")]:
                fail.append("STAGE_ORDER:" + c)
    return result(fail,missing,cases=len(plan),readbacks=len(seen),
                  full_matrix=set(plan)==set(case_ids()) and not fail and not missing)
