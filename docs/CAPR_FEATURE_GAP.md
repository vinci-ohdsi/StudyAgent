# Capr Capability Gap for Phenotype Make Computable

This document tracks the difference between the Capr surface documented in the repository-owned [Capr knowledge catalog](../mcp_server/prompts/phenotype_make_computable/capr_knowledge.json) and the deterministic `phenotype_make_computable` emitter. It is a planning and implementation inventory, not a promise that every Capr feature is available through the ACP flow.

## Implemented and regression-tested in the ACP emitter

- Direct record-level entry from reviewed concept sets in Condition, Drug, Procedure, Measurement, Observation, Visit, and Device domains, including descendant, mapped, and exclusion policy. A bounded Drug-free lookback is supported for the direct Drug-entry path.
- First/all entry selection; prior continuous observation for single-condition and visit-overlap paths.
- Observation-period or fixed exits, with supported start/end anchors.
- Era collapse settings.
- Condition entry constrained by overlapping Visit events, either as an entry condition or attrition rule.
- The explicit condition-to-condition temporal-followup pattern used by the corrected cohort-63 development variant.
- Pure function-form Capr source and Capr/CirceR technical validation.

## High-value Capr features not yet implemented

| Capability | Capr surface | Why it needs an explicit scope variant |
|---|---|---|
| Additional Drug exposure criteria | `drugExposure()` attributes and related event logic | Direct Drug entry and the bounded drug-free lookback are supported; quantity, days-supply, and other exposure-specific semantics need explicit contracts. |
| Drug, condition, and dose eras | `drugEra()`, `conditionEra()`, `doseEra()` | Eras are derived intervals. The scope must state persistence-gap assumptions and whether start or end defines index/exit. |
| Additional Observation criteria | `observation()` attributes and event logic | Direct Observation entry and the explicit Condition-or-Observation union are supported; additional observation-specific semantics need explicit contracts. |
| Measurement logic | `measurement()`, numeric/value/unit attributes | Requires value operator, units, source/standard concept policy, timing, and missing-value semantics. |
| Additional event types and criteria | domain query constructors | Direct Procedure and Device entry are supported; specimen, death, observation-period events, and additional domain-specific criteria require explicit contracts and available Capr constructors. |
| Nested boolean and count logic | `nestedWithAll()`, `nestedWithAny()`, `atLeast()`, `exactly()`, `atMost()` | Needs a typed representation of event relationships, apertures, distinctness, and index anchors. |
| Advanced windows and date adjustment | `duringInterval()`, `eventStarts()`, `eventEnds()`, `dateAdjustment()` | The current flow intentionally fails closed for free-form windows outside explicit supported modes. |
| Censoring, demographics, provider, provenance, and source restrictions | `censoringEvents()`, demographic and attribute helpers | These must be represented in the cohort-plan model and reviewed against vocabulary/CDM semantics. |
| Database-backed hydration | `getConceptSetDetails()` and attribute hydration | Optional usability enhancement for Atlas-readable concept metadata; it must not become a runtime requirement for generated definitions. |

## Implementation rule

Add a Capr capability only when all of the following are delivered together:

1. a typed scope/cohort-plan variant;
2. declarative prompt instructions and output-schema support;
3. deterministic Capr emission;
4. controlled Capr/CirceR validation;
5. focused semantic and regression tests; and
6. documentation of any ambiguity or clinical-review decision required from callers.

Until then, the flow must return an explicit unsupported or clarification response rather than approximate the requested logic.

For the canonical JSON, retrieval boundaries, and commands to render the reference or workflow guidance as Markdown on stdout, see [Offline Knowledge](OFFLINE_KNOWLEDGE.md).
