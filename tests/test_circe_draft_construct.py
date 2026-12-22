import copy
import json
from pathlib import Path

import pytest

from study_agent_mcp.tools.circe_draft_construct import construct_drug_condition_draft

FIXTURE = Path(__file__).parent / "fixtures" / "circe_first" / "drug_condition_age.json"


def inputs():
    scope = {"narrative": "Synthetic clinical cohort", "narrative_review": "complete", "pattern": "drug_condition_age_overlap_v1", "drug_term": "Synthetic drug", "condition_term": "Synthetic condition", "drug_vocabulary_ids": [], "condition_vocabulary_ids": [], "event_order": "first_qualifying",
             "age_gte_years": 18, "age_basis": "event_year_minus_birth_year", "prior_observation_days": 365,
             "drug_free_days": 180, "drug_free_rule": "overlaps", "condition_start_days": -365,
             "condition_end_days": 0, "condition_placement": "entry_qualification", "exit_offset_days": 30,
             "era_pad_days": 0}
    policies = {"sets": [{"id": 0, "name": "Synthetic drug", "items": [{"concept_id": 300001,
                 "is_excluded": False, "include_descendants": False, "include_mapped": False}]},
                {"id": 1, "name": "Synthetic condition", "items": [{"concept_id": 300002,
                 "is_excluded": False, "include_descendants": False, "include_mapped": False}]}]}
    return scope, policies


def test_constructor_reproduces_sql_tested_fixture_and_preserves_policy():
    scope, policies = inputs()
    before = copy.deepcopy((scope, policies))
    result = construct_drug_condition_draft(scope, policies)
    assert result["status"] == "draft"
    assert result["circe_expression"] == json.loads(FIXTURE.read_text())
    assert result["concept_policies"] == policies
    assert result["policy_comparison"]["status"] == "matched"
    assert result["approval"] == "not_approved"
    assert result["technical_validation"] == "not_run"
    assert (scope, policies) == before


@pytest.mark.parametrize("key,value", [("event_order", "first_raw"), ("event_order", "all_qualifying"), ("age_basis", "birthday"),
    ("drug_free_rule", "starts"), ("condition_placement", "attrition"), ("age_gte_years", True),
    ("prior_observation_days", 179), ("condition_start_days", 1)])
def test_unsupported_or_inconsistent_choices_fail_closed(key, value):
    scope, policies = inputs()
    scope[key] = value
    assert construct_drug_condition_draft(scope, policies)["status"] == "invalid_input"


def test_no_implicit_age_or_policy_flags_and_no_reversed_window():
    scope, policies = inputs()
    del scope["age_gte_years"]
    assert construct_drug_condition_draft(scope, policies)["status"] == "invalid_input"
    scope, policies = inputs()
    del policies["sets"][0]["items"][0]["include_mapped"]
    assert construct_drug_condition_draft(scope, policies)["status"] == "invalid_input"
    scope, policies = inputs()
    scope["condition_start_days"] = -1
    scope["condition_end_days"] = -2
    assert construct_drug_condition_draft(scope, policies)["status"] == "invalid_input"


def test_changed_parameters_and_policy_flags_are_explicit_in_draft():
    scope, policies = inputs()
    scope.update(age_gte_years=21, drug_free_days=100,
                 condition_start_days=-90, condition_end_days=-5, exit_offset_days=60, era_pad_days=2)
    policies["sets"][0]["items"][0]["include_descendants"] = True
    result = construct_drug_condition_draft(scope, policies)
    assert result["status"] == "draft"
    expr = result["circe_expression"]
    drug = expr["PrimaryCriteria"]["CriteriaList"][0]["DrugExposure"]
    assert drug["Age"]["Value"] == 21
    assert drug["CorrelatedCriteria"]["CriteriaList"][0]["EndWindow"]["Start"]["Days"] == 100
    assert drug["CorrelatedCriteria"]["CriteriaList"][1]["StartWindow"]["End"]["Days"] == 5
    assert expr["PrimaryCriteria"]["PrimaryCriteriaLimit"]["Type"] == "First"
    assert expr["ConceptSets"][0]["expression"]["items"][0]["includeDescendants"] is True
    assert expr["EndStrategy"]["DateOffset"]["Offset"] == 60
    assert expr["CollapseSettings"]["EraPad"] == 2


