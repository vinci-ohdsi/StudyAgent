"""Construct an unapproved Circe draft for one tightly bounded pattern."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from study_agent_core.circe_policy_comparison import compare_concept_policies
from study_agent_core.circe_review_contract import artifact_digest
from ._common import with_meta

_TEMPLATE = Path(__file__).resolve().parents[1] / "circe_drug_condition_age_overlap_v1.json"


class _Scope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    narrative: str = Field(min_length=1, max_length=4000)
    narrative_review: Literal["complete"]
    pattern: Literal["drug_condition_age_overlap_v1"]
    drug_term: str = Field(min_length=1, max_length=200)
    condition_term: str = Field(min_length=1, max_length=200)
    drug_vocabulary_ids: list[str] = Field(max_length=0)
    condition_vocabulary_ids: list[str] = Field(max_length=0)
    event_order: Literal["first_qualifying"]
    age_gte_years: int = Field(ge=0, le=120)
    age_basis: Literal["event_year_minus_birth_year"]
    prior_observation_days: int = Field(ge=1, le=36500)
    drug_free_days: int = Field(ge=1, le=36500)
    drug_free_rule: Literal["overlaps"]
    condition_start_days: int = Field(ge=-36500, le=0)
    condition_end_days: int = Field(ge=-36500, le=0)
    condition_placement: Literal["entry_qualification"]
    exit_offset_days: int = Field(ge=0, le=36500)
    era_pad_days: int = Field(ge=0, le=36500)

    @model_validator(mode="after")
    def check_windows(self) -> "_Scope":
        if not self.narrative.strip():
            raise ValueError("narrative_required")
        if not self.drug_term.strip() or not self.condition_term.strip():
            raise ValueError("clinical_terms_required")
        if self.drug_term == self.condition_term:
            raise ValueError("clinical_terms_must_differ")
        if self.prior_observation_days < self.drug_free_days:
            raise ValueError("observation_must_cover_drug_free_window")
        if self.condition_start_days > self.condition_end_days:
            raise ValueError("condition_window_start_after_end")
        return self


class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    concept_id: int = Field(ge=1, le=2147483647)
    is_excluded: bool
    include_descendants: bool
    include_mapped: bool


class _Set(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: int
    name: str = Field(min_length=1, max_length=200)
    items: list[_Item] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check_items(self) -> "_Set":
        if not self.name.strip():
            raise ValueError("concept_set_name_required")
        ids = [item.concept_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate_concept_id")
        return self


class _Policies(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    sets: list[_Set] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def check_sets(self) -> "_Policies":
        if [item.id for item in self.sets] != [0, 1]:
            raise ValueError("drug_and_condition_set_ids_must_be_0_and_1")
        if self.sets[0].name == self.sets[1].name:
            raise ValueError("concept_set_names_must_differ")
        return self


def construct_drug_condition_draft(scope: dict[str, Any], concept_policies: dict[str, Any]) -> dict[str, Any]:
    """Build a draft only; no scope, policy or expression approval is implied."""
    try:
        artifact_digest(scope)
        artifact_digest(concept_policies)
        settings = _Scope.model_validate(scope)
        policies = _Policies.model_validate(concept_policies)
        if [item.name for item in policies.sets] != [settings.drug_term, settings.condition_term]:
            raise ValueError("concept_set_names_must_match_confirmed_terms")
    except (ValueError, ValidationError) as exc:
        if isinstance(exc, ValidationError):
            errors = exc.errors(include_url=False, include_context=False, include_input=False)
            return {"status": "invalid_input", "errors": errors}
        return {"status": "invalid_input", "errors": [{"msg": str(exc)}]}
    try:
        expression = json.loads(_TEMPLATE.read_text(encoding="utf-8"))
        concept_template = expression["ConceptSets"][0]["expression"]["items"][0]["concept"]
        for target, policy in zip(expression["ConceptSets"], policies.sets, strict=True):
            target["name"] = policy.name
            items = []
            for item in policy.items:
                concept = copy.deepcopy(concept_template)
                concept["CONCEPT_ID"] = item.concept_id
                items.append({"concept": concept, "isExcluded": item.is_excluded,
                              "includeDescendants": item.include_descendants, "includeMapped": item.include_mapped})
            target["expression"]["items"] = items
        drug = expression["PrimaryCriteria"]["CriteriaList"][0]["DrugExposure"]
        drug["Age"]["Value"] = settings.age_gte_years
        criteria = drug["CorrelatedCriteria"]["CriteriaList"]
        criteria[0]["EndWindow"]["Start"]["Days"] = settings.drug_free_days
        window = criteria[1]["StartWindow"]
        window["Start"]["Days"] = -settings.condition_start_days
        window["End"]["Days"] = -settings.condition_end_days
        expression["PrimaryCriteria"]["ObservationWindow"]["PriorDays"] = settings.prior_observation_days
        limit = "First"
        expression["PrimaryCriteria"]["PrimaryCriteriaLimit"]["Type"] = limit
        expression["QualifiedLimit"]["Type"] = limit
        expression["ExpressionLimit"]["Type"] = limit
        expression["EndStrategy"]["DateOffset"]["Offset"] = settings.exit_offset_days
        expression["CollapseSettings"]["EraPad"] = settings.era_pad_days
        comparison = compare_concept_policies(concept_policies, expression)
        if comparison["status"] != "matched":
            return {"status": "unavailable", "error": "draft_policy_integrity_failed"}
        return {"status": "draft", "circe_expression": expression, "concept_policies": concept_policies,
                "expression_digest": artifact_digest(expression), "policy_digest": artifact_digest(concept_policies),
                "canonicalization_version": "study-agent-json-1", "policy_comparison": comparison,
                "technical_validation": "not_run", "clinical_review": "not_assessed",
                "approval": "not_approved", "age_note": "The tested CirceR version uses event year minus year of birth; exact birthday age is not established."}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return {"status": "unavailable", "error": "draft_template_unavailable_or_invalid"}


def validate_draft_scope(scope: dict[str, Any]) -> dict[str, Any]:
    """Validate the bounded scope for retrieval without choosing any concepts."""
    try:
        digest = artifact_digest(scope)
        _Scope.model_validate(scope)
    except (ValueError, ValidationError) as exc:
        if isinstance(exc, ValidationError):
            return {"status": "invalid_input", "errors": exc.errors(include_url=False, include_context=False, include_input=False)}
        return {"status": "invalid_input", "errors": [{"msg": str(exc)}]}
    return {"status": "valid_scope_shape", "scope_digest": digest, "approval": "not_approved"}


def register(mcp: object) -> None:
    @mcp.tool(name="circe_draft_scope_validate")
    def circe_draft_scope_validate_tool(scope: dict[str, Any]) -> dict[str, Any]:
        return with_meta(validate_draft_scope(scope), "circe_draft_scope_validate")

    @mcp.tool(name="circe_draft_drug_condition_age")
    def circe_draft_drug_condition_age_tool(scope: dict[str, Any], concept_policies: dict[str, Any]) -> dict[str, Any]:
        return with_meta(construct_drug_condition_draft(scope, concept_policies), "circe_draft_drug_condition_age")
