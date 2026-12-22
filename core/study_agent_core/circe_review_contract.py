"""Pure artifact and attestation primitives for the forthcoming Circe-first flow.

This module does not validate Circe semantics or establish clinical validity.  It
is deliberately independent of ACP transport, clients, and server-side sessions.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CONTRACT_VERSION = "circe-review-1"
CANONICALIZATION_VERSION = "study-agent-json-1"
MAX_ARTIFACT_BYTES = 1_000_000
MAX_ARTIFACT_DEPTH = 64


def _check_json(value: Any, depth: int = 0) -> None:
    if depth > MAX_ARTIFACT_DEPTH:
        raise ValueError("artifact_depth_exceeded")
    if value is None or isinstance(value, (str, bool, int)):
        return
    # A cross-language numeric canonicalization for fractional numbers has not
    # been specified. Reject them instead of producing inconsistent approvals.
    if isinstance(value, list):
        for item in value:
            _check_json(item, depth + 1)
        return
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("artifact_keys_must_be_strings")
        for item in value.values():
            _check_json(item, depth + 1)
        return
    raise ValueError("artifact_contains_unsupported_json_value")


def artifact_digest(value: dict[str, Any]) -> str:
    """Hash version-prefixed, sorted compact ASCII JSON; list order is material."""
    if not isinstance(value, dict):
        raise ValueError("artifact_must_be_object")
    _check_json(value)
    try:
        encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("artifact_not_canonicalizable") from exc
    if len(encoded) > MAX_ARTIFACT_BYTES:
        raise ValueError("artifact_size_exceeded")
    payload = CANONICALIZATION_VERSION.encode("ascii") + b"\n" + encoded
    return hashlib.sha256(payload).hexdigest()


class ReviewRequirement(BaseModel):
    """A user-reviewed requirement and its original or corrected provenance."""

    model_config = ConfigDict(extra="forbid", strict=True)

    id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=500)
    kind: str = Field(min_length=1, max_length=80)
    parameters: dict[str, Any]
    source: Literal["user", "model_proposal", "user_correction"]
    supersedes: str | None = Field(default=None, max_length=500)

    @field_validator("parameters")
    @classmethod
    def valid_parameters(cls, value: dict[str, Any]) -> dict[str, Any]:
        artifact_digest(value)
        return value

    @model_validator(mode="after")
    def validate_provenance(self) -> "ReviewRequirement":
        if not self.id.strip() or not self.text.strip() or not self.kind.strip():
            raise ValueError("requirement_fields_must_not_be_blank")
        if self.source == "user_correction" and not (self.supersedes or "").strip():
            raise ValueError("corrected_requirement_requires_prior_text")
        return self


class ReviewSnapshot(BaseModel):
    """Exact artifacts held by the client; this object does not imply approval."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["circe-review-1"]
    canonicalization_version: Literal["study-agent-json-1"]
    scope: dict[str, Any]
    requirements: list[ReviewRequirement] = Field(default_factory=list, max_length=50)
    concept_policies: dict[str, Any]
    circe_expression: dict[str, Any]

    @field_validator("scope", "concept_policies", "circe_expression")
    @classmethod
    def valid_artifact(cls, value: dict[str, Any]) -> dict[str, Any]:
        artifact_digest(value)
        return value

    def digests(self) -> dict[str, str]:
        requirements = [item.model_dump() for item in self.requirements]
        return {
            "scope": artifact_digest({"scope": self.scope, "requirements": requirements}),
            "requirements": artifact_digest({"requirements": requirements}),
            "concept_policies": artifact_digest(self.concept_policies),
            "circe_expression": artifact_digest(self.circe_expression),
        }

    @model_validator(mode="after")
    def validate_scope_bundle_size(self) -> "ReviewSnapshot":
        self.digests()
        return self


