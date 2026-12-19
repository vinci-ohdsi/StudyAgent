# Offline knowledge for phenotype creation

The focused `phenotype_make_computable` implementation keeps curated knowledge in local JSON so it can run without web access. It separates short clinical guidance used by ACP from a broader Capr reference exposed by MCP. These are advisory knowledge sources; neither changes the executable scope and coverage contracts, approves a concept policy, nor establishes clinical validity. URL source citations are provenance, not runtime dependencies.

## Compact clinical guidance used by ACP

[`offline_knowledge.json`](../mcp_server/prompts/phenotype_make_computable/offline_knowledge.json) currently contains versioned observation/drug-free-window and entry-order topics, each with an identifier, summary, essential text, detail, and source citations. The MCP prompt bundle includes the topic catalog and the two compact essentials. ACP supplies them to scope drafting and relevant `/ohdsi` context and can request one expansion of up to two topics via `phenotype_knowledge_fetch`. The scope ledger records knowledge provenance. Invalid or unavailable requests fail closed. The scope and dialogue prompt guard limits relevant prompts to 24,000 UTF-8 bytes without silent truncation; this is not a token budget, and deployment-specific context and output limits still need testing.

## Capr reference available through MCP

[`capr_knowledge.json`](../mcp_server/prompts/phenotype_make_computable/capr_knowledge.json) is the canonical source for the Capr reference and workflow guidance. It has a catalog version, document versions, and individually identified sections with a heading, kind, scope-field metadata, and content. Section content retains Markdown formatting for prose, tables, and examples. The `scope_fields` entries make future typed mapping possible; no automatic field-to-section selection is implemented. Workflow instructions in this reference do not override ACP contracts or human review.

- `capr_knowledge_catalog` returns document and section metadata without the content.
- `capr_knowledge_fetch` accepts one or two distinct known section IDs and returns their content. It rejects unknown, duplicate, or oversized requests; combined section content is limited to 12,000 UTF-8 bytes and is not silently truncated.
- ACP does not currently select, request, or inject these Capr sections into model prompts. Their presence in the catalog does not mean that the guided emitter supports every documented Capr feature. See [Capr Capability Gap](CAPR_FEATURE_GAP.md) and the [phenotype workflow](WORKFLOW_PHENOTYPE_MAKE_COMPUTABLE.md) for the supported surface.

Render a human-readable document on demand from the JSON, without maintaining a second copy:

```sh
uv run doit run --reporter=error-only render_capr_reference | less
uv run doit run --reporter=error-only render_capr_skill_reference | less
```

Use `> capr-reference.md` instead of the pipe to write a local file. `--reporter=error-only` keeps normal task-status messages out of stdout. The same commands work offline once the project environment is installed.

## Extending the pattern

This is an initial focused implementation, not yet a generic knowledge framework. When adding another knowledge domain:

1. Curate small, relevant units in a canonical structured artifact, with stable IDs, versions, and source/provenance information appropriate to the material. Avoid duplicating maintained human-readable copies; add a renderer when a readable view is useful.
2. Define a narrow catalog and bounded retrieval contract. Keep essential context small, reject invalid requests and oversized content rather than silently truncating, and measure both prompt bytes and actual model tokens in the deployed environment.
3. Explicitly choose where ACP requests and injects knowledge. Metadata alone does not implement routing, and an MCP tool being available does not mean a model can call it. Record provenance when knowledge informs a reviewable decision.
4. Keep knowledge separate from typed executable capabilities and validation. Do not infer clinical choices from reference material, or expose behavioral instructions as an override to the user's decisions and workflow guardrails.
5. Test schema and identifier stability, retrieval limits and failure behavior, intended ACP integration, provenance, and any renderer. Review sources and update versions when curated content or its meaning changes.

The existing clinical and Capr catalogs have different schemas and limits; adding domains or changing either contract requires corresponding implementation and tests. Do not assume the current Capr loader already accepts arbitrary new documents.
