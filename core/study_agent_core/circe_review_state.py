"""Conservative, stateless assessment of a client-held Circe review bundle.

This is not a complete workflow or an authorization to emit artifacts. In
particular, no client can supply a successful technical or coverage result here.
"""

from __future__ import annotations

from typing import Any

from .circe_policy_comparison import compare_concept_policies
from .circe_review_contract import ReviewAttestation, ReviewSnapshot, validate_attestations


def assess_review(snapshot: ReviewSnapshot, attestations: list[ReviewAttestation]) -> dict[str, Any]:
    """Compute the next safe gate without relying on in-memory server state."""
    if len(attestations) > 100:
        raise ValueError("too_many_attestations")
    errors = validate_attestations(snapshot, attestations)
    policy = compare_concept_policies(snapshot.concept_policies, snapshot.circe_expression)
    scope_errors = [error for error in errors if error.startswith("scope_")]
    policy_errors = [error for error in errors if error.startswith("concept_policies_")]
    if scope_errors:
        stage = "scope_approval_required"
    elif policy["status"] != "matched":
        stage = "policy_expression_mismatch"
    elif policy_errors:
        stage = "concept_policy_approval_required"
    else:
        # Coverage and field-level validation are not implemented. A submitted
        # expression attestation cannot stand in for these service checks.
        stage = "technical_validation_required"
    return {
        "contract_version": snapshot.contract_version,
        "canonicalization_version": snapshot.canonicalization_version,
        "stage": stage,
        "snapshot_digests": snapshot.digests(),
        "attestation_errors": errors,
        "policy_comparison": policy,
        "coverage": {"status": "unverified"},
        "technical_validation": {"status": "not_available"},
        "expression_approval": {"status": "pending_technical_validation"},
        "clinical_review": {"status": "not_assessed"},
        "artifact_emission_authorized": False,
    }