class ReviewAttestation(BaseModel):
    """Client-submitted explicit decision; not an identity or authorization proof."""

    model_config = ConfigDict(extra="forbid", strict=True)

    decision: Literal["scope", "concept_policies", "expression"]
    scope_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    concept_policies_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    circe_expression_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    technical_check_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    explicitly_approved: Literal[True]

    @field_validator("explicitly_approved", mode="before")
    @classmethod
    def require_explicit_boolean(cls, value: Any) -> Any:
        if value is not True:
            raise ValueError("explicit_approval_required")
        return value


class ReviewAssessmentRequest(BaseModel):
    """Versioned request for the partial, non-authorizing review assessment."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["circe-review-1"]
    action: Literal["assess_review"]
    snapshot: ReviewSnapshot
    attestations: list[ReviewAttestation] = Field(default_factory=list, max_length=100)


class ReviewCapabilitiesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["circe-review-1"]
    action: Literal["capabilities"]


class ReviewScopeRequest(BaseModel):
    """Scope confirmation and bounded concept retrieval without a review session."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["circe-review-1"]
    action: Literal["assess_scope", "retrieve_candidates"]
    scope: dict[str, Any]
    requirements: list[ReviewRequirement] = Field(default_factory=list, max_length=50)
    scope_approval: ReviewAttestation | None = None
    candidate_limit: int = Field(default=20, ge=1, le=500)

    @field_validator("scope")
    @classmethod
    def valid_scope(cls, value: dict[str, Any]) -> dict[str, Any]:
        artifact_digest(value)
        return value


class ReviewTechnicalCheckRequest(BaseModel):
    """Request fresh service-side diagnostics for a reviewed snapshot."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["circe-review-1"]
    action: Literal["technical_check"]
    snapshot: ReviewSnapshot
    attestations: list[ReviewAttestation] = Field(default_factory=list, max_length=100)


class ReviewFinalRequest(BaseModel):
    """Explicit final expression attestation bound to fresh technical evidence."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["circe-review-1"]
    action: Literal["approve_expression"]
    snapshot: ReviewSnapshot
    attestations: list[ReviewAttestation] = Field(default_factory=list, max_length=100)


class ReviewPolicyAssessmentRequest(BaseModel):
    """Calculate review digests without making a policy decision."""

    model_config = ConfigDict(extra="forbid", strict=True)
    contract_version: Literal["circe-review-1"]
    action: Literal["assess_policy"]
    scope: dict[str, Any]
    requirements: list[ReviewRequirement] = Field(default_factory=list, max_length=50)
    scope_approval: ReviewAttestation
    concept_policies: dict[str, Any]


class ReviewDraftRequest(BaseModel):
    """Explicit construction inputs; neither scope nor policies are approved here."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["circe-review-1"]
    action: Literal["construct_draft"]
    scope: dict[str, Any]
    concept_policies: dict[str, Any]
    requirements: list[ReviewRequirement] = Field(max_length=50)
    scope_approval: ReviewAttestation
    policy_approval: ReviewAttestation

    @field_validator("scope", "concept_policies")
    @classmethod
    def valid_artifact(cls, value: dict[str, Any]) -> dict[str, Any]:
        artifact_digest(value)
        return value


def validate_attestations(snapshot: ReviewSnapshot, attestations: list[ReviewAttestation]) -> list[str]:
    """Return unmet or stale decisions; semantic coverage and technical checks are separate."""
    expected = snapshot.digests()
    errors = []
    for decision in ("scope", "concept_policies", "expression"):
        matching = [item for item in attestations if item.decision == decision]
        if len(matching) != 1:
            errors.append(f"{decision}_approval_required" if not matching else f"{decision}_approval_ambiguous")
            continue
        item = matching[0]
        fields = ["scope"]
        if decision in ("concept_policies", "expression"):
            fields.append("concept_policies")
        if decision == "expression":
            fields.append("circe_expression")
        if any(getattr(item, f"{name}_digest") != expected[name] for name in fields):
            errors.append(f"{decision}_approval_stale")
    return errors
