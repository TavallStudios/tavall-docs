# Tavs, Apps, Private Repositories, and Priority Rules

> **Status:** Active  
> **Applies to:** Tavall-built Apps, Tavs, App repositories and manifests, Factory priority tags, merge timing, and agent instruction prose  
> **Authority:** Owner directive 2026-12-29 (Tavall Architecture and Verification prompt, Sections 1–8)  
> **Purpose:** Codify four permanent owner rules: private GitHub repositories for Tavall-built Apps, Tav-first Tavs → Apps metadata attachment, P0–P6 priority as work-start ordering only, and lean decision skills with deterministically enforced prose pruned.

## 1. Private GitHub repositories by default for Tavall-built Apps

**Any Tavall-built App can and should be stored in a private GitHub repository by default.**

- The default location for every persistent Tavall App is one private GitHub repository under `TavallStudios/tavall-<app-slug>` (one App = one repository). Inline or workspace-UUID sources are not the default for persistent Apps.
- Private is the default visibility because Apps are Account-linked private items per the Tavall Files model: private items need no public review or public release, while making an item public is a new submission decided only by the owner.
- The repository stays private unless the owner explicitly decides to publish it. Public publication then follows the public repository README, release, permission, secret-scan, and private-detail rules in [README_STANDARDS.md](README_STANDARDS.md) and [DOCUMENTATION_STANDARDS.md](DOCUMENTATION_STANDARDS.md).
- Each App repository is the single source of truth for that App's source, manifest, and releases; registry entries and manifests reference the repository commit and content digest rather than copying the App source.
- This rule pairs with the platform Template Creator skill default (`tavall-template-creator`, TavallStudios/tavall-ai#446) and does not by itself authorize publishing, marketplace listing, or public release.

## 2. Tavs first, then Apps, attached to Tavs in cascading JSON metadata

**Architecture and metadata order starts with Tavs, then Apps, and Apps attach to Tavs in cascading JSON metadata.**

```text
Tav (top-level agent identity, goal, permissions, memory)
  └── attached App(s) (screen, MCP/plugin, repository reference)
        └── cascading JSON metadata (schemaVersion, tavId, attachedApps, permissions)
```

- **Tavs are the starting layer.** A Tav owns the agent identity, goal, permissions, and memory. Tavs exist independently of any single App.
- **Apps attach to Tavs.** An App is attached to a Tav through its manifest's cascading JSON metadata: the App declares its owning `tavId` (or is listed in the Tav's `attachedApps`), and the metadata resolves Tav-first so an App never floats without a declared Tav owner when it is Tav-attached.
- **Cascading metadata is typed JSON.** Every App manifest carries an explicit `schemaVersion`. Metadata cascades from Tav to attached App with deterministic JSON (stable key order, 2-space indentation), and a child App cannot widen the Tav's permissions or access scope.
- **Private repository reference.** Each attached App's manifest points at its private GitHub repository (`TavallStudios/tavall-<app-slug>`) plus the immutable commit SHA and SHA-256 content digest used for loading.
- **Fail closed on invalid metadata.** Missing or unknown `schemaVersion`, unknown `tavId`, or a widened child permission is rejected at load or dispatch time rather than inferred from path or title.
- **Enforcement state:** schema validation, Tav-to-App attachment resolution, and non-widening permission checks are owned by the platform manifest runtime. Until a mechanical Tavall Lint rule exists for this ordering, the rule is recorded as `unchecked` debt under [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) Section 13 (`rules.lint-backed`), not claimed as lint-enforced.

## 3. P0–P6 priority tags govern what work starts next, never merge timing

**`P0`–`P6` priority tags govern what work starts next. They never block or delay merging a ready pull request.**

- Priority ordering decides which queued or new work starts next: `P0` first, then `P1`, down to `P6`. The P0–P6 definitions and issue-metadata sourcing stay owned by [WORK_TRACKING.md](WORK_TRACKING.md) ("Priority").
- **Merge timing is independent of priority.** A pull request whose exact-head validation and metadata pass is merged immediately on evidence PASS, regardless of whether its priority tag is `P0` or `P6`. Priority is not a merge gate, a queue position for merging, or a reason to hold a passing PR behind higher-priority work.
- A `P0` label never authorizes skipping validation, and a low-priority label never causes a passing PR to wait. The existing no-human-review-gate and immediate-merge rules in [GIT_WORKFLOW.md](GIT_WORKFLOW.md) Section 2 and lint rule `git.no-human-review-gate-block` remain in force.
- **Enforcement state:** merge gating is enforced by the Factory/Git pipeline checks; the separation between priority ordering and merge timing is recorded as `unchecked` lint debt until a mechanical rule exists.

## 4. Lean decision skills and pruning deterministically enforced prose

**Keep lean decision skills; prune agent instruction prose that is already enforced deterministically.**

