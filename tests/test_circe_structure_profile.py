import copy
import json
from pathlib import Path

import pytest

from study_agent_mcp.tools.circe_structure_profile import MAX_ISSUES, inspect_structure

FIXTURES = Path(__file__).parent / "fixtures" / "circe_first"


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


@pytest.mark.parametrize("name", ["condition_repeated", "condition_visit_overlap", "condition_type_exclude"])
def test_fixture_fields_are_recognized_but_never_validated(name):
    result = inspect_structure(load(name))
    assert result["status"] == "unverified"
    assert result["issues"] == []
    assert result["issues_truncated"] is False


def test_unknown_nested_fields_missing_fields_and_types_are_located():
    data = load("condition_visit_overlap")
    data["AdditionalCriteria"]["CriteriaList"][0]["StartWindow"]["Start"]["unexpected/field"] = 1
    del data["ConceptSets"][0]["expression"]["items"][0]["includeMapped"]
    data["PrimaryCriteria"]["ObservationWindow"]["PriorDays"] = True
    data["InclusionRules"] = [{}]
    before = copy.deepcopy(data)
    result = inspect_structure(data)
    issues = {(x["path"], x["reason"]) for x in result["issues"]}
    assert ("/AdditionalCriteria/CriteriaList/0/StartWindow/Start/unexpected~1field", "unrecognized_field") in issues
    assert ("/ConceptSets/0/expression/items/0/includeMapped", "fixture_field_missing") in issues
    assert ("/PrimaryCriteria/ObservationWindow/PriorDays", "expected_int") in issues
    assert ("/InclusionRules", "nonempty_array_outside_profile") in issues
    assert data == before


def test_unknown_fields_and_issue_output_are_bounded():
    data = load("condition_repeated")
    data.update({f"unknown_{index}": True for index in range(MAX_ISSUES + 10)})
    result = inspect_structure(data)
    assert len(result["issues"]) == MAX_ISSUES
    assert result["issues_truncated"] is True
    assert result["status"] == "unverified"
