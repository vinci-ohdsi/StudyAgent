import copy
import json
from pathlib import Path

import pytest

from study_agent_acp import server
from study_agent_acp.agent import StudyAgent
from study_agent_core.circe_review_contract import ReviewSnapshot


def post(monkeypatch, body, length=0):
    handler = server.ACPRequestHandler.__new__(server.ACPRequestHandler)
    handler.path = "/flows/phenotype_make_computable"
    handler.headers = {"Content-Length": str(length)}
    handler.debug = False
    handler.agent = StudyAgent(mcp_client=None)
    captured = {}
    monkeypatch.setattr(server, "_read_json", lambda _: body)
    monkeypatch.setattr(server, "_write_json", lambda _, status, result: captured.update(status=status, result=result))
    handler.do_POST()
    return captured


def request():
    fixture = Path(__file__).parent / "fixtures" / "circe_first" / "condition_repeated.json"
    expr = json.loads(fixture.read_text())
    row = expr["ConceptSets"][0]
    item = row["expression"]["items"][0]
    policies = {"sets": [{"id": row["id"], "name": row["name"], "items": [{
        "concept_id": item["concept"]["CONCEPT_ID"], "is_excluded": item["isExcluded"],
        "include_descendants": item["includeDescendants"], "include_mapped": item["includeMapped"],
    }]}]}
    snap = ReviewSnapshot(contract_version="circe-review-1", canonicalization_version="study-agent-json-1",
                          scope={"index": "Condition"}, concept_policies=policies, circe_expression=expr)
    return {"contract_version": "circe-review-1", "action": "assess_review", "snapshot": snap.model_dump(), "attestations": []}


@pytest.mark.acp
def test_independent_clients_resume_and_must_stop_at_technical_validation(monkeypatch):
    original = request()
    for _client in ("r_shell", "web_client"):
        body = json.loads(json.dumps(original))
        first = post(monkeypatch, body)
        assert first["status"] == 200
        assert first["result"]["stage"] == "scope_approval_required"
        d = first["result"]["snapshot_digests"]
        body["attestations"] = [{"decision": "scope", "scope_digest": d["scope"], "explicitly_approved": True},
                                {"decision": "concept_policies", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"], "explicitly_approved": True},
                                {"decision": "expression", "scope_digest": d["scope"], "concept_policies_digest": d["concept_policies"], "circe_expression_digest": d["circe_expression"], "explicitly_approved": True}]
        resumed = post(monkeypatch, json.loads(json.dumps(body)))
        assert resumed["result"]["stage"] == "technical_validation_required"
        assert resumed["result"]["artifact_emission_authorized"] is False
        changed = copy.deepcopy(body)
        changed["snapshot"]["concept_policies"]["sets"][0]["items"][0]["include_mapped"] = True
        assert post(monkeypatch, changed)["result"]["stage"] == "policy_expression_mismatch"


@pytest.mark.acp
def test_version_action_and_forged_validation_are_rejected(monkeypatch):
    body = request()
    body["contract_version"] = "future"
    assert post(monkeypatch, body)["result"]["error"] == "unsupported_contract_version"
    body = request()
    body["action"] = "emit"
    assert post(monkeypatch, body)["status"] == 422
    body = request()
    body["technical_validation"] = {"status": "passed"}
    assert post(monkeypatch, body)["status"] == 422
    body = request()
    body["snapshot"]["canonicalization_version"] = "unknown"
    assert post(monkeypatch, body)["status"] == 422
    assert post(monkeypatch, request(), length=3_100_001)["status"] == 413
