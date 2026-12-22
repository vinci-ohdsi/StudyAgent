import copy

import pytest

from study_agent_acp.agent import StudyAgent
from study_agent_core.circe_policy_comparison import compare_concept_policies
from study_agent_core.circe_review_contract import ReviewSnapshot, ReviewTechnicalCheckRequest, artifact_digest
from study_agent_mcp.tools.circe_draft_construct import construct_drug_condition_draft


def setup_request():
    scope = {"narrative": "Synthetic clinical cohort", "narrative_review": "complete", "pattern": "drug_condition_age_overlap_v1", "drug_term": "Synthetic drug", "condition_term": "Synthetic condition", "drug_vocabulary_ids": [], "condition_vocabulary_ids": [], "event_order": "first_qualifying",
             "age_gte_years": 18, "age_basis": "event_year_minus_birth_year", "prior_observation_days": 365,
             "drug_free_days": 180, "drug_free_rule": "overlaps", "condition_start_days": -365,
             "condition_end_days": 0, "condition_placement": "entry_qualification", "exit_offset_days": 30,
             "era_pad_days": 0}
    policies = {"sets": [{"id": 0, "name": "Synthetic drug", "items": [{"concept_id": 300001,
                 "is_excluded": False, "include_descendants": False, "include_mapped": False}]},
                {"id": 1, "name": "Synthetic condition", "items": [{"concept_id": 300002,
                 "is_excluded": False, "include_descendants": False, "include_mapped": False}]}]}
    expr = construct_drug_condition_draft(scope, policies)["circe_expression"]
    snapshot = ReviewSnapshot(contract_version="circe-review-1", canonicalization_version="study-agent-json-1",
                              scope=scope, concept_policies=policies, circe_expression=expr)
    d = snapshot.digests()
    attestations = [{"decision": "scope", "scope_digest": d["scope"], "explicitly_approved": True},
                    {"decision": "concept_policies", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"], "explicitly_approved": True}]
    return ReviewTechnicalCheckRequest(contract_version="circe-review-1", action="technical_check", snapshot=snapshot, attestations=attestations)


class Mcp:
    def __init__(self, capr="available", mismatch=False):
        self.capr = capr
        self.mismatch = mismatch
        self.calls = []

    def list_tools(self):
        return []

    def call_tool(self, name, arguments):
        self.calls.append(name)
        if name == "circe_draft_drug_condition_age":
            return construct_drug_condition_draft(**arguments)
        if name == "circe_review_diagnostics":
            expression = arguments["expression"]
            policies = arguments["concept_policies"]
            return {"status": "unverified", "expression_digest": "0" * 64 if self.mismatch else artifact_digest(expression),
                    "policy_comparison": compare_concept_policies(policies, expression),
                    "circe": {"status": "passed"}, "capr": {"status": self.capr},
                    "structure": {"status": "unverified"}, "versions": {"CirceR": "test"}}
        raise AssertionError(name)


@pytest.mark.acp
@pytest.mark.parametrize("capr", ["available", "capr_unavailable"])
def test_capr_status_is_independent_and_coverage_still_blocks(capr):
    request = setup_request()
    before = copy.deepcopy(request.model_dump())
    mcp = Mcp(capr=capr)
    result = StudyAgent(mcp_client=mcp).check_circe_review(request)
    assert result["constructor_match"] == "matched"
    assert result["circe_sql_generation"] == "passed"
    assert result["capr"]["status"] == capr
    assert result["coverage"]["status"] == "incomplete"
    assert "age" in result["coverage"]["missing_kinds"]
    assert result["technical_validation"] == "incomplete"
    assert result["artifact_emission_authorized"] is False
    assert mcp.calls == ["circe_draft_drug_condition_age", "circe_review_diagnostics"]
    assert request.model_dump() == before


@pytest.mark.acp
def test_missing_approval_or_modified_expression_cannot_be_checked():
    request = setup_request()
    mcp = Mcp()
    request.attestations = []
    result = StudyAgent(mcp_client=mcp).check_circe_review(request)
    assert result["stage"] == "scope_approval_required"
    assert not mcp.calls
    request = setup_request()
    request.snapshot.circe_expression["CensorWindow"]["unexpected"] = True
    result = StudyAgent(mcp_client=mcp).check_circe_review(request)
    assert result["constructor_match"] == "failed"
    assert result["artifact_emission_authorized"] is False
    assert mcp.calls == ["circe_draft_drug_condition_age"]


@pytest.mark.acp
def test_unavailable_or_mismatched_mcp_fails_closed():
    request = setup_request()
    assert StudyAgent(mcp_client=None).check_circe_review(request)["error"] == "draft_reconstruction_unavailable"
    result = StudyAgent(mcp_client=Mcp(mismatch=True)).check_circe_review(request)
    assert result["error"] == "circe_diagnostics_snapshot_mismatch"
    assert result["artifact_emission_authorized"] is False


@pytest.mark.acp
@pytest.mark.mcp
def test_technical_check_with_actual_circer_and_capr():
    from study_agent_mcp.tools import circe_review_diagnostics as diagnostics

    library = diagnostics._r_library_path()
    if not library:
        pytest.skip("R library is not configured")
    try:
        probe = diagnostics.subprocess.run(
            [diagnostics._r_script_path(), "--vanilla", "-e", 'quit(status=if(all(vapply(c("CirceR","Capr","jsonlite"), requireNamespace, logical(1), quietly=TRUE))) 0 else 1)'],
            env=diagnostics._r_subprocess_env(library), capture_output=True, timeout=30, check=False,
        )
    except (OSError, diagnostics.subprocess.TimeoutExpired):
        pytest.skip("R runtime is unavailable")
    if probe.returncode:
        pytest.skip("Circe diagnostic R dependencies are unavailable")

    class RealDiagnostics(Mcp):
        def call_tool(self, name, arguments):
            if name == "circe_review_diagnostics":
                return diagnostics.diagnose_circe(**arguments)
            return super().call_tool(name, arguments)

    result = StudyAgent(mcp_client=RealDiagnostics()).check_circe_review(setup_request())
    assert result["constructor_match"] == "matched"
    assert result["circe_sql_generation"] == "passed"
    assert result["capr"]["status"] in {"available", "capr_unavailable"}
    assert result["technical_validation"] == "incomplete"
    assert result["artifact_emission_authorized"] is False


@pytest.mark.acp
def test_technical_check_action_routes_through_the_shared_flow(monkeypatch):
    from study_agent_acp import server

    body = setup_request().model_dump(mode="json")
    handler = server.ACPRequestHandler.__new__(server.ACPRequestHandler)
    handler.path = "/flows/phenotype_make_computable"
    handler.headers = {}
    handler.debug = False
    handler.agent = StudyAgent(mcp_client=Mcp(capr="capr_unavailable"))
    captured = {}
    monkeypatch.setattr(server, "_read_json", lambda _: body)
    monkeypatch.setattr(server, "_write_json", lambda _, status, result: captured.update(http=status, result=result))
    handler.do_POST()
    assert captured["http"] == 200
    assert captured["result"]["capr"]["status"] == "capr_unavailable"
    assert captured["result"]["artifact_emission_authorized"] is False


@pytest.mark.acp
def test_complete_declared_ledger_is_covered_but_does_not_authorize_emission():
    from study_agent_core.circe_review_contract import ReviewSnapshot

    request = setup_request()
    values = {
        "drug_index": {"domain": "Drug", "set_id": 0, "term": "Synthetic drug"},
        "age": {"operator": "gte", "years": 18, "basis": "event_year_minus_birth_year"},
        "drug_free_lookback": {"days": 180, "rule": "overlaps", "end_day": -1},
        "supporting_condition": {"set_id": 1, "term": "Synthetic condition", "start_days": -365, "end_days": 0, "placement": "entry_qualification"},
        "prior_observation": {"days": 365}, "event_order": {"value": "first_qualifying"},
        "fixed_exit": {"index": "startDate", "offset_days": 30}, "era": {"pad_days": 0},
    }
    data = request.snapshot.model_dump()
    data["requirements"] = [{"id": kind, "text": f"Reviewed {kind}", "kind": kind,
                             "parameters": value, "source": "user"} for kind, value in values.items()]
    snapshot = ReviewSnapshot.model_validate(data)
    d = snapshot.digests()
    body = {"contract_version": "circe-review-1", "action": "technical_check", "snapshot": snapshot.model_dump(),
            "attestations": [{"decision": "scope", "scope_digest": d["scope"], "explicitly_approved": True},
                             {"decision": "concept_policies", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"], "explicitly_approved": True}]}
    checked = StudyAgent(mcp_client=Mcp()).check_circe_review(ReviewTechnicalCheckRequest.model_validate(body))
    assert checked["coverage"]["status"] == "complete"
    assert checked["technical_validation"] == "incomplete"
    assert checked["artifact_emission_authorized"] is False
    body["snapshot"]["requirements"][1]["text"] = "changed after scope confirmation"
    changed = StudyAgent(mcp_client=Mcp()).check_circe_review(ReviewTechnicalCheckRequest.model_validate(body))
    assert changed["stage"] == "scope_approval_required"
    assert changed["coverage"]["status"] == "not_run"


def complete_request():
    request = setup_request()
    values = {
        "drug_index": {"domain": "Drug", "set_id": 0, "term": "Synthetic drug"},
        "age": {"operator": "gte", "years": 18, "basis": "event_year_minus_birth_year"},
        "drug_free_lookback": {"days": 180, "rule": "overlaps", "end_day": -1},
        "supporting_condition": {"set_id": 1, "term": "Synthetic condition", "start_days": -365, "end_days": 0, "placement": "entry_qualification"},
        "prior_observation": {"days": 365}, "event_order": {"value": "first_qualifying"},
        "fixed_exit": {"index": "startDate", "offset_days": 30}, "era": {"pad_days": 0},
    }
    data = request.snapshot.model_dump()
    data["requirements"] = [{"id": kind, "text": f"Reviewed {kind}", "kind": kind,
                             "parameters": value, "source": "user"} for kind, value in values.items()]
    snapshot = ReviewSnapshot.model_validate(data)
    d = snapshot.digests()
    return ReviewTechnicalCheckRequest.model_validate({
        "contract_version": "circe-review-1", "action": "technical_check", "snapshot": snapshot.model_dump(),
        "attestations": [{"decision": "scope", "scope_digest": d["scope"], "explicitly_approved": True},
                         {"decision": "concept_policies", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"], "explicitly_approved": True}],
    })


class _TestedMcp(Mcp):
    def call_tool(self, name, arguments):
        result = super().call_tool(name, arguments)
        if name == "circe_review_diagnostics":
            result["versions"] = {"CirceR": "1.3.3"}
        return result


@pytest.mark.acp
def test_final_approval_binds_fresh_technical_evidence_and_keeps_original_circe():
    from study_agent_core.circe_review_contract import ReviewFinalRequest

    request = complete_request()
    agent = StudyAgent(mcp_client=_TestedMcp(capr="capr_unavailable"))
    check = agent.check_circe_review(request)
    assert check["coverage"]["status"] == "complete"
    assert check["technical_validation"] == "passed"
    assert check["capr"]["status"] == "capr_unavailable"
    assert check["sql_execution"] == "not_run"
    data = request.model_dump(mode="json")
    data["action"] = "approve_expression"
    response = agent.approve_circe_expression(ReviewFinalRequest.model_validate(data))
    assert response["reason"] == "expression_attestation_required"
    d = request.snapshot.digests()
    attestation = {"decision": "expression", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"],
                   "circe_expression_digest": d["circe_expression"], "technical_check_digest": "0" * 64, "explicitly_approved": True}
    data["attestations"].append(attestation)
    assert agent.approve_circe_expression(ReviewFinalRequest.model_validate(data))["reason"] == "technical_check_attestation_stale"
    attestation["technical_check_digest"] = check["technical_check_digest"]
    approved = agent.approve_circe_expression(ReviewFinalRequest.model_validate(data))
    assert approved["status"] == "approved"
    assert approved["circe_expression"] == request.snapshot.circe_expression
    assert approved["concept_policies"] == request.snapshot.concept_policies
    assert approved["clinical_review"] == "not_assessed"
    assert approved["cohort_execution_authorized"] is False
    assert approved["technical_check"]["capr"]["status"] == "capr_unavailable"
    data["snapshot"]["requirements"][0]["text"] = "changed after review"
    assert agent.approve_circe_expression(ReviewFinalRequest.model_validate(data))["status"] == "not_approved"


@pytest.mark.acp
def test_unknown_circer_version_cannot_pass_technical_validation():
    checked = StudyAgent(mcp_client=Mcp()).check_circe_review(complete_request())
    assert checked["coverage"]["status"] == "complete"
    assert checked["technical_validation"] == "incomplete"
    assert checked["runtime_compatibility"]["status"] == "unsupported"
    assert checked["error"] == "unsupported_circer_version"
    assert "technical_check_digest" not in checked


@pytest.mark.acp
@pytest.mark.mcp
def test_approved_snapshot_with_real_circer_runtime():
    from study_agent_core.circe_review_contract import ReviewFinalRequest
    from study_agent_mcp.tools import circe_review_diagnostics as diagnostics

    library = diagnostics._r_library_path()
    if not library:
        pytest.skip("R library is not configured")
    try:
        probe = diagnostics.subprocess.run(
            [diagnostics._r_script_path(), "--vanilla", "-e", 'quit(status=if(all(vapply(c("CirceR","Capr","jsonlite"), requireNamespace, logical(1), quietly=TRUE)) && as.character(packageVersion("CirceR")) == "1.3.3") 0 else 1)'],
            env=diagnostics._r_subprocess_env(library), capture_output=True, timeout=30, check=False,
        )
    except (OSError, diagnostics.subprocess.TimeoutExpired):
        pytest.skip("R runtime is unavailable")
    if probe.returncode:
        pytest.skip("The contract-tested CirceR 1.3.3 runtime is unavailable")

    class RealMcp(Mcp):
        def call_tool(self, name, arguments):
            if name == "circe_review_diagnostics":
                return diagnostics.diagnose_circe(**arguments)
            return super().call_tool(name, arguments)

    request = complete_request()
    agent = StudyAgent(mcp_client=RealMcp())
    checked = agent.check_circe_review(request)
    assert checked["technical_validation"] == "passed"
    data = request.model_dump(mode="json")
    data["action"] = "approve_expression"
    digests = request.snapshot.digests()
    data["attestations"].append({"decision": "expression", "scope_digest": digests["scope"],
        "concept_policies_digest": digests["concept_policies"], "circe_expression_digest": digests["circe_expression"],
        "technical_check_digest": checked["technical_check_digest"], "explicitly_approved": True})
    result = agent.approve_circe_expression(ReviewFinalRequest.model_validate(data))
    assert result["status"] == "approved"
    assert result["circe_expression"] == request.snapshot.circe_expression
    assert result["clinical_review"] == "not_assessed"
