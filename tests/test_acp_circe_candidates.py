import copy

import pytest

from study_agent_acp.agent import StudyAgent
from study_agent_core.circe_review_contract import ReviewScopeRequest
from study_agent_mcp.tools.circe_draft_construct import validate_draft_scope


def scope():
    return {"narrative": "Synthetic clinical cohort", "narrative_review": "complete", "pattern": "drug_condition_age_overlap_v1", "drug_term": "Synthetic drug", "condition_term": "Synthetic condition",
            "drug_vocabulary_ids": [], "condition_vocabulary_ids": [], "event_order": "first_qualifying", "age_gte_years": 18,
            "age_basis": "event_year_minus_birth_year", "prior_observation_days": 365, "drug_free_days": 180,
            "drug_free_rule": "overlaps", "condition_start_days": -365, "condition_end_days": 0,
            "condition_placement": "entry_qualification", "exit_offset_days": 30, "era_pad_days": 0}


class Mcp:
    def __init__(self):
        self.calls = []
        self.bad = None

    def list_tools(self):
        return []

    def call_tool(self, name, arguments):
        self.calls.append((name, copy.deepcopy(arguments)))
        if name == "circe_draft_scope_validate":
            return validate_draft_scope(**arguments)
        if name == "vocab_search_standard":
            domain = arguments["domains"][0]
            if self.bad == "failure":
                return {"error": "database_unavailable"}
            if self.bad == "wrong_domain":
                domain = "Observation"
            result = {"concepts": [{"conceptId": 123, "conceptName": "Candidate", "domainId": domain,
                                    "vocabularyId": "Synthetic", "standardConcept": "S"}],
                      "matched_count": 501, "truncated": True, "ordering": "name", "provider": "fixture"}
            if self.bad == "count":
                result["truncated"] = False
            if self.bad == "returned_count":
                result["returned_count"] = 99
            if self.bad == "provider_limit":
                result["limit"] = arguments["limit"] + 1
            return result
        raise AssertionError(name)


def request(action, **kwargs):
    return ReviewScopeRequest(contract_version="circe-review-1", action=action, scope=scope(), **kwargs)


@pytest.mark.acp
def test_scope_review_and_approved_bounded_candidates_are_separate():
    mcp = Mcp()
    agent = StudyAgent(mcp_client=mcp)
    preliminary = agent.review_circe_scope(request("assess_scope"))
    assert preliminary["status"] == "scope_review_required"
    assert preliminary["scope_approval"] == "not_approved"
    assert [name for name, _ in mcp.calls] == ["circe_draft_scope_validate"]
    without = agent.review_circe_scope(request("retrieve_candidates", candidate_limit=500))
    assert without["status"] == "scope_approval_required"
    assert all(name != "vocab_search_standard" for name, _ in mcp.calls)
    approval = {"decision": "scope", "scope_digest": preliminary["scope_digest"], "explicitly_approved": True}
    result = agent.review_circe_scope(request("retrieve_candidates", candidate_limit=500, scope_approval=approval))
    assert result["status"] == "needs_concept_review"
    assert result["concept_policy_approval"] == "not_approved"
    assert result["candidate_limit_is_completeness_evidence"] is False
    assert [lane["domain"] for lane in result["lanes"]] == ["Drug", "Condition"]
    assert all(lane["truncated"] is True and lane["matched_count"] == 501 for lane in result["lanes"])
    assert all("isExcluded" not in lane["candidates"][0] for lane in result["lanes"])


@pytest.mark.acp
def test_stale_scope_and_bad_provider_never_become_candidate_review():
    mcp = Mcp()
    agent = StudyAgent(mcp_client=mcp)
    preliminary = agent.review_circe_scope(request("assess_scope"))
    approval = {"decision": "scope", "scope_digest": preliminary["scope_digest"], "explicitly_approved": True}
    altered = request("retrieve_candidates", scope_approval=approval)
    altered.scope["age_gte_years"] = 19
    assert agent.review_circe_scope(altered)["status"] == "scope_approval_required"
    for failure in ("failure", "wrong_domain", "count", "returned_count", "provider_limit"):
        mcp.bad = failure
        assert agent.review_circe_scope(request("retrieve_candidates", scope_approval=approval))["status"] == "unavailable"
    assert StudyAgent(mcp_client=None).review_circe_scope(request("assess_scope"))["error"] == "mcp_unavailable"


@pytest.mark.acp
def test_unconfirmed_age_and_vocabulary_restriction_are_not_assumed():
    data = scope()
    del data["age_gte_years"]
    result = StudyAgent(mcp_client=Mcp()).review_circe_scope(ReviewScopeRequest(contract_version="circe-review-1", action="assess_scope", scope=data))
    assert result["status"] == "invalid_input"
    data = scope()
    data["drug_vocabulary_ids"] = ["RxNorm"]
    result = StudyAgent(mcp_client=Mcp()).review_circe_scope(ReviewScopeRequest(contract_version="circe-review-1", action="assess_scope", scope=data))
    assert result["status"] == "invalid_input"
