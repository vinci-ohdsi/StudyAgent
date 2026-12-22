"""Bounded Condition draft shapes based on two synthetic corpus derivatives."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from study_agent_core.circe_policy_comparison import compare_concept_policies
from study_agent_core.circe_review_contract import artifact_digest
from ._common import with_meta
from .circe_draft_construct import _Set

_ROOT = Path(__file__).resolve().parents[1]


class _ConditionScope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    narrative: str = Field(min_length=1, max_length=4000)
    narrative_review: Literal["complete"]
    pattern: Literal["condition_repeated_v1", "condition_visit_overlap_v1"]
    condition_term: str = Field(min_length=1, max_length=200)
    condition_vocabulary_ids: list[str] = Field(max_length=0)
    visit_term: str | None = Field(default=None, max_length=200)
    visit_vocabulary_ids: list[str] | None = None
    event_order: Literal["primary_all_qualified_first_output_all", "primary_all_qualified_all_output_all"]
    visit_overlap: Literal["qualifying_event_overlap"] | None = None
    prior_observation_days: int = Field(ge=0, le=36500)
    exit_anchor: Literal["endDate", "startDate"]
    exit_offset_days: int = Field(ge=0, le=36500)
    era_pad_days: int = Field(ge=0, le=36500)

    @model_validator(mode="after")
    def validate_combination(self) -> "_ConditionScope":
        if not self.narrative.strip():
            raise ValueError("narrative_required")
        if not self.condition_term.strip():
            raise ValueError("condition_term_required")
        if self.pattern == "condition_repeated_v1":
            if (self.visit_term is not None or self.visit_vocabulary_ids is not None or self.visit_overlap is not None
                    or self.event_order != "primary_all_qualified_first_output_all" or self.exit_anchor != "endDate"):
                raise ValueError("unsupported_repeated_condition_combination")
        elif (not self.visit_term or not self.visit_term.strip() or self.visit_term == self.condition_term
              or self.visit_vocabulary_ids != [] or self.visit_overlap != "qualifying_event_overlap"
              or self.event_order != "primary_all_qualified_all_output_all" or self.exit_anchor != "startDate"):
            raise ValueError("unsupported_condition_visit_combination")
        return self


class _ConditionPolicies(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sets: list[_Set] = Field(min_length=1, max_length=2)


def validate_condition_scope(scope: dict[str, Any]) -> dict[str, Any]:
    try:
        digest = artifact_digest(scope)
        _ConditionScope.model_validate(scope)
    except (ValueError, ValidationError) as exc:
        errors = exc.errors(include_url=False, include_context=False, include_input=False) if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        return {"status": "invalid_input", "errors": errors}
    return {"status": "valid_scope_shape", "scope_digest": digest, "approval": "not_approved"}


def construct_condition_draft(scope: dict[str, Any], concept_policies: dict[str, Any]) -> dict[str, Any]:
    try:
        artifact_digest(scope)
        artifact_digest(concept_policies)
        settings = _ConditionScope.model_validate(scope)
        policies = _ConditionPolicies.model_validate(concept_policies)
        expected = [(0, settings.condition_term)] if settings.pattern == "condition_repeated_v1" else [(2, settings.visit_term), (3, settings.condition_term)]
        if [(row.id, row.name) for row in policies.sets] != expected:
            raise ValueError("concept_set_ids_and_names_must_match_scope")
    except (ValueError, ValidationError) as exc:
        errors = exc.errors(include_url=False, include_context=False, include_input=False) if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        return {"status": "invalid_input", "errors": errors}
    try:
        expression = json.loads((_ROOT / f"circe_{settings.pattern}.json").read_text(encoding="utf-8"))
        blank = json.loads((_ROOT / "circe_drug_condition_age_overlap_v1.json").read_text(encoding="utf-8"))["ConceptSets"][0]["expression"]["items"][0]["concept"]
        for target, policy in zip(expression["ConceptSets"], policies.sets, strict=True):
            target["name"] = policy.name
            target["expression"]["items"] = []
            for item in policy.items:
                concept = copy.deepcopy(blank)
                concept["CONCEPT_ID"] = item.concept_id
                target["expression"]["items"].append({"concept": concept, "isExcluded": item.is_excluded,
                    "includeDescendants": item.include_descendants, "includeMapped": item.include_mapped})
        expression["PrimaryCriteria"]["ObservationWindow"]["PriorDays"] = settings.prior_observation_days
        expression["EndStrategy"]["DateOffset"]["Offset"] = settings.exit_offset_days
        expression["CollapseSettings"]["EraPad"] = settings.era_pad_days
        comparison = compare_concept_policies(concept_policies, expression)
        if comparison["status"] != "matched":
            return {"status": "unavailable", "error": "draft_policy_integrity_failed"}
        return {"status": "draft", "circe_expression": expression, "concept_policies": concept_policies,
                "expression_digest": artifact_digest(expression), "policy_digest": artifact_digest(concept_policies),
                "canonicalization_version": "study-agent-json-1", "policy_comparison": comparison,
                "technical_validation": "not_run", "clinical_review": "not_assessed", "approval": "not_approved"}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return {"status": "unavailable", "error": "draft_template_unavailable_or_invalid"}


def register(mcp: object) -> None:
    @mcp.tool(name="circe_condition_scope_validate")
    def circe_condition_scope_validate_tool(scope: dict[str, Any]) -> dict[str, Any]:
        return with_meta(validate_condition_scope(scope), "circe_condition_scope_validate")

    @mcp.tool(name="circe_draft_condition")
    def circe_draft_condition_tool(scope: dict[str, Any], concept_policies: dict[str, Any]) -> dict[str, Any]:
        return with_meta(construct_condition_draft(scope, concept_policies), "circe_draft_condition")
