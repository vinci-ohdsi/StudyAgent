import copy
import json
from pathlib import Path

import pytest

from study_agent_acp import server
from study_agent_acp.agent import StudyAgent
from study_agent_mcp.tools.circe_draft_condition import construct_condition_draft, validate_condition_scope
from study_agent_mcp.tools import circe_review_diagnostics as diagnostics

ROOT = Path(__file__).parent / "fixtures" / "circe_first"


def case(name):
    visit = name == "condition_visit_overlap"
    expr = json.loads((ROOT / f"{name}.json").read_text())
    condition = expr["ConceptSets"][-1]
    scope = {"narrative": "Synthetic clinical cohort", "narrative_review": "complete", "pattern": "condition_visit_overlap_v1" if visit else "condition_repeated_v1",
             "condition_term": condition["name"], "condition_vocabulary_ids": [],
             "event_order": "primary_all_qualified_all_output_all" if visit else "primary_all_qualified_first_output_all",
             "prior_observation_days": 0, "exit_anchor": "startDate" if visit else "endDate",
             "exit_offset_days": 30 if visit else 0, "era_pad_days": 0 if visit else 1}
    if visit:
        scope.update(visit_term=expr["ConceptSets"][0]["name"], visit_vocabulary_ids=[], visit_overlap="qualifying_event_overlap")
    policies = {"sets": []}
    for row in expr["ConceptSets"]:
        policies["sets"].append({"id": row["id"], "name": row["name"], "items": [
            {"concept_id": item["concept"]["CONCEPT_ID"], "is_excluded": item["isExcluded"],
             "include_descendants": item["includeDescendants"], "include_mapped": item["includeMapped"]}
            for item in row["expression"]["items"]]})
    values = {"condition_index": {"domain": "Condition", "set_id": 3 if visit else 0, "term": condition["name"]},
              "prior_observation": {"days": 0}, "event_order": {"value": scope["event_order"]},
              "fixed_exit": {"index": scope["exit_anchor"], "offset_days": scope["exit_offset_days"]},
              "era": {"pad_days": scope["era_pad_days"]}}
    if visit:
        values["visit_overlap"] = {"set_id": 2, "term": scope["visit_term"], "mode": "qualifying_event_overlap"}
    requirements = [{"id": k, "text": f"Reviewed {k}", "kind": k, "parameters": v, "source": "user"} for k, v in values.items()]
    return scope, policies, requirements, expr


class Mcp:
    def __init__(self, policies):
        self.policies = policies

    def list_tools(self):
        return []

    def call_tool(self, name, arguments):
        if name == "circe_condition_scope_validate":
            return validate_condition_scope(**arguments)
        if name == "circe_draft_condition":
            return construct_condition_draft(**arguments)
        if name == "circe_review_diagnostics":
            return diagnostics.diagnose_circe(**arguments)
        if name == "vocab_search_standard":
            domain = arguments["domains"][0]
            selected = next(item for item in self.policies["sets"] if item["name"] == arguments["query"])
            rows = [{"conceptId": x["concept_id"], "conceptName": "Synthetic", "domainId": domain, "vocabularyId": "Synthetic", "standardConcept": "S"} for x in selected["items"]]
            return {"concepts": rows, "matched_count": len(rows), "truncated": False, "provider": "synthetic"}
        raise AssertionError(name)


def post(monkeypatch, body, mcp):
    handler = server.ACPRequestHandler.__new__(server.ACPRequestHandler)
    handler.path = "/flows/phenotype_make_computable"
    handler.headers = {}
    handler.debug = False
    handler.agent = StudyAgent(mcp_client=mcp)  # A fresh agent on every call exercises restart/replay.
    captured = {}
    monkeypatch.setattr(server, "_read_json", lambda _: body)
    monkeypatch.setattr(server, "_write_json", lambda _, status, result: captured.update(http=status, result=result))
    handler.do_POST()
    assert captured["http"] == 200
    return captured["result"]


