import pytest

from study_agent_acp.agent import StudyAgent


class Mcp:
    def __init__(self, names):
        self.names = names

    def list_tools(self):
        return [{"name": name} for name in self.names]


@pytest.mark.acp
def test_capabilities_report_exact_tool_combinations_and_unknown_runtime():
    tools = {"vocab_search_standard", "circe_review_diagnostics", "circe_draft_scope_validate", "circe_draft_drug_condition_age"}
    result = StudyAgent(mcp_client=Mcp(tools)).circe_review_capabilities()
    patterns = {row["id"]: row for row in result["patterns"]}
    assert result["status"] == "available"
    assert result["runtime_compatibility"] == result["vocabulary_provider"] == "not_checked"
    assert patterns["drug_condition_age_overlap_v1"]["operation_available"] is True
    assert patterns["condition_repeated_v1"]["operation_available"] is False
    assert "circe_draft_condition" in patterns["condition_repeated_v1"]["missing_tools"]
    assert result["clinical_validation"] is False


@pytest.mark.acp
def test_capabilities_fail_closed_when_mcp_is_unavailable():
    assert StudyAgent(mcp_client=None).circe_review_capabilities()["reason"] == "mcp_unavailable"
    class Broken:
        def list_tools(self):
            raise RuntimeError("offline")
    result = StudyAgent(mcp_client=Broken()).circe_review_capabilities()
    assert result["status"] == "unavailable" and result["patterns"] == []


@pytest.mark.acp
def test_circe_dialogue_uses_service_capabilities_and_bounded_offline_knowledge():
    from study_agent_acp.llm_client import LLMCallResult
    from study_agent_mcp.tools.workflow_context_dialogue import _load_bundle

    class DialogueMcp(Mcp):
        def call_tool(self, name, arguments):
            assert name == "workflow_context_dialogue"
            return _load_bundle()

    tools = {"vocab_search_standard", "circe_review_diagnostics", "circe_draft_scope_validate", "circe_draft_drug_condition_age"}
    agent = StudyAgent(mcp_client=DialogueMcp(tools))
    prompts = []

    def llm(prompt, required_keys):
        prompts.append(prompt)
        return LLMCallResult(status="ok", parsed_content={"plan": "Explain", "answer": "Review the lookback.",
            "current_step_guidance": [], "cautions": [], "suggested_next_actions": [], "follow_up_plan": [],
            "artifact_requests": [], "knowledge_requests": []})

    agent._call_llm = llm
    context = {"review_step": "circe_technical_review", "coverage_status": "complete",
               "capabilities": {"fabricated_feature": "supported"}}
    result = agent.run_workflow_context_dialogue_flow("What can this workflow do?", current_context=context)
    assert result["status"] == "ok"
    assert len(prompts) == 1 and len(prompts[0].encode("utf-8")) <= 24000
    assert "service_capabilities" in prompts[0]
    assert "fabricated_feature" not in prompts[0]
    assert "client_held_not_rechecked_in_dialogue" in prompts[0]
    assert "drug_condition_age_overlap_v1" in prompts[0]
    assert "not_checked" in prompts[0]
