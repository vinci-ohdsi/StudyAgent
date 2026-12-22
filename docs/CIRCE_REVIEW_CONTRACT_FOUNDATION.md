# Circe-first review contract and bounded shell slice

`POST /flows/phenotype_make_computable` accepts the versioned `circe-review-1`
contract described here. The older unversioned path remains present during the
coordinated client cutover. The versioned flow is client-independent: ACP owns
review and technical gates, MCP serves deterministic construction and checks,
and clients own presentation and durable storage. No action implies clinical
validity or authorizes cohort execution.

## Supported patterns and limits

- `drug_condition_age_overlap_v1`: Drug entry with an overlap-based drug-free
  lookback, supporting Condition evidence in an index-anchored window, and an
  explicit minimum age. The bounded shell adapter supports first qualifying
  events, entry qualification for the Condition, fixed exit from index start,
  and explicit era padding. Other choices fail closed.
- `condition_repeated_v1`: direct Condition entry with the event limits and fixed
  end-date exit from the synthetic derivative of corpus case 100.
- `condition_visit_overlap_v1`: Condition with qualifying Visit overlap and
  fixed start-date exit from the synthetic derivative of corpus case 743.

The latter two patterns are exercised through ACP tests; the interactive
Circe-first shell currently exposes the combined Drug pattern only. These are
bounded construction surfaces, not a general compositional Circe editor.
Vocabulary restrictions are currently unsupported: clients must explicitly
supply empty vocabulary-filter arrays. Candidate limits are retrieval bounds,
not completeness evidence. The database search provider supports up to 500
candidates per lane and reports truncation when known.

The tested CirceR version calculates age as **event year minus birth year**, not
exact birthday age. The shell states this and requires the user to explicitly
confirm that the displayed scope captures every requirement in the cohort
statement. The narrative and that decision are part of the scope snapshot.
No clinical or concept-policy decision is made by the service or a model.

## Contract and decisions

The flow actions are `capabilities`, `assess_scope`, `retrieve_candidates`,
`assess_policy`, `construct_draft`, `assess_review`, `technical_check`, and
`approve_expression`. Candidate retrieval requires an explicit scope
attestation. Policy assessment returns digests for human review; it does not approve policies. Draft construction requires explicit scope and exact policy attestations and returns an expression that still requires separate approval. Scope,
concept-policy, and expression attestations are separate. Before expression
approval, ACP re-runs technical checks and requires the expression attestation
to bind to the resulting technical-check digest. It returns the original
approved expression and exact policy object, not a Capr round trip.

A snapshot includes scope, a requirements ledger, concept policies, and the
Circe expression. The scope digest binds the scope and normalized ledger. Policy
and expression attestations also bind their respective artifact digests; a
change invalidates the affected decisions. Digests identify artifacts, not
user identity or authorization. Clients retain and resubmit the snapshot and
attestations; no server-held review session is needed for resume. The R shell persists the policy attestation at the decision and revalidates saved approvals before importing a resumed expression.

`study-agent-json-1` hashes compact ASCII-escaped JSON with keys sorted by
Unicode code point and list order preserved. Its SHA-256 input is the ASCII
version string, a line feed, then the serialized object. Artifact objects are
limited to 1,000,000 serialized bytes and 64 levels; the scope/ledger bundle is
subject to the same limit. Fractional numbers are currently rejected. Requests
are limited to 3,100,000 bytes and 100 attestations.

Requirements have an ID, text, kind, structured parameters, and provenance.
A user correction retains prior text in `supersedes`. For the combined pattern,
the reviewed ledger contains one each of `drug_index`, `age`,
`drug_free_lookback`, `supporting_condition`, `prior_observation`,
`event_order`, `fixed_exit`, and `era`. ACP reports item-level expression
paths after matching the exact bounded reconstruction. Missing, duplicate,
unknown, or mismatched requirements leave coverage incomplete. Coverage checks
the declared ledger; it does not prove narrative completeness, clinical
correctness, or data suitability.

## Technical and Capr checks

ACP verifies the reviewed concept-set inventory, reconstructs the bounded draft
and compares its digest with the reviewed expression, checks declared
requirement coverage, and requests fresh CirceR parsing and SQL generation.
The currently enabled technical profile accepts CirceR **1.3.3**; unknown
versions fail closed. Technical success means these stated checks passed. SQL
is generated, not executed against the user's database, and clinical review is
reported separately as not assessed.

MCP independently attempts `Capr::jsonToCapr` in strict mode. It never uses
skip mode or executes converter-generated R. When conversion succeeds, its R
text is an optional human-readable artifact; it does not replace the approved
Circe JSON. When conversion is unavailable, the reviewed Circe workflow may
continue if its own checks pass, while Capr-dependent steps remain blocked and
the limitation is reported.

Diagnostics use fixed R code, a temporary working directory, a 120-second wall
limit, a 2 GB R vector-heap limit, a 512 MB JVM heap limit, and bounded input
and returned output. These are not a total-memory limit or an OS security
sandbox. `/capabilities` reports the live MCP tool inventory; R version and
vocabulary-provider compatibility remain unknown until separately checked.
`/ohdsi` is advisory: ACP supplies current service capability facts and labels
client-held review status as not independently rechecked during dialogue.

## Shell review and resume

In the Strategus shell's create path, enter `circe` at the cohort statement
prompt to select the bounded combined pattern. The shell collects every scope
choice explicitly, presents the requirement ledger, asks for narrative
completeness and scope confirmation, and retrieves candidate lanes. It writes a
candidate CSV and records the complete response and truncation information in
an immutable revision checkpoint.

For selected CSV rows, enter `yes` in `selected` and explicit `yes` or `no` in
`excluded`, `descendants`, and `mapped`. Do not change the frozen candidate
columns. The shell previews the resulting policies and requires `approve
policies`; it then shows the exact Circe expression and requires `approve
expression` after technical checks. `/back` preserves completed decisions.
Re-enter `circe` and choose `resume` to continue, or `new` to begin a new
review without overwriting previous checkpoints.

An approved checkpoint includes `approved-circe.json`,
`approved-concept-policies.json`, `reviewed-requirements.json`,
`approved-candidate-review.csv`, `attestations.json`, and
`technical-check.json`, and `clinical-review.json`. `strict-capr.R` appears only when strict conversion is
available. Clinical review is a separate user-attested or deferred decision; identity, clinical validity, and database-level validity are not verified. Importing a definition is separate from running a study.

## Synthetic verification

The Study Agent and Strategus test harnesses contain provenance-documented
synthetic derivatives of cases 100 and 743 and a synthetic combined case. The
combined timelines exercise drug overlap and observation boundaries, Condition
windows, age years 17 and 18, a later first qualifying exposure, and concept
flags for descendants, mappings, and exclusions. The SQL is executed against
synthetic DuckDB tables; no real patient records or private archive are needed.
These tests are not clinical validation.

For an end-to-end synthetic protocol smoke, install the updated ACP client into
an isolated R library, then run from the Study Agent repository:

```sh
R_LIBS_USER=<renv-library> uv run python scripts/smoke_circe_first_synthetic.py \
  --r-shell <strategus-assistant-source> --client-library <isolated-client-library> \
  --r-library <renv-library>
```

The smoke uses a temporary synthetic SQLite vocabulary and a real managed-stdio
MCP process. It does not test an actual OMOP database, Atlas/WebAPI, or an LLM.
