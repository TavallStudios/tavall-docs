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
- PROGRESSION: [TAVALL_LINT_PROGRESSION.md](TAVALL_LINT_PROGRESSION.md) — implementation status, rule coverage, wrapped linters, benchmark evidence, and rollout gaps.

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


## Shadow and strict enforcement

The [rule pack](tavall-lint-rules.json) projects the ten-pass inventory (216 positions: 129 individual entries, 85 grouped-recovered positions across Passes 1–4, and 2 explicitly unverified gaps at 55–56), the full Tavall Module Architecture and delegated Code Architecture chapters (`docs/quality/code-architecture/*`), third-party tool wrapper boundaries, the wrapped GitHub CLI boundary (`tavall-gh`), the Notion-sole-authority / GitHub-backup rule (`docs.notion-sole-authority-github-backup`), and owner chat/org directives into 214 executable checks with pinned source sections, reciprocal inventory validation, and SHA-256 digests. Of those, 170 can block in strict mode and 44 are advisory. Six additional rule records identify evidence that must come from the owning runtime, review, or analyzer, and four records are retired. The inventory report distinguishes category mappings from binding enforcement. Every third-party linter and parser (`oxlint`, `ast-grep`, `ruff`, `shellcheck`, `yamllint`, JDK `jdeps`, `markdownlint-cli2`, `tree-sitter`) is invoked exclusively through its canonical `tavall-<tool>` wrapper in `scripts/ci/tavall_lint/wrappers/`. Suspended ArchUnit/architecture-test tasks remain permanently inactive and prohibited.

From the Docs checkout (or targeting any repository via `--target`), inspect, explain, or evaluate in `--mode shadow` (advisory migration) or `--mode strict` (binding gate):

```sh
tavall-lint inventory
tavall-lint rules
tavall-lint rules --category 182
tavall-lint explain git.typed-subject
tavall-lint preflight --category 181
tavall-lint check --mode strict --subject "Docs: Record evidence" --git-base origin/main
tavall-lint check --mode strict --changed --format text
tavall-lint check --mode strict --module docs --format sarif
tavall-lint check --mode strict --fix --target /path/to/repo
tavall-lint check --mode shadow --target /path/to/repo
```

Strict-mode exit contract:
- `0`: `PASS` or `PASS_WITH_DEBT` (every applicable binding rule passed, or findings are matched by valid unexpired entries in [tavall-lint-baseline.json](tavall-lint-baseline.json) with no stale or expired entries).
- `1`: `FINDINGS` (unbaselined violation of an accepted applicable rule, `EXPIRED_BASELINE`, or `STALE_BASELINE` after a baselined violation is fixed).
- `2`: `INCOMPLETE` (authority drift, invalid pack/baseline, unreadable source identity, missing/shallow required Git range, or missing required external binary such as `oxlint` when JS/TS files exist).
- `64`: invalid CLI arguments or unknown rule ID.

Shadow mode (`--mode shadow`) coexists for migration and exits `0` on findings while still returning `2` when the rule pack, baseline, or source identity cannot be loaded. Advisory results remain visible in strict reports without changing the strict exit status. Existing legacy `.tavallai/tavallai.json` is baselined explicitly as `DEBT` under `AGENT_ARCHITECTURE.md §6` until provenance-owner migration.

The [Notion category lookup](https://app.notion.com/p/42e38458ddfd81ed85b9e3ff4d67cb9c) links the ten-pass intake, explains source gaps, and maps overlapping topics. `rules --category` returns `MAPPED`, `UNMAPPED`, or `UNVERIFIED_GAP` (for 55–56) with the lookup link. Hosted Docs quality and local verification share `scripts/ci/verify`, which runs all validator self-tests, Docs build/integration checks, and the strict gate (`TAVALL_LINT_MODE=strict` default; `shadow` selectable) and writes `lint-<mode>.json` beside the existing Docs evidence.

## Duplication family (dup.*)

Owner direction 2026-12-09: check for and clear up duplications of every kind. The `dup.*` family in `scripts/ci/tavall_lint/rules_duplication.py` reports each duplicate group with the canonical location to keep (first by path order) and the duplicates to remove. Safe deterministic fixes run only through `check --fix`; heuristic rules report only.

- `dup.code-clone-blocks` — identical normalized Java/JS/TS/Python blocks (comments stripped, identifiers and literals replaced) of at least 80 tokens or 12 lines in two or more production locations. Report only; extract one shared implementation. Tests, generated output, `build/`, `node_modules/`, `upstream/` and `third_party/` trees are excluded.
- `dup.java-type-name-across-modules` — the same top-level production type name declared in two or more Gradle modules. Report only; keep one declaration and depend on it.
- `dup.http-route-mapping` — the same HTTP method and literal path mapped twice, combining class-level and method-level Spring mappings. Report only.
- `dup.config-keys` — duplicate keys in `.properties`, JSON objects, and TOML tables (YAML remains covered by `config.yamllint-syntax`). Autofix `.properties` only: Spring keeps the last value, so earlier lines are removed.
- `dup.gradle-dependency-and-include` — identical duplicate dependency declarations in one Gradle build file and duplicate `include(...)` entries in settings files. Autofix removes the exact duplicate lines or arguments.
- `dup.ci-source-pins` — the same repository listed twice in `.tavallci/ci.yaml` source pins. Autofix only when the pin lines are byte-identical.
- `dup.java-imports` — duplicate import lines in one Java file. Autofix removes repeats.
- `dup.doc-headings-and-paragraphs` — duplicate headings at the same level within one Markdown or HTML document, and identical paragraphs of at least 200 normalized characters across `docs/`. Report only.
- `dup.plugin-skill-agent-ids` — duplicate skill `name:` values in `SKILL.md` frontmatter and duplicate agent ids in `registry.yaml` or `agents/*/AGENT.md` files. Report only.
- `dup.workflow-manifest-ids` — duplicate workflow ids across `workflow.json` and `tavall-workflow.json` manifests. Report only.
- `dup.test-bodies` — JUnit test methods with identical normalized bodies and duplicate `@Test` method names in one class (delete redundant tests). Report only.
- `dup.lint-inventory` — `tavall-lint-rules.json` itself: duplicate rule ids, identical titles, or two rules sharing one engine and scope. Report only.
- `dup.binary-assets` — byte-identical (SHA-256) binary asset files of at least 4 KiB at different paths. Report only.
- `dup.ignore-file-lines` — duplicate non-comment lines in `.gitignore`, `.dockerignore`, or `.npmignore`. Autofix drops repeats.
