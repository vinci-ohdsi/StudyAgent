import copy
import json
from pathlib import Path

import pytest

from study_agent_core.circe_review_contract import ReviewAttestation, ReviewSnapshot
from study_agent_core.circe_review_state import assess_review


def snapshot():
    path = Path(__file__).parent / "fixtures" / "circe_first" / "condition_repeated.json"
    expression = json.loads(path.read_text())
    row = expression["ConceptSets"][0]
    item = row["expression"]["items"][0]
    policies = {"sets": [{"id": row["id"], "name": row["name"], "items": [{
        "concept_id": item["concept"]["CONCEPT_ID"], "is_excluded": item["isExcluded"],
        "include_descendants": item["includeDescendants"], "include_mapped": item["includeMapped"],
    }]}]}
    return ReviewSnapshot(contract_version="circe-review-1", canonicalization_version="study-agent-json-1",
                          scope={"index": "Condition"}, concept_policies=policies, circe_expression=expression)


def approvals(item):
    d = item.digests()
    return [ReviewAttestation(decision="scope", scope_digest=d["scope"], explicitly_approved=True),
            ReviewAttestation(decision="concept_policies", scope_digest=d["scope"], concept_policies_digest=d["concept_policies"], explicitly_approved=True),
            ReviewAttestation(decision="expression", scope_digest=d["scope"], concept_policies_digest=d["concept_policies"], circe_expression_digest=d["circe_expression"], explicitly_approved=True)]


def test_review_sequence_and_restart_replay_for_two_clients():
    original = snapshot()
    decisions = approvals(original)
    for _client in ("shell", "web"):
        restored = ReviewSnapshot.model_validate_json(original.model_dump_json())
        for count, expected in [(0, "scope_approval_required"), (1, "concept_policy_approval_required"),
                                (2, "technical_validation_required"), (3, "technical_validation_required")]:
            replay = [ReviewAttestation.model_validate_json(x.model_dump_json()) for x in decisions[:count]]
            result = assess_review(restored, replay)
            assert result["stage"] == expected
            assert result["artifact_emission_authorized"] is False
            assert result["coverage"]["status"] == "unverified"
            assert result["expression_approval"]["status"] == "pending_technical_validation"


def test_mismatch_and_stale_decisions_cannot_advance():
    original = snapshot()
    decisions = approvals(original)
    changed = copy.deepcopy(original.model_dump())
    changed["circe_expression"]["ConceptSets"][0]["expression"]["items"][0]["includeMapped"] = True
    assert assess_review(ReviewSnapshot.model_validate(changed), decisions)["stage"] == "policy_expression_mismatch"
    changed = copy.deepcopy(original.model_dump())
    changed["concept_policies"]["sets"][0]["items"][0]["include_mapped"] = True
    changed["circe_expression"]["ConceptSets"][0]["expression"]["items"][0]["includeMapped"] = True
    result = assess_review(ReviewSnapshot.model_validate(changed), decisions)
    assert result["stage"] == "concept_policy_approval_required"
    assert "concept_policies_approval_stale" in result["attestation_errors"]
    changed["scope"]["index"] = "Drug"
    assert assess_review(ReviewSnapshot.model_validate(changed), decisions)["stage"] == "scope_approval_required"


def test_duplicate_decision_and_oversized_attestation_list_fail_closed():
    item = snapshot()
    decisions = approvals(item)
    result = assess_review(item, decisions + [decisions[0]])
    assert result["stage"] == "scope_approval_required"
    assert "scope_approval_ambiguous" in result["attestation_errors"]
    with pytest.raises(ValueError, match="too_many_attestations"):
        assess_review(item, decisions * 34)
