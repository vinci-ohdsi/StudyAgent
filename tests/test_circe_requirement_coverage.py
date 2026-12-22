import copy

import pytest
from pydantic import ValidationError

from study_agent_core.circe_requirement_coverage import assess_bounded_requirements
from study_agent_core.circe_review_contract import ReviewAttestation, ReviewSnapshot, validate_attestations


def snapshot():
    scope = {"narrative": "Synthetic clinical cohort", "narrative_review": "complete", "pattern": "drug_condition_age_overlap_v1", "drug_term": "Synthetic drug", "condition_term": "Synthetic condition", "drug_vocabulary_ids": [], "condition_vocabulary_ids": [], "event_order": "first_qualifying",
             "age_gte_years": 18, "age_basis": "event_year_minus_birth_year", "prior_observation_days": 365,
             "drug_free_days": 180, "drug_free_rule": "overlaps", "condition_start_days": -365,
             "condition_end_days": 0, "condition_placement": "entry_qualification", "exit_offset_days": 30,
             "era_pad_days": 0}
    values = {
        "drug_index": {"domain": "Drug", "set_id": 0, "term": "Synthetic drug"},
        "age": {"operator": "gte", "years": 18, "basis": "event_year_minus_birth_year"},
        "drug_free_lookback": {"days": 180, "rule": "overlaps", "end_day": -1},
        "supporting_condition": {"set_id": 1, "term": "Synthetic condition", "start_days": -365, "end_days": 0, "placement": "entry_qualification"},
        "prior_observation": {"days": 365}, "event_order": {"value": "first_qualifying"},
        "fixed_exit": {"index": "startDate", "offset_days": 30}, "era": {"pad_days": 0},
    }
    ledger = [{"id": kind, "text": f"Reviewed {kind}", "kind": kind, "parameters": value, "source": "user"}
              for kind, value in values.items()]
    return ReviewSnapshot(contract_version="circe-review-1", canonicalization_version="study-agent-json-1",
                          scope=scope, requirements=ledger, concept_policies={}, circe_expression={})


def test_complete_reviewed_ledger_has_per_item_evidence():
    result = assess_bounded_requirements(snapshot())
    assert result["status"] == "complete"
    assert result["missing_kinds"] == []
    assert len(result["results"]) == 8
    assert all(item["status"] == "covered" and item["evidence_paths"] for item in result["results"])
    assert result["clinical_review"] == "not_assessed"


def test_missing_unknown_and_mismatched_requirements_fail_closed():
    item = snapshot()
    item.requirements.pop()
    assert "era" in assess_bounded_requirements(item)["missing_kinds"]
    item = snapshot()
    item.requirements[1].parameters["years"] = 21
    assert assess_bounded_requirements(item)["results"][1]["status"] == "scope_mismatch"
    item = snapshot()
    item.requirements[1].parameters["years"] = True
    assert assess_bounded_requirements(item)["results"][1]["status"] == "scope_mismatch"
    item = snapshot()
    item.requirements[1].kind = "unknown"
    result = assess_bounded_requirements(item)
    assert result["status"] == "incomplete"
    assert result["results"][1]["status"] == "unsupported"


def test_duplicates_and_corrections_are_explicit_and_approval_binds_ledger():
    item = snapshot()
    original = item.digests()
    approval = ReviewAttestation(decision="scope", scope_digest=original["scope"], explicitly_approved=True)
    item.requirements[0].text = "Corrected drug index"
    assert "scope_approval_stale" in validate_attestations(item, [approval])
    item = snapshot()
    item.requirements.append(copy.deepcopy(item.requirements[0]))
    assert assess_bounded_requirements(item)["results"][0]["status"] == "ambiguous"
    raw = snapshot().model_dump()
    raw["requirements"][0].update(source="user_correction", supersedes=None)
    with pytest.raises(ValidationError):
        ReviewSnapshot.model_validate(raw)
    raw["requirements"][0]["supersedes"] = "Original model proposal"
    revised = ReviewSnapshot.model_validate(raw)
    assert revised.requirements[0].supersedes == "Original model proposal"