- **Retained decision skills:** `design-principles`, `project-goals`, and `empirical-research` remain the lean decision-making skills. They carry judgment guidance that deterministic checks cannot express and are not replaced by prose rule copies.
- **Prune deterministically enforced prose:** when a rule is enforced by a Tavall Lint rule, CI script, or typed schema, agent instruction files and docs point at the owning rule and document instead of restating the prose. Prose alone is not enforcement, and duplicated prose drifts from the check.
- **Rule mapping:** every owner rule in a Workflow rules package maps to at least one Tavall Lint rule id per [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) Section 13 (`rules.lint-backed`). A rule with no mechanical check is recorded as `unchecked` with a reason and reported as open debt.

### Deterministically enforced rules eligible for prose pruning

| Enforced behavior | Owning deterministic check | Prose that may be pruned to a pointer |
| --- | --- | --- |
| Commit subjects and PR titles use typed grammar | `git.typed-subject`, `scripts/ci/check_commit_format.py` | Repeated type-prefix lists outside [GIT_WORKFLOW.md](GIT_WORKFLOW.md) §5.2 |
| No human review gate blocks merge after exact-head checks pass | `git.no-human-review-gate-block` | Duplicated merge-gate prose in agent instructions |
| No prohibited local orchestration Markdown ledgers | `git.no-local-orchestration-ledgers` | Repeated "do not create local ledgers" prose |
| Working tree hygiene and branch commit-range format | `git.working-tree-hygiene`, `git.commit-range-format` | Repeated hygiene checklists in prompts |
| Docs text integrity, local links, and routing targets resolve | `docs.native-validation`, `docs.routing-targets-verified` | Repeated link/routing reminders |
| No hand-maintained tracked `AGENTS.md`/`AGENT.md` | `docs.no-hand-maintained-agents-md` | Repeated repository AGENTS.md prohibition prose |
| Docs avoid walls of text and markdownlint defects | `docs.no-walls-of-text`, `docs.markdownlint-hygiene` | Repeated writing-style reminders |
| TODO projection metadata and document structure rules | `docs.todo-projection-metadata`, `docs.design-structure`, `docs.progression-structure`, `docs.deployment-structure`, `docs.general-article-marketing-structure` | Repeated template and TODO projection prose |
| Factory goal → issue → typed doc read chain | `agent.factory-issue-docs-chain` | Duplicated read-order prose in provider instructions |
| Default test account production verification | `agent.system-account-prod-verification` | Duplicated verification-account prose |
| Tavall MCP called on every prompt and provider | `agent.tavall-mcp-every-prompt` | Provider-specific rule copies beyond the thin pointer |
| No per-heading doc-section skill adapters | `agent.no-doc-section-skill-adapters` | Repeated section-skill retirement prose |
| Plugin agent schema and registry projection identity | `agent.plugin-agent-schema-contract`, `agent.registry-projections-identical` | Repeated schema and projection reminders |
| Owner rules map to lint rule ids | `rules.lint-backed` | Unmapped prose-only rule bullets |
| Retired infrastructure not presented as active authority | `docs.no-retired-infra-as-active` | Repeated retired-infrastructure warnings |
| Single source of truth replaces, never stacks | `arch.single-source-of-truth` | Repeated "delete the inferior version" prose |

## Related owners

- [README_STANDARDS.md](README_STANDARDS.md) — private/public repository README templates and exposure boundaries.
- [DOCUMENTATION_STANDARDS.md](DOCUMENTATION_STANDARDS.md) — authority, lifecycle, evidence, and publication rules.
- [WORK_TRACKING.md](WORK_TRACKING.md) — P0–P6 priority definitions and issue-metadata sourcing.
- [GIT_WORKFLOW.md](GIT_WORKFLOW.md) — immediate merge on exact-head evidence PASS and no human review gate.
- [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) — lint-backed owner rules, MCP every prompt, and skill-candidate review.
- [WORKFLOW_REPOSITORY_AND_REGISTRY_OWNERSHIP.md](WORKFLOW_REPOSITORY_AND_REGISTRY_OWNERSHIP.md) — repository, registry, and listing ownership boundaries.

## DOC TODO:

### Document next steps

- [ ] Map the private-repository default, Tavs → Apps cascading metadata order, and priority-independent merge timing to concrete Tavall Lint rule ids once those rules exist; keep them recorded as `unchecked` until then.
- [ ] Confirm the canonical manifest field names (`tavId`, `attachedApps`, `schemaVersion`) against the shipped Forge/UniUI JSON manifest schema and update the example in Section 2 if they differ.
- [ ] Point to the canonical lean decision skill paths once `design-principles`, `project-goals`, and `empirical-research` are published in their owning repository.

### System next steps

- No product/runtime implementation work is owned by this document.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/TAVS_APPS_PRIVATE_REPOSITORIES_AND_PRIORITY_RULES.md` | 2026-12-29 8:40 PM UTC | Owner directive 2026-12-29; DS-1 audit PR. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-29 | Shared quality policy; Notion is retired history. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-29 8:40 PM UTC | GitHub | `CREATED` | `TavallStudios/tavall-docs/docs/quality/TAVS_APPS_PRIVATE_REPOSITORIES_AND_PRIORITY_RULES.md` | — | Owner directive 2026-12-29 | Codified private GitHub repos by default for Tavall Apps, Tavs → Apps cascading JSON attachment, P0–P6 work-start-only priority, and lean decision skills with pruned enforced prose. |

</details>
