import copy
import json
from pathlib import Path

import pytest

from study_agent_mcp.tools import circe_review_diagnostics as diagnostics

FIXTURES = Path(__file__).parent / "fixtures" / "circe_first"


def expression(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


def test_unavailable_r_does_not_approve_or_change_input(monkeypatch):
    monkeypatch.setattr(diagnostics, "_r_library_path", lambda: None)
    original = expression("condition_repeated")
    before = copy.deepcopy(original)
    result = diagnostics.diagnose_circe(original)
    assert result["status"] == "unverified"
    assert result["error"] == "r_library_not_found"
    assert result["circe_expression"] == before == original
    assert result["circe"]["status"] == result["capr"]["status"] == "not_run"


def test_invalid_input_and_timeout_are_rejected(monkeypatch):
    assert diagnostics.diagnose_circe({"bad": 1.5})["status"] == "invalid_input"
    monkeypatch.setattr(diagnostics, "_r_library_path", lambda: "/unused")
    assert diagnostics.diagnose_circe({}, timeout_seconds=True)["error"] == "invalid_timeout"


def test_unknown_fields_remain_unverified(monkeypatch):
    monkeypatch.setattr(diagnostics, "_r_library_path", lambda: None)
    data = expression("condition_repeated")
    data["UnknownField"] = True
    result = diagnostics.diagnose_circe(data)
    assert result["structure"]["status"] == result["status"] == "unverified"
    assert result["circe_expression"]["UnknownField"] is True
    assert {"path": "/UnknownField", "reason": "unrecognized_field"} in result["structure"]["issues"]


@pytest.mark.mcp
def test_circe_sql_and_strict_capr_have_independent_results():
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
    valid = expression("condition_repeated")
    result = diagnostics.diagnose_circe(valid)
    if result.get("error") == "r_diagnostic_launch_failed":
        pytest.skip("Rscript is unavailable")
    assert result["status"] == "unverified"
    assert result["circe_expression"] == valid
    assert result["circe"]["status"] == "passed"
    assert result["capr"]["status"] == "available"
    assert result["capr"]["code"]
    assert result["versions"]["CirceR"] != "not_installed"
    unsupported = expression("condition_type_exclude")
    result = diagnostics.diagnose_circe(unsupported)
    assert result["circe_expression"] == unsupported
    assert result["circe"]["status"] == "passed"
    assert result["capr"]["status"] == "capr_unavailable"
    assert "ConditionTypeExclude" in result["capr"]["message"]


def test_tool_is_registered_without_binding_it_to_acp():
    from study_agent_mcp.tools import TOOL_MODULES

    assert "study_agent_mcp.tools.circe_review_diagnostics" in TOOL_MODULES
    registered = {}

    class FakeMcp:
        def tool(self, name):
            def decorate(fn):
                registered[name] = fn
                return fn
            return decorate

    diagnostics.register(FakeMcp())
    assert "circe_review_diagnostics" in registered


def test_timeout_preserves_unverified_state(monkeypatch):
    monkeypatch.setattr(diagnostics, "_r_library_path", lambda: "/unused")
    monkeypatch.setattr(diagnostics, "_r_subprocess_env", lambda _: {})

    def timeout(*args, **kwargs):
        assert kwargs["env"]["R_MAX_VSIZE"] == "2Gb"
        assert "-Xmx512m" in kwargs["env"]["JAVA_TOOL_OPTIONS"]
        assert kwargs["stdout"] == diagnostics.subprocess.DEVNULL
        assert kwargs["stderr"] == diagnostics.subprocess.DEVNULL
        raise diagnostics.subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(diagnostics.subprocess, "run", timeout)
    result = diagnostics.diagnose_circe(expression("condition_repeated"), timeout_seconds=1)
    assert result["error"] == "r_diagnostic_timeout"
    assert result["status"] == result["structure"]["status"] == "unverified"
    assert result["circe"]["status"] == result["capr"]["status"] == "not_run"


def test_policy_comparison_runs_without_r_and_does_not_approve(monkeypatch):
    monkeypatch.setattr(diagnostics, "_r_library_path", lambda: None)
    expr = expression("condition_repeated")
    concept_set = expr["ConceptSets"][0]
    row = concept_set["expression"]["items"][0]
    policies = {"sets": [{"id": concept_set["id"], "name": concept_set["name"], "items": [{
        "concept_id": row["concept"]["CONCEPT_ID"], "is_excluded": row["isExcluded"],
        "include_descendants": row["includeDescendants"], "include_mapped": row["includeMapped"],
    }]}]}
    before = copy.deepcopy((expr, policies))
    result = diagnostics.diagnose_circe(expr, concept_policies=policies)
    assert result["status"] == "unverified"
    assert result["policy_comparison"]["status"] == "matched"
    assert result["policy_comparison"]["expression_digest"] == result["expression_digest"]
    assert (expr, policies) == before
    policies["sets"][0]["items"][0]["include_mapped"] = True
    result = diagnostics.diagnose_circe(expr, concept_policies=policies)
    assert result["policy_comparison"]["status"] == "failed"
    assert result["status"] == "unverified"
    assert diagnostics.diagnose_circe(expr)["policy_comparison"]["status"] == "not_run"
