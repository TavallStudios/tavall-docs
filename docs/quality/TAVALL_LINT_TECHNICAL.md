# Tavall Lint — TECHNICAL

> **BACKUP / NOT AUTHORITATIVE.** [Tavall Lint — TECHNICAL](https://app.notion.com/p/42d38458ddfd81b48953eae6516f31a7) is canonical.

**Document Type:** TECHNICAL · **Scope:** SYSTEM · **Lifecycle:** FINAL_DRAFT · **Status:** Designing; no implementation or production enforcement claimed  
**Owner:** Tavall architecture governance / Tavall Docs; implementation placement pending source reconciliation.  
**Work:** [Docs #186](https://github.com/TavallStudios/tavall-docs/issues/186) · **Factory:** [Accelerate Tavall engineering with one artifact-first CI and continuous verification standard](https://app.notion.com/p/42638458ddfd8112bec3c943196a9b34)  
**GitHub draft:** [TAVALL_LINT_TECHNICAL.md](https://github.com/TavallStudios/tavall-docs/blob/working/tavall-lint-design-186/docs/quality/TAVALL_LINT_TECHNICAL.md)

## About

Technical companion to the Tavall Lint DESIGN. Defines proposed typed contracts and staged validation; canonical policy remains in governing Docs.

## Contracts (proposed)

| Contract | Required information |
| --- | --- |
| Rule definition | Stable ID, title, owner, authority path/section/revision, engine, applicability, severity, lifecycle, exceptions, evidence method |
| Analysis request | Exact source/dirty-worktree identity, base, changed paths/module, language, policy digest, dependency/project model, mode |
| Finding | Rule ID, authored source range, message, reason, remediation, authority pointer, engine, severity, disposition, evidence |
| Report | Request/source and policy identity, tool versions, findings, execution/coverage, unavailable checks, PASS/FAIL/INCOMPLETE |
| Exception | Rule and violation fingerprint, scope, owner approval, reason, expiry/review, migration link |

Rule lifecycle and severity are separate. Debt is disposition. Active binding rules only block after approval and verified adoption; missing evidence is INCOMPLETE, never a false PASS. Example identifiers are illustrative until registry assignment.

## Analysis engines

- JDT ASTParser / resolved bindings; reuse persistent JDT LS project model where appropriate. Resolve actual Gradle classpath. TIDI owns expanded DependencyAccess source lowering; consume its existing lowerSources/source map, map diagnostics to authored files, avoid editing generated output. Unresolved/recovered bindings require explicit incompleteness for binding-dependent rules.
- ast-grep for declarative structural patterns in supported non-Java languages; do not mistake syntax matching for type/semantic proof. Oxlint for JS/TS. Error Prone and Semgrep optional after benchmark, licensing and overlap review.
- Reuse commit-format, document routing and native validators for Markdown, Git, module, configuration, manifests and artifact identity. Cross-repo rules resolve the authorized exact source graph; no arbitrary adjacent checkout.
- AI semantic findings carry reasoning and exact governing section; do not fabricate deterministic violations or use inference in deterministic checks.

## Incremental analysis and caching

- Key by source/tree or file content hash, relevant project/dependency graph, TIDI lowering identity, engine version, rule pack revision, config/exception revisions. Invalidate transitive affected modules when ABI/dependency changes; unknown impact escalates scope.
- Reuse ASTs/project models; isolated workspace/generation boundaries. Cache is disposable. No new service/scheduler required.
- Proposed targets (not benchmarks): warm structural single file \<100 ms; typed Java \<500 ms; changed files 1–3 s; module graph 1–5 s. Measure p50/p95 plus cold startup and memory; do not promise until observed.

## Enforcement and delivery

| Stage | Checks |
| --- | --- |
| Preflight | Resolve applicable rule/owner docs; report missing authority |
| Editor / harness | Incremental diagnostics, actionable fixes; no arbitrary blocking edits |
| Post-edit / commit | Changed-file/module rules, docs and Git grammar; safe deterministic autofixes only |
| Merge | Exact-head Tavall CI receipt, rule-pack digest, dependency/source identity, applicable accepted checks and debt ratchet |
| Deploy | Existing owner configuration/security/artifact/runtime admission gates; not a new lint deployment system |

Use canonical Tavall CI ladder and existing <code>tavall ca</code> / Java architecture-check workflow; choose a single reusable implementation. No GitHub Actions compute. No new Maven/GitHub Packages dependency path. Reuse same approved immutable artifacts.

## Rollout / verification

1. Recover all 10 passes, deduplicate and classify each requirement, resolve policy conflicts and record rule owner/authority.
2. Build typed report and first deterministic pilot using existing owner; fixtures for prohibited and permitted patterns, migration exemptions, false positives.
3. Shadow representative Java/JS/docs/Git repositories; test changed-file/ABI dependency invalidation, dirty worktree, TIDI lowered/generated mappings, missing bindings, cancellation and reproducibility.
4. Compare local/CI exact-source findings and timings; baseline only approved legacy violations, prove new violations rejected and removed violations cannot reappear.
5. Reconcile suspended architecture suite and canonical CI/Git policies; explicit approval before blocking; roll back rule-pack activation without weakening existing gates.
6. Integrate agent preflight/post-edit hooks, CLI/MCP/Workflow projections; test provider-independent discovery and same result. No new orchestrator.

## Security and authority

Rules cannot self-authorize deployment, spend, secrets or destructive action. Runtime gates are tested at their owning operation. Protect private evidence and secrets. PQ migration, local-first artifact synchronization and other newly accepted directions require source policy reconciliation, not blanket regex enforcement.

## Documentation

- DESIGN: [TAVALL_LINT_DESIGN.md](https://github.com/TavallStudios/tavall-docs/blob/working/tavall-lint-design-186/docs/quality/TAVALL_LINT_DESIGN.md).
- Governing: [CI_CD.md](https://github.com/TavallStudios/tavall-docs/blob/main/docs/quality/CI_CD.md), [CODE_ARCHITECTURE.md](https://github.com/TavallStudios/tavall-docs/blob/main/docs/quality/CODE_ARCHITECTURE.md), [VERSIONING.md](https://github.com/TavallStudios/tavall-docs/blob/main/docs/quality/VERSIONING.md).
- PROGRESSION: pending actual implementation evidence; no deployment record required for proposed local library.

## DOC TODO

- [ ] Reconcile exact owner module/contract and existing rule implementations before coding.
- [ ] Verify scope/latency/coverage/negative paths and record exact evidence in PROGRESSION.
- [ ] Keep DESIGN/TECHNICAL GitHub/Notion twins equivalent; activate only approved rules.

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | DRAFT_BRANCH | `docs/quality/TAVALL_LINT_TECHNICAL.md` | 2026-12-05 | Docs #186; draft branch |
| Notion | DRAFT_TWIN | [Tavall Lint — TECHNICAL](https://app.notion.com/p/42d38458ddfd81b48953eae6516f31a7) | 2026-12-05 | Created from same contract; render and parity readback pending |

### Update History

| Timestamp | Surface | Event | Evidence |
| --- | --- | --- | --- |
| 2026-12-05 | GitHub + Notion | CREATED | Founder-directed design intake, Docs #186; no implementation or gate activation |

</details>


## Shadow verification

The [rule pack](tavall-lint-rules.json) projects the ten-pass inventory (216 positions: 129 individual entries, 85 grouped-recovered positions across Passes 1–4, and 2 explicitly unverified gaps at 55–56) into 32 deduplicated rules with pinned source sections and SHA-256 digests: 12 runnable deterministic shadow checks and 20 classified external, suspended, proposed, or conflict rules. Hosted CI, review evidence, Oxlint, JDT/TIDI, runtime admission gates, and suspended Java architecture analysis remain with their owning capabilities and are never activated here.

From the Docs checkout, inspect, explain, or evaluate the projection:

```sh
python3 scripts/ci/lint_shadow.py inventory
python3 scripts/ci/lint_shadow.py rules
python3 scripts/ci/lint_shadow.py rules --category 182
python3 scripts/ci/lint_shadow.py explain git.typed-subject
python3 scripts/ci/lint_shadow.py check --subject "Docs: Record evidence" --git-base origin/main
```

A shadow finding is advisory. A stale authority, missing/shallow Git range base, or unreadable source yields `INCOMPLETE`. An absent optional input yields `SKIPPED`; checks owned by external, suspended, proposed, or conflicting authorities yield `DEFERRED`. The report includes the rule-pack digest, checkout revision, dirty state, and per-status summary counts. This pilot invokes no architecture-test task and adds no blocking CI gate.

The [Notion category lookup](https://app.notion.com/p/42e38458ddfd81ed85b9e3ff4d67cb9c) links the ten-pass intake, explains source gaps, and maps overlapping topics. `rules --category` returns `MAPPED`, `UNMAPPED`, or `UNVERIFIED_GAP` (for 55–56) with the lookup link. Hosted Docs quality and local verification share `scripts/ci/verify`, which runs the validator self-tests and writes `lint-shadow.json` beside the existing Docs evidence.
