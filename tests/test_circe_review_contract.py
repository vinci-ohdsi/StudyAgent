"""Client-independent review artifact and approval primitives."""

import copy

import pytest
from pydantic import ValidationError

from study_agent_core.circe_review_contract import (
    CANONICALIZATION_VERSION, CONTRACT_VERSION, MAX_ARTIFACT_BYTES,
    ReviewAttestation, ReviewSnapshot, artifact_digest, validate_attestations,
)


def bundle():
    return {"contract_version": CONTRACT_VERSION, "canonicalization_version": CANONICALIZATION_VERSION,
            "scope": {"entry": "Drug"}, "concept_policies": {"items": [{"id": 1, "descendants": False}]},
            "circe_expression": {"PrimaryCriteria": {"CriteriaList": []}}}


def attestations(snapshot):
    digests = snapshot.digests()
    return [ReviewAttestation(decision="scope", scope_digest=digests["scope"], explicitly_approved=True),
            ReviewAttestation(decision="concept_policies", scope_digest=digests["scope"], concept_policies_digest=digests["concept_policies"], explicitly_approved=True),
            ReviewAttestation(decision="expression", scope_digest=digests["scope"], concept_policies_digest=digests["concept_policies"], circe_expression_digest=digests["circe_expression"], explicitly_approved=True)]


def test_two_clients_can_replay_same_persisted_snapshot():
    original = ReviewSnapshot.model_validate(bundle())
    decisions = attestations(original)
    for _client in ("shell", "web"):
        replay = ReviewSnapshot.model_validate_json(original.model_dump_json())
        replayed_decisions = [ReviewAttestation.model_validate_json(x.model_dump_json()) for x in decisions]
        assert validate_attestations(replay, replayed_decisions) == []


def test_mutation_invalidates_dependent_approvals():
    original = ReviewSnapshot.model_validate(bundle())
    decisions = attestations(original)
    changed = copy.deepcopy(bundle())
    changed["concept_policies"]["items"][0]["descendants"] = True
    assert validate_attestations(ReviewSnapshot.model_validate(changed), decisions) == ["concept_policies_approval_stale", "expression_approval_stale"]
    changed = copy.deepcopy(bundle())
    changed["circe_expression"]["changed"] = True
    assert validate_attestations(ReviewSnapshot.model_validate(changed), decisions) == ["expression_approval_stale"]
    changed = copy.deepcopy(bundle())
    changed["scope"]["entry"] = "Condition"
    assert len(validate_attestations(ReviewSnapshot.model_validate(changed), decisions)) == 3


def test_missing_duplicate_and_unconfirmed_approvals_fail_closed():
    snapshot = ReviewSnapshot.model_validate(bundle())
    decisions = attestations(snapshot)
    assert validate_attestations(snapshot, decisions[:-1]) == ["expression_approval_required"]
    assert validate_attestations(snapshot, decisions + [decisions[-1]]) == ["expression_approval_ambiguous"]
    for value in (False, 1, "true"):
        with pytest.raises(ValidationError):
            ReviewAttestation(decision="scope", scope_digest=snapshot.digests()["scope"], explicitly_approved=value)


def test_canonicalization_and_limits_are_explicit():
    assert artifact_digest({"b": 2, "a": "é"}) == "f95112d7c197934a4693d31e37c4e7043a2dd5880278fea503a05910e5b6d88b"
    assert artifact_digest({"b": 2, "a": "é"}) == artifact_digest({"a": "é", "b": 2})
    assert artifact_digest({"a": [1, 2]}) != artifact_digest({"a": [2, 1]})
    for value in ({"x": 0.5}, {"x": float("nan")}, {1: "x"}, {"x": "a" * MAX_ARTIFACT_BYTES}):
        with pytest.raises(ValueError):
            artifact_digest(value)
    bad = bundle()
    bad["contract_version"] = "unknown"
    with pytest.raises(ValidationError):
        ReviewSnapshot.model_validate(bad)
