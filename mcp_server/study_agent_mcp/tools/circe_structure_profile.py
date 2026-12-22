"""Conservative field-shape inspection for two synthetic Condition fixtures.

Recognition is not semantic support or technical validation. Every result stays
unverified, including shapes which happen to match this limited profile.
"""

from __future__ import annotations

from typing import Any

PROFILE = "condition-fixture-fields-1"
MAX_ISSUES = 50
MAX_POINTER_LENGTH = 512

# A one-element list denotes a homogeneous array. An empty list denotes an
# array required to be empty in this narrow profile, not in Circe generally.
_CONCEPT = {
    "CONCEPT_ID": int, "CONCEPT_NAME": str, "STANDARD_CONCEPT": str,
    "STANDARD_CONCEPT_CAPTION": str, "INVALID_REASON": str,
    "INVALID_REASON_CAPTION": str, "CONCEPT_CODE": str, "DOMAIN_ID": str,
    "VOCABULARY_ID": str, "CONCEPT_CLASS_ID": str,
}
_ITEM = {"concept": _CONCEPT, "isExcluded": bool, "includeDescendants": bool, "includeMapped": bool}
_BOUND = {"Coeff": int, "Days?": int}
_WINDOW = {"Start": _BOUND, "End": _BOUND, "UseIndexEnd": bool, "UseEventEnd": bool}
_VISIT = {
    "Criteria": {"VisitOccurrence": {"CodesetId": int, "VisitTypeExclude": bool}},
    "StartWindow": _WINDOW, "EndWindow": _WINDOW,
    "RestrictVisit": bool, "IgnoreObservationPeriod": bool,
    "Occurrence": {"Type": int, "Count": int, "IsDistinct": bool},
}
_SCHEMA = {
    "cdmVersionRange": str,
    "PrimaryCriteria": {
        "CriteriaList": [{"ConditionOccurrence": {"CodesetId": int, "ConditionTypeExclude": bool}}],
        "ObservationWindow": {"PriorDays": int, "PostDays": int},
        "PrimaryCriteriaLimit": {"Type": str},
    },
    "AdditionalCriteria?": {"Type": str, "CriteriaList": [_VISIT], "DemographicCriteriaList": [], "Groups": []},
    "ConceptSets": [{"id": int, "name": str, "expression": {"items": [_ITEM]}}],
    "QualifiedLimit": {"Type": str}, "ExpressionLimit": {"Type": str},
    "InclusionRules": [], "EndStrategy": {"DateOffset": {"DateField": str, "Offset": int}},
    "CensoringCriteria": [], "CollapseSettings": {"CollapseType": str, "EraPad": int},
    "CensorWindow": {},
}


def inspect_structure(expression: dict[str, Any]) -> dict[str, Any]:
    """Report unknown keys, absent fixture fields, and incompatible shapes."""
    issues: list[dict[str, str]] = []
    truncated = False

    def issue(path: str, reason: str) -> None:
        nonlocal truncated
        if len(issues) >= MAX_ISSUES:
            truncated = True
            return
        if len(path) > MAX_POINTER_LENGTH:
            path = path[:MAX_POINTER_LENGTH] + "..."
        issues.append({"path": path or "/", "reason": reason})

    def child(path: str, key: str) -> str:
        return path + "/" + key.replace("~", "~0").replace("/", "~1")

    def visit(value: Any, schema: Any, path: str) -> None:
        if len(issues) >= MAX_ISSUES:
            nonlocal truncated
            truncated = True
            return
        if isinstance(schema, dict):
            if not isinstance(value, dict):
                issue(path, "expected_object")
                return
            known = {key.removesuffix("?"): (key.endswith("?"), spec) for key, spec in schema.items()}
            for key in value:
                if key not in known:
                    issue(child(path, key), "unrecognized_field")
                else:
                    visit(value[key], known[key][1], child(path, key))
            for key, (optional, _) in known.items():
                if not optional and key not in value:
                    issue(child(path, key), "fixture_field_missing")
        elif isinstance(schema, list):
            if not isinstance(value, list):
                issue(path, "expected_array")
            elif not schema and value:
                issue(path, "nonempty_array_outside_profile")
            elif schema:
                for index, item in enumerate(value):
                    visit(item, schema[0], child(path, str(index)))
        elif type(value) is not schema:
            issue(path, f"expected_{schema.__name__}")

    visit(expression, _SCHEMA, "")
    return {"status": "unverified", "profile": PROFILE, "issues": issues, "issues_truncated": truncated,
            "messages": ["field_shape_inspection_only_semantics_and_coverage_unverified"]}
