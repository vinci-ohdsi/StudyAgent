"""Requirement coverage for the exact, reconstructed first-slice expression."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .circe_review_contract import ReviewSnapshot, artifact_digest


def assess_bounded_requirements(snapshot: ReviewSnapshot) -> dict[str, Any]:
    """Compare explicitly reviewed requirements with the confirmed scope.

    Call only after the service confirms that the expression equals its fresh
    bounded reconstruction. This checks the declared ledger, not whether the
    narrative or clinical intent has been fully captured.
    """
    s = snapshot.scope
    expected = {
        "drug_index": ({"domain": "Drug", "set_id": 0, "term": s.get("drug_term")}, ["/PrimaryCriteria/CriteriaList/0/DrugExposure/CodesetId"]),
        "age": ({"operator": "gte", "years": s.get("age_gte_years"), "basis": s.get("age_basis")}, ["/PrimaryCriteria/CriteriaList/0/DrugExposure/Age"]),
        "drug_free_lookback": ({"days": s.get("drug_free_days"), "rule": s.get("drug_free_rule"), "end_day": -1}, ["/PrimaryCriteria/CriteriaList/0/DrugExposure/CorrelatedCriteria/CriteriaList/0"]),
        "supporting_condition": ({"set_id": 1, "term": s.get("condition_term"), "start_days": s.get("condition_start_days"), "end_days": s.get("condition_end_days"), "placement": s.get("condition_placement")}, ["/PrimaryCriteria/CriteriaList/0/DrugExposure/CorrelatedCriteria/CriteriaList/1"]),
        "prior_observation": ({"days": s.get("prior_observation_days")}, ["/PrimaryCriteria/ObservationWindow"]),
        "event_order": ({"value": s.get("event_order")}, ["/PrimaryCriteria/PrimaryCriteriaLimit", "/QualifiedLimit", "/ExpressionLimit"]),
        "fixed_exit": ({"index": "startDate", "offset_days": s.get("exit_offset_days")}, ["/EndStrategy/DateOffset"]),
        "era": ({"pad_days": s.get("era_pad_days")}, ["/CollapseSettings"]),
    }
    if s.get("pattern") in {"condition_repeated_v1", "condition_visit_overlap_v1"}:
        visit_case = s["pattern"] == "condition_visit_overlap_v1"
        expected = {
            "condition_index": ({"domain": "Condition", "set_id": 3 if visit_case else 0, "term": s.get("condition_term")}, ["/PrimaryCriteria/CriteriaList/0/ConditionOccurrence/CodesetId"]),
            "prior_observation": ({"days": s.get("prior_observation_days")}, ["/PrimaryCriteria/ObservationWindow"]),
            "event_order": ({"value": s.get("event_order")}, ["/PrimaryCriteria/PrimaryCriteriaLimit", "/QualifiedLimit", "/ExpressionLimit"]),
            "fixed_exit": ({"index": s.get("exit_anchor"), "offset_days": s.get("exit_offset_days")}, ["/EndStrategy/DateOffset"]),
            "era": ({"pad_days": s.get("era_pad_days")}, ["/CollapseSettings"]),
        }
        if visit_case:
            expected["visit_overlap"] = ({"set_id": 2, "term": s.get("visit_term"), "mode": s.get("visit_overlap")}, ["/AdditionalCriteria"])
    elif s.get("pattern") != "drug_condition_age_overlap_v1":
        return {"status": "incomplete", "results": [], "missing_kinds": [],
                "basis": "unsupported_scope_pattern", "clinical_review": "not_assessed"}
    counts = Counter(item.kind for item in snapshot.requirements)
    ids = Counter(item.id for item in snapshot.requirements)
    results = []
    for item in snapshot.requirements:
        if ids[item.id] != 1 or counts[item.kind] != 1:
            status = "ambiguous"
        elif item.kind not in expected:
            status = "unsupported"
        elif artifact_digest(item.parameters) != artifact_digest(expected[item.kind][0]):
            status = "scope_mismatch"
        else:
            status = "covered"
        results.append({"id": item.id, "kind": item.kind, "status": status,
                        "evidence_paths": expected[item.kind][1] if status == "covered" else []})
    missing = sorted(set(expected) - set(counts))
    complete = bool(snapshot.requirements) and not missing and all(row["status"] == "covered" for row in results)
    return {"status": "complete" if complete else "incomplete", "results": results, "missing_kinds": missing,
            "basis": "reviewed_ledger_and_exact_bounded_reconstruction_only",
            "clinical_review": "not_assessed"}