@pytest.mark.acp
@pytest.mark.mcp
@pytest.mark.parametrize("name", ["condition_repeated", "condition_visit_overlap"])
def test_condition_cases_review_and_approve_after_restart(monkeypatch, name):
    library = diagnostics._r_library_path()
    if not library:
        pytest.skip("R library is not configured")
    try:
        probe = diagnostics.subprocess.run([diagnostics._r_script_path(), "--vanilla", "-e", 'quit(status=if(all(vapply(c("CirceR","Capr","jsonlite"), requireNamespace, logical(1), quietly=TRUE)) && as.character(packageVersion("CirceR")) == "1.3.3") 0 else 1)'], env=diagnostics._r_subprocess_env(library), capture_output=True, timeout=30, check=False)
    except (OSError, diagnostics.subprocess.TimeoutExpired):
        pytest.skip("R runtime is unavailable")
    if probe.returncode:
        pytest.skip("The contract-tested CirceR 1.3.3 runtime is unavailable")
    scope, policies, requirements, fixture = case(name)
    mcp = Mcp(policies)
    base = {"contract_version": "circe-review-1", "scope": scope, "requirements": requirements}
    assessment = post(monkeypatch, {**base, "action": "assess_scope"}, mcp)
    assert assessment["status"] == "scope_review_required"
    scope_attestation = {"decision": "scope", "scope_digest": assessment["scope_digest"], "explicitly_approved": True}
    candidates = post(monkeypatch, {**base, "action": "retrieve_candidates", "scope_approval": scope_attestation, "candidate_limit": 500}, mcp)
    assert candidates["status"] == "needs_concept_review"
    assert candidates["candidate_limit_is_completeness_evidence"] is False
    policy_review = post(monkeypatch, {**base, "action": "assess_policy", "scope_approval": scope_attestation, "concept_policies": policies}, mcp)
    policy_attestation = {"decision": "concept_policies", "scope_digest": policy_review["scope_digest"], "concept_policies_digest": policy_review["policy_digest"], "explicitly_approved": True}
    draft = post(monkeypatch, {**base, "action": "construct_draft", "scope_approval": scope_attestation, "policy_approval": policy_attestation, "concept_policies": policies}, mcp)
    assert draft["status"] == "draft" and draft["artifact_emission_authorized"] is False
    # Compare executable structure with the SQL-executed fixture, allowing only
    # deliberately blanked, non-policy concept metadata in the draft.
    expected = copy.deepcopy(fixture)
    actual = draft["circe_expression"]
    for old_set, new_set in zip(expected["ConceptSets"], actual["ConceptSets"], strict=True):
        for old_item, new_item in zip(old_set["expression"]["items"], new_set["expression"]["items"], strict=True):
            old_item["concept"] = copy.deepcopy(new_item["concept"])
    assert actual == expected
    snapshot = {"contract_version": "circe-review-1", "canonicalization_version": "study-agent-json-1",
                "scope": scope, "requirements": requirements, "concept_policies": policies, "circe_expression": actual}
    assessment = post(monkeypatch, {"contract_version": "circe-review-1", "action": "assess_review", "snapshot": snapshot, "attestations": [scope_attestation]}, mcp)
    d = assessment["snapshot_digests"]
    assert d["scope"] == scope_attestation["scope_digest"]
    attestations = [scope_attestation, policy_attestation]
    check_request = {"contract_version": "circe-review-1", "action": "technical_check", "snapshot": snapshot, "attestations": attestations}
    checked = post(monkeypatch, check_request, mcp)
    assert checked["coverage"]["status"] == "complete"
    assert checked["technical_validation"] == "passed"
    attestations.append({"decision": "expression", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"],
                         "circe_expression_digest": d["circe_expression"], "technical_check_digest": checked["technical_check_digest"], "explicitly_approved": True})
    approved = post(monkeypatch, {**check_request, "action": "approve_expression", "attestations": attestations}, mcp)
    assert approved["status"] == "approved"
    assert approved["circe_expression"] == actual and approved["concept_policies"] == policies
    assert approved["clinical_review"] == "not_assessed" and approved["cohort_execution_authorized"] is False
