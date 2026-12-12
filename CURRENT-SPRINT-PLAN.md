# Current Sprint Plan — New Codex Session Handoff

You are starting in the Study Agent repository:

```text
/ai-agent/HadesProject/OHDSI-Study-Agent
```

This is a planning and compatibility sprint. Begin by reviewing the current
working state and this document. Do not discard worktrees, abort merges, reset
branches, push branches, or change deployment configuration without first
confirming the intended next step with the user.

## Sprint outcome

The first sprint gate is **WebAPI v3.0.2 functioning with the latest Study
Agent ACP/MCP**, starting with the high-priority phenotype workflow. This must
be established before finalizing either the Atlas v3.0.2 port or a new Atlas
plug-in implementation.

The eventual delivery direction is an air-gappable Atlas/WebAPI/Study Agent
deployment, with review-gated human workflow preserved and no browser access to
ACP or MCP.

## What has been proven

### Historical conference replay

The Sep. 29, 2026 demo tuple was recreated and exercised successfully:

| Component | Historical checkpoint |
|---|---|
| Study Agent | `eb6f8cf82…` on `feat/study-agent-demo-implementation` |
| Atlas3 | `4c9a0a74…` |
| WebAPI3 | `d286d12f9cc39f6c95c51b2fffd8058836758841` |

The later symposium pair used as the conference-fork baseline is:

| Component | Conference fork baseline |
|---|---|
| Atlas3 | `da4cc12e46d7ab7e393f08d657855a65540fbe68` |
| WebAPI3 | `f7c0d5fabad5fd052461362b8ab3c502e3c22929` |

The following user journeys worked in the historical replay:

1. Cohort `/ohdsi` → narrative → phenotype recommendation / starting-definition
   selection.
2. Cohort `/ohdsi` → make computable → concept search / review-gated proposal.
3. Concept Set `/ohdsi` → dialogue → proposal → policy review → apply → normal
   Concept Set persistence → provenance finalization.

Browser HAR evidence showed that browser traffic went only to Atlas/WebAPI;
there were no direct browser requests to ACP or MCP. The saved HARs are under
`sandbox/`, but they contain browser bearer tokens and must be treated as
sensitive: do not commit, paste, or redistribute raw copies. Redact them before
using them as release evidence.

### Historical runtime findings

The historical proposal smoke failure was not a vocabulary/Hecate problem. The
database-backed provider worked. The LLM output was truncated because the
historical proposal flow supplied too many candidates to a limited completion;
the current Study Agent branch was previously adjusted to cap/deduplicate that
candidate set. Do not alter the detached historical checkpoint merely to make it
pass; it is useful as a reproducibility baseline.

The historical WebAPI Maven build fails in a *linked Git worktree* because
`git-commit-id-plugin` 4.0.0 mishandles that layout and reports the valid pinned
commit as missing. A normal clone of the same commit builds successfully under
Java 21. Prefer normal clones for WebAPI workspaces.

## Current port workspaces

These workspaces were intentionally created as normal clones:

```text
sandbox/ports/v3.0.2/WebAPI3
sandbox/ports/v3.0.2/Atlas3
```

The official immutable targets are:

| Project | Upstream target |
|---|---|
| Atlas3 | `v3.0.2` / `394e6821e13d03e20b68f2d9286130ee37ca1f83` |
| WebAPI | `v3.0.2` / `1d7a97bb5ae5d7635456f8113ab8f4ea6a8616c4` |

### WebAPI status

`sandbox/ports/v3.0.2/WebAPI3` is on branch `port/v3.0.2` with local commit:

```text
9dcf1268 Port WebAPI fork to upstream v3.0.2
```

The merge had no conflicts. It passed:

```text
mvn clean package -DskipTests -Dpackaging.type=jar
mvn test -Dpackaging.type=jar
```

The test run reported 35 tests, 0 failures, 0 errors, and 3 skips. This commit
is intentionally local and not yet pushed.

### Atlas status — **paused merge; do not resolve yet**

`sandbox/ports/v3.0.2/Atlas3` is on `port/v3.0.2` with an uncommitted merge in
progress from `upstream/port-target-v3.0.2`.

There are ten unresolved paths:

```text
package.json
package-lock.json
src/components/cohort/CohortBuilder.vue
src/components/concepts/ConceptSearch.vue
src/components/concepts/ConceptSearchInline.vue       (modify/delete)
src/components/concepts/ConceptSetEditor.vue
src/components/config/permissions/RoleImportDialog.vue
src/views/CohortBuilderView.vue
src/views/CohortsView.vue
src/views/ConceptsView.vue
```

