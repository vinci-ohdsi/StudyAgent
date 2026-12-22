"""Compare reviewed concept-policy rows with the complete Circe set inventory.

This verifies only the explicitly represented policy fields. It does not inspect
criteria, infer references, resolve vocabulary, or validate clinical intent.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from .circe_review_contract import artifact_digest

MAX_ISSUES = 50


class _InvalidInventory(ValueError):
    pass


def _object(value: Any, fields: set[str], path: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != fields:
        raise _InvalidInventory(f"{path}:unexpected_object_fields")
    return value


def _integer(value: Any, path: str, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise _InvalidInventory(f"{path}:invalid_integer")
    return value


def _inventory(value: Any, *, circe: bool) -> dict[int, tuple[str, Counter]]:
    if not isinstance(value, list) or not value:
        raise _InvalidInventory("sets:nonempty_array_required")
    result: dict[int, tuple[str, Counter]] = {}
    for pos, raw_set in enumerate(value):
        path = f"sets/{pos}"
        set_fields = {"id", "name", "expression"} if circe else {"id", "name", "items"}
        row = _object(raw_set, set_fields, path)
        set_id = _integer(row["id"], path + "/id", 0)
        if set_id in result:
            raise _InvalidInventory(path + ":duplicate_set_id")
        if not isinstance(row["name"], str) or not row["name"].strip():
            raise _InvalidInventory(path + ":nonempty_name_required")
        if circe:
            items = _object(row["expression"], {"items"}, path + "/expression")["items"]
        else:
            items = row["items"]
        if not isinstance(items, list) or not items:
            raise _InvalidInventory(path + ":nonempty_items_required")
        normalized = []
        seen = set()
        for index, raw_item in enumerate(items):
            item_path = f"{path}/items/{index}"
            if circe:
                item = _object(raw_item, {"concept", "isExcluded", "includeDescendants", "includeMapped"}, item_path)
                concept = item["concept"]
                if not isinstance(concept, dict) or "CONCEPT_ID" not in concept:
                    raise _InvalidInventory(item_path + ":concept_id_required")
                concept_id = _integer(concept["CONCEPT_ID"], item_path + "/concept_id", 1)
                flags = (item["isExcluded"], item["includeDescendants"], item["includeMapped"])
            else:
                item = _object(raw_item, {"concept_id", "is_excluded", "include_descendants", "include_mapped"}, item_path)
                concept_id = _integer(item["concept_id"], item_path + "/concept_id", 1)
                flags = (item["is_excluded"], item["include_descendants"], item["include_mapped"])
            if any(type(flag) is not bool for flag in flags):
                raise _InvalidInventory(item_path + ":explicit_boolean_flags_required")
            if concept_id in seen:
                raise _InvalidInventory(item_path + ":duplicate_concept_id")
            seen.add(concept_id)
            normalized.append((concept_id, *flags))
        result[set_id] = (row["name"], Counter(normalized))
    return result


def compare_concept_policies(policies: dict[str, Any], expression: dict[str, Any]) -> dict[str, Any]:
    """Compare all sets, including unused ones; never alter either input."""
    try:
        policy_digest = artifact_digest(policies)
        expression_digest = artifact_digest(expression)
        _object(policies, {"sets"}, "policies")
        approved = _inventory(policies["sets"], circe=False)
        if "ConceptSets" not in expression:
            raise _InvalidInventory("expression:concept_sets_required")
        actual = _inventory(expression["ConceptSets"], circe=True)
    except (ValueError, _InvalidInventory) as exc:
        return {"status": "failed", "issues": [str(exc)], "issues_truncated": False}
    issues: list[str] = []
    for set_id in sorted(approved.keys() | actual.keys()):
        if set_id not in approved:
            issues.append(f"set:{set_id}:not_approved")
        elif set_id not in actual:
            issues.append(f"set:{set_id}:missing_from_expression")
        else:
            if approved[set_id][0] != actual[set_id][0]:
                issues.append(f"set:{set_id}:name_mismatch")
            if approved[set_id][1] != actual[set_id][1]:
                issues.append(f"set:{set_id}:policy_items_mismatch")
    return {"status": "matched" if not issues else "failed", "issues": issues[:MAX_ISSUES],
            "issues_truncated": len(issues) > MAX_ISSUES,
            "policy_digest": policy_digest, "expression_digest": expression_digest,
            "scope": "concept_set_inventory_and_explicit_policy_fields_only"}
