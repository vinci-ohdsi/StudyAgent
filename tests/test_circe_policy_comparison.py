import copy
import json
from pathlib import Path

import pytest

from study_agent_core.circe_policy_comparison import compare_concept_policies

FIXTURES = Path(__file__).parent / "fixtures" / "circe_first"


def artifacts():
    expression = json.loads((FIXTURES / "condition_visit_overlap.json").read_text())
    sets = []
    for row in expression["ConceptSets"]:
        items = [{"concept_id": item["concept"]["CONCEPT_ID"],
                  "is_excluded": item["isExcluded"],
                  "include_descendants": item["includeDescendants"],
                  "include_mapped": item["includeMapped"]}
                 for item in row["expression"]["items"]]
        sets.append({"id": row["id"], "name": row["name"], "items": items})
    return {"sets": sets}, expression


def test_matches_inventory_without_mutating_and_binds_both_digests():
    policies, expression = artifacts()
    before = copy.deepcopy((policies, expression))
    result = compare_concept_policies(policies, expression)
    assert result["status"] == "matched"
    assert result["issues"] == []
    assert len(result["policy_digest"]) == len(result["expression_digest"]) == 64
    assert (policies, expression) == before


@pytest.mark.parametrize("flag", ["isExcluded", "includeDescendants", "includeMapped"])
def test_each_flag_change_is_detected(flag):
    policies, expression = artifacts()
    item = expression["ConceptSets"][0]["expression"]["items"][0]
    item[flag] = not item[flag]
    assert compare_concept_policies(policies, expression)["issues"] == ["set:2:policy_items_mismatch"]


def test_omitted_unused_and_extra_sets_are_detected():
    policies, expression = artifacts()
    extra = copy.deepcopy(policies["sets"][0])
    extra["id"] = 99
    policies["sets"].append(extra)
    assert compare_concept_policies(policies, expression)["issues"] == ["set:99:missing_from_expression"]
    policies["sets"].pop()
    expression["ConceptSets"].pop()
    assert compare_concept_policies(policies, expression)["issues"] == ["set:3:missing_from_expression"]
    policies, expression = artifacts()
    policies["sets"].pop()
    assert compare_concept_policies(policies, expression)["issues"] == ["set:3:not_approved"]


def test_names_and_duplicate_concepts_fail_closed():
    policies, expression = artifacts()
    expression["ConceptSets"][0]["name"] = "changed"
    assert compare_concept_policies(policies, expression)["issues"] == ["set:2:name_mismatch"]
    policies, expression = artifacts()
    items = expression["ConceptSets"][0]["expression"]["items"]
    items.append(copy.deepcopy(items[0]))
    assert "duplicate_concept_id" in compare_concept_policies(policies, expression)["issues"][0]


@pytest.mark.parametrize("change", ["missing_flag", "coerced_boolean", "unknown_item_field", "duplicate_set", "missing_sets"])
def test_malformed_and_ambiguous_policies_fail_closed(change):
    policies, expression = artifacts()
    if change == "missing_flag":
        del policies["sets"][0]["items"][0]["include_mapped"]
    elif change == "coerced_boolean":
        policies["sets"][0]["items"][0]["is_excluded"] = 0
    elif change == "unknown_item_field":
        expression["ConceptSets"][0]["expression"]["items"][0]["unknown"] = True
    elif change == "duplicate_set":
        policies["sets"].append(copy.deepcopy(policies["sets"][0]))
    else:
        del expression["ConceptSets"]
    assert compare_concept_policies(policies, expression)["status"] == "failed"


def test_item_order_does_not_change_comparison_but_changes_approval_digest():
    policies, expression = artifacts()
    first = compare_concept_policies(policies, expression)
    policies["sets"][0]["items"].reverse()
    second = compare_concept_policies(policies, expression)
    assert first["status"] == second["status"] == "matched"
    assert first["policy_digest"] != second["policy_digest"]