This is expected: upstream v3.0.2 substantially changed the same cohort and
concept-set UI seams used by the conference Study Agent integration. Do not
manually merge `package-lock.json`; resolve `package.json` first and regenerate
the lockfile later if the direct-merge strategy is selected.

There are two valid paths that require a user decision:

1. Finish a direct Atlas merge/transplant to restore the conference UI quickly.
2. Abort this uncommitted merge deliberately and use an upstream-first plug-in
   redesign, carrying forward only the required Study Agent behavior.

Do not run `git merge --abort` without revisiting that decision with the user.

## Product priorities and guardrails

### Priority order

1. **Phenotype recommendation, selection, and handoff/conversion to a usable
   cohort definition** is the initial product and migration priority.
2. Concept-set assistance and richer cohort creation remain important, but are
   later work. They need further UI design and support for more cohort
   specifications.

`/ohdsi` is a contextual task router and review workbench, not simply a chat
box. It needs to support:

```text
narrative
  → intent triage
  → reviewable phenotype shortlist with provenance/readiness
  → explicit user choice:
       use existing definition
       use as conversion reference
       browse the phenotype library
       start a new computable definition
```

The UI must distinguish meaningful readiness states such as Circe availability,
conversion required, and in review. Never imply clinical validation from a
technical validation result.

### Non-negotiable safety and architecture rules

- Browser → WebAPI → ACP → MCP is the intended boundary. Browsers must never
  call ACP or MCP directly.
- No PHI/PII may be sent to an LLM. Preserve Keeper sanitization and fail-closed
  behavior.
- Scope confirmation, candidate retrieval, policy review, explicit approval,
  technical validation, and persistence are separate states. Do not silently
  turn a candidate list or model response into a clinical decision.
- WebAPI owns authenticated sessions, durable review/provenance state, and
  persistence checks. ACP technical success is not clinical or database-level
  validation.
- Record model identifier/version or immutable digest, serving stack, and
  relevant inference settings for an LLM-dependent evaluation/release.

## Plug-in architecture assessment

Atlas v3.0.2 has a genuine Single-SPA/SystemJS plug-in framework. Relevant
files include:

- `src/models/PluginModels.ts`
- `src/services/PluginConfigService.ts`
- `src/plugins/core/PluginLoader.ts`
- `src/plugins/host/parcelLoader.ts`
- `src/plugins/messaging/HostMessageBus.ts`
- `src/plugins/host/pythiaBridge.ts`
- `docs/plugin-development-with-atlas-ui.md`

Pythia demonstrates a plug-in-loaded AI advisor, but the actual Pythia plug-in
bundle/source is not tracked in these local Atlas trees; only its manifest and
host-side bridge are present.

The plug-in framework provides local plug-in loading, auth context/token access,
message bus, navigation, notifications, Concept Set chooser/editor dialogs,
menus, tabs, and parcels. Pythia also has a host bridge that can apply approved
proposals to Atlas stores.

Current limitations matter:

- `pythiaBridge.ts` accepts AI mutation/context messages only from the hard-coded
  `pythia-plugin` ID.
- The global FAB/overlay host in `App.vue` is Pythia-specific.
- Generic plug-in mount points do not inject a tab into Concept Set Editor or
  controls into Cohort Builder.
- WebMCP is intentionally ungated and is **not** suitable for review-gated
  Study Agent workflows.

The likely durable design is:

```text
small contextual /ohdsi launcher
  → full Study Agent plug-in workbench
  → local WebAPI session endpoints
  → explicit review and approval
  → allowlisted host capability bridge for an approved Atlas handoff
```

The initial plug-in proof should be narrow: render a Study Agent parcel, obtain
approved host context, call a safe local WebAPI dialogue/phenotype endpoint, and
prove that it has no direct ACP/MCP browser traffic. Do not attempt a full
reimplementation of embedded concept-set/cohort UI as the first plug-in task.

## Air-gapped release requirements

Build on an Internet-connected GitHub Actions Windows runner, then transfer
immutable artifacts into the air-gapped environment. The air-gapped target
should not require Git, Java, Node, npm, Maven, or a compiler.

The release manifest must pin the source SHA for WebAPI, Atlas, and the Study
Agent plug-in, plus configuration-template revision. Capture checksums, SBOMs,
and build provenance.

Expected artifacts:

