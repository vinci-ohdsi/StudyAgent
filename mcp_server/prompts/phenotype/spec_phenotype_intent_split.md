Return JSON that matches the output schema.
- Provide a short plan for how you derived the cohort statements.
- Provide a concise target cohort statement (index cohort) based on the study intent.
- Provide a concise outcome cohort statement (event cohort) based on the study intent.
- Include a brief rationale that connects the statements to the study intent.
- Optionally include 1-3 clarifying questions if the study intent is ambiguous.

Use this guidance for the statements:
- Target cohort: "If you were designing an observational retrospective study with the following study intent,
  what would be the target cohort for the study? In other words, the subset of the sampling frame for which
  you would define an index date which would be distinct from the outcome cohort, which would be the persons
  who had the event of interest."
- Outcome cohort: "If you were designing an observational retrospective study with the following study intent,
  what would be the outcome cohort for the study? In other words, the subset of the sampling frame for which
  you would define an event of interest that would likely occur after the index date for persons in a target cohort."

When `workflow_context` is `incidence`:
- Draft the outcome cohort statement around the outcome event and its intrinsic clinical criteria. Do not repeat an exposure or timing relative to target cohort entry as a requirement of the outcome cohort merely because the study intent describes follow-up after exposure.
- Preserve clinically meaningful criteria and timing internal to the outcome definition. If it is unclear whether a temporal criterion belongs in the outcome definition or the analysis, raise a clarifying question rather than silently discarding it.
- Describe any stated target-to-outcome timing in the rationale or questions for subsequent time-at-risk review; do not assert that a time window has been configured. The reviewer may retain or change either cohort statement.

When workflow context is absent or different, do not assume an incidence study or its time-at-risk configuration.