def approved_inputs(scope, policies):
    from study_agent_core.circe_review_contract import ReviewSnapshot
    snap = ReviewSnapshot(contract_version="circe-review-1", canonicalization_version="study-agent-json-1", scope=scope, requirements=[], concept_policies=policies, circe_expression={})
    d = snap.digests()
    return {"requirements": [], "scope_approval": {"decision": "scope", "scope_digest": d["scope"], "explicitly_approved": True},
            "policy_approval": {"decision": "concept_policies", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"], "explicitly_approved": True}}


@pytest.mark.acp
def test_acp_draft_is_unapproved_and_fails_closed_for_missing_or_changed_mcp_result():
    from study_agent_acp.agent import StudyAgent
    from study_agent_core.circe_review_contract import ReviewDraftRequest

    class Mcp:
        def __init__(self, tamper=False):
            self.tamper = tamper

        def list_tools(self):
            return []

        def call_tool(self, name, arguments):
            assert name == "circe_draft_drug_condition_age"
            result = construct_drug_condition_draft(**arguments)
            if self.tamper and result.get("status") == "draft":
                result["circe_expression"]["ConceptSets"][0]["expression"]["items"][0]["includeMapped"] = True
            return result

    scope, policies = inputs()
    request = ReviewDraftRequest(contract_version="circe-review-1", action="construct_draft", scope=scope, concept_policies=policies, **approved_inputs(scope, policies))
    assert StudyAgent(mcp_client=None).construct_circe_draft(request)["error"] == "mcp_unavailable"
    response = StudyAgent(mcp_client=Mcp()).construct_circe_draft(request)
    assert response["status"] == "draft"
    assert response["scope_approval"] == response["policy_approval"] == "attested"
    assert response["expression_approval"] == "not_approved"
    assert response["artifact_emission_authorized"] is False
    assert response["coverage"] == "unverified"
    assert StudyAgent(mcp_client=Mcp(tamper=True)).construct_circe_draft(request)["error"] == "draft_policy_integrity_failed"
    del scope["age_gte_years"]
    request = ReviewDraftRequest(contract_version="circe-review-1", action="construct_draft", scope=scope, concept_policies=policies, **approved_inputs(scope, policies))
    assert StudyAgent(mcp_client=Mcp()).construct_circe_draft(request)["status"] == "invalid_input"


@pytest.mark.acp
def test_versioned_route_dispatches_draft_action(monkeypatch):
    from study_agent_acp import server
    from study_agent_acp.agent import StudyAgent

    class Mcp:
        def list_tools(self):
            return []

        def call_tool(self, name, arguments):
            return construct_drug_condition_draft(**arguments)

    scope, policies = inputs()
    body = {"contract_version": "circe-review-1", "action": "construct_draft", "scope": scope, "concept_policies": policies, **approved_inputs(scope, policies)}
    handler = server.ACPRequestHandler.__new__(server.ACPRequestHandler)
    handler.path = "/flows/phenotype_make_computable"
    handler.headers = {}
    handler.debug = False
    handler.agent = StudyAgent(mcp_client=Mcp())
    captured = {}
    monkeypatch.setattr(server, "_read_json", lambda _: body)
    monkeypatch.setattr(server, "_write_json", lambda _, status, result: captured.update(http=status, result=result))
    handler.do_POST()
    assert captured["http"] == 200
    assert captured["result"]["status"] == "draft"
    assert captured["result"]["artifact_emission_authorized"] is False
    assert captured["result"]["circe_expression"] == json.loads(FIXTURE.read_text())

@pytest.mark.acp
def test_draft_rejects_missing_or_stale_approvals_without_calling_mcp():
    from pydantic import ValidationError
    from study_agent_acp.agent import StudyAgent
    from study_agent_core.circe_review_contract import ReviewDraftRequest

    class Mcp:
        def list_tools(self):
            return []

        def call_tool(self, name, arguments):
            raise AssertionError("draft tool called before valid approval")

    scope, policies = inputs()
    body = {"contract_version": "circe-review-1", "action": "construct_draft", "scope": scope,
            "concept_policies": policies, **approved_inputs(scope, policies)}
    for field in ("scope_approval", "policy_approval"):
        with pytest.raises(ValidationError):
            ReviewDraftRequest.model_validate({k: v for k, v in body.items() if k != field})
    stale = dict(body, policy_approval={**body["policy_approval"], "concept_policies_digest": "0" * 64})
    response = StudyAgent(mcp_client=Mcp()).construct_circe_draft(ReviewDraftRequest.model_validate(stale))
    assert response["status"] == "approval_required"
    assert "concept_policies_approval_stale" in response["attestation_errors"]