| Component | Artifact | Deployment |
|---|---|---|
| WebAPI | JAR or WAR plus non-secret config template | Java service or servlet host |
| Atlas | built static site | IIS |
| Study Agent plug-in | SystemJS JS bundle and CSS | IIS tree under `plugins/study-agent-plugin/` |

IIS serves static Atlas/plug-in files. It does not run WebAPI; WebAPI requires a
separate Java hosting arrangement. IIS must route/reverse-proxy `/WebAPI/...`
to the local WebAPI service.

The plug-in runtime itself can be air-gapped. It dynamically loads only local
relative assets when packaged correctly:

```text
vendor/system.js
vendor/named-register.js
vendor/vue.global.js
vendor/vue-router.global.js
plugin-runtime.js
plugins/<plugin-id>/index.system.js
plugins/<plugin-id>/style.css
config/plugins.json
```

`scripts/build-vendor.mjs` stages the vendor assets from `node_modules` during
the build. Production `plugins.json` must use relative same-origin entry points;
the framework technically permits `http`/`https` entry points, which should not
be used in the air-gapped release. Plug-in bundles are trusted first-party code
and receive browser auth-token access, so apply release integrity controls.

WebAPI YAML, secrets, database configuration, local ACP/MCP addresses, LLM
configuration, and other environment-specific values are deployment-time
configuration, not baked into the build artifact.

## First sprint task: latest Study Agent / WebAPI compatibility

Do this before continuing the Atlas merge or starting a plug-in implementation.

The conference WebAPI integration calls named ACP flows with concrete JSON
contracts. Latest Study Agent must be treated as a compatibility migration, not
a drop-in replacement. Define the following compatibility levels:

| Level | Sprint requirement |
|---|---|
| L1 | `/ohdsi` intent/dialogue, phenotype recommendation/selection, phenotype-library search, and review-gated phenotype-to-computable handoff |
| L2 | Concept-set dialogue, proposal, policy review, apply, persistence, and provenance |
| L3 | Broader cohort authoring/refinement and advanced multi-component specifications |

For each WebAPI controller call, map:

```text
WebAPI controller → ACP route → request schema → response/status/artifact schema
                  → MCP dependency → WebAPI/Atlas consumer
```

Then run latest MCP, latest ACP, and the WebAPI v3.0.2 port. Exercise L1
directly through WebAPI before using Atlas as the browser client. Restart MCP,
then ACP, then WebAPI when changing their relevant runtime/configuration.

Use the historical Atlas replay only as a known browser client once WebAPI-level
contracts pass. Re-run browser/HAR boundary checks after the direct integration
checks.

Prefer a small versioned compatibility adapter and contract fixtures/tests in
WebAPI over scattered controller assumptions about ACP internals.

## Resume issue #111 next

After orienting and confirming the current root worktree state, return to:

<https://github.com/OHDSI/StudyAgent/issues/111>

Prior investigation found that this is not simply a missing vocabulary/Hecate
configuration. The modern ACP has incomplete/broken conference-era concept-set
assistance pieces: issue evidence included missing
`ConceptSetProposalInput`/`ConceptSetProposalOutput`/`PolicyProposal` models and
the absent MCP tool `concept_set_expression_validate`.

The complete historical implementation is available in Study Agent history at
`origin/feat/study-agent-demo-implementation`, notably `f5751f0` (tagged around
the Sep. 29 demo). It contains models, imports, technical validation, tool
registration, and tests. Do **not** wholesale-merge that branch. Use it as a
source for a focused modern port that honors the current review/provenance
guardrails and current canonical ConceptSetExpression contract.

Issue #111 is particularly relevant to L2. Do not block L1 phenotype
recommendation/selection on resolving every concept-set assistance feature, but
make any disabled/deferred capability explicit rather than silently failing.

## Suggested immediate sequence

1. Read `AGENTS.md`, this plan, current root `git status`, and the status of the
   two port workspaces.
2. Reopen issue #111 and audit its current code-level state against the latest
   Study Agent branch and the historical implementation.
3. Create the WebAPI↔ACP contract matrix, prioritizing L1.
4. Make and test only the minimal compatibility changes needed for L1 on the
   WebAPI v3.0.2 port and latest Study Agent.
5. Decide whether L2 is included in this sprint after the #111 assessment.
6. Only then return to the Atlas direct-merge versus plug-in-first decision.

Use `uv run` for Study Agent commands. Do not modify the parent R environment
or run `renv::restore()` merely to make a check pass.
