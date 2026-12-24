# Tavall Lint — PROGRESSION

> **Canon:** Tavall Account Storage (`atlas.tavall.org` / Account Files) is the sole canonical home for Tavall documentation and the Atlas (owner 2026-12-22). Notion is retired history; `tavall-docs` on GitHub is the source mirror for docs tooling and CI.

**Document Type:** PROGRESSION · **Scope:** SYSTEM · **Lifecycle:** WORKING_DRAFT · **Status:** Implemented and verified on branch `working/tavall-lint-design-186`  
**Owner:** Tavall Architecture Governance / Tavall Docs  
**Work:** [Docs #186](https://github.com/TavallStudios/tavall-docs/issues/186) · **PR:** [Docs #187](https://github.com/TavallStudios/tavall-docs/pull/187)  
**Companion:** [TAVALL_LINT_TECHNICAL.md](TAVALL_LINT_TECHNICAL.md) · [tavall-lint-rules.json](tavall-lint-rules.json) · [tavall-lint-baseline.json](tavall-lint-baseline.json)

## Current State Summary

All rollout stages for Tavall Lint have been implemented on `working/tavall-lint-design-186` and verified across unit tests, strict/shadow gates, clean full and shallow repository snapshots, and a 10-repository live benchmark.

| Dimension | Verified State | Evidence |
| --- | --- | --- |
| Rule pack coverage | `189` binding-ready checks, `90` advisory (shadow) checks, `9` external evidence records, and `5` retired records (`293` total rule records, `279` executable). The inventory includes `130` individual mappings, `85` grouped positions and `2` unverified gaps (`55–56`). Policy status: `242` approved, `27` proposed, `11` conflict, `8` suspended, `5` retired. On 2026-12-08 five orchestration-governance rules were added (`ai.claude-budget-pacing-thresholds`, `ai.discovery-worker-context-caps`, `org.deepai-worker-runtime-mode-contract`, `ai.worker-checkin-cadence-contract`, `ai.worker-attribution-fields`) pinned to `AGENT_ARCHITECTURE.md` §9 items 14–18. On 2026-12-08 three Default Consumer Pattern rules were added (`java.consumer-no-static-managed-lookup`, `java.consumer-no-raw-registry-cache-access`, `java.consumer-no-persistence-bypass`) pinned to `DEPENDENCY_INJECTION_AND_ORCHESTRATION.md` "Default Consumer Pattern". Later on 2026-12-09 six gap-fill rules were added (`java.di-no-access-local-capture`, `java.concurrency-no-direct-thread-factory`, `java.package-no-vague-segments`, `java.util-class-no-platform-imports`, `java.no-hidden-side-effect-accessor`, `java.no-raw-string-keys`) pinned to the DI access, thread-ownership, package, utility, and anti-pattern chapters. | `docs/quality/tavall-lint-rules.json` validated by `test_10` |
| Wrapped third-party tools | All `8` third-party tools wrapped behind canonical `tavall-<tool>` wrappers (`tavall-oxlint`, `tavall-ast-grep`, `tavall-markdownlint`, `tavall-ruff`, `tavall-yamllint`, `tavall-shellcheck`, `tavall-jdeps`, `tavall-tree-sitter`) | `scripts/ci/tavall_lint/wrappers/`, `test_05`, `test_10` |
| Module & Code Architecture | Dedicated rules covering `MODULE_TYPES.md`, `MODULE_SEPARATION.md`, `THIRD_PARTY_TOOL_BOUNDARIES.md`, `DEPENDENCY_INJECTION_AND_ORCHESTRATION.md`, `BUILDERS.md`, `ROUTERS_AND_DELEGATION.md`, `REQUESTS_RESULTS_RESOLVERS_AND_FORMATTERS.md`, `UTILITIES.md`, `CLI_FRAMEWORK.md`, `METHODS.md`, `ENTITY_PERSISTENCE.md`, and `TESTING_AND_GIT.md` | `scripts/ci/tavall_lint/rules_module_code_arch.py`, `test_07` |
| Strict & shadow gates | Selectable `strict` (`0/1/2/64`) and `shadow` (`0/2/64`) modes with evidenced baseline ratchet (`3` debt entries in `tavall-lint-baseline.json`) | `scripts/ci/lint_shadow.py`, `test_08` |
| CLI & agent projections | `scripts/ci/tavall-lint` (installed at `~/.local/bin/tavall-lint`) with `check`, `preflight`, `rules`, `explain`, `inventory`, `--changed`, `--module`, `--category`, `--fix`, `--format json|text|sarif`, timing telemetry, and `wrappedTools` inventory | `scripts/ci/tavall-lint`, `test_08` |
| Notion authority rule | Rule `docs.notion-sole-authority-github-backup` is shadow with policy status `conflict`; owner canon 2026-12-22 makes Tavall Account Storage the sole documentation and Atlas canon and retires Notion (no pack rule registered for that canon yet) | `docs/quality/tavall-lint-rules.json`, `test_10` |
| ArchUnit posture | Permanently prohibited and enforced via `ci.architecture-test-suspension` | `scripts/ci/tavall_lint/rules_docs_git_ci.py`, `test_03` |
| Tavall CI integration posture | Tavall CI removed GitHub from the main loop in favor of the wrapped GitHub CLI (`tavall-gh` in `TavallStudios/tavall-cli`); live CI executes via `tavall-ci-service` / `ci-gate` / `java-gate` on active `tavall-cloud-agent` + durable shared Executors (`tavall-executor-shared-ci-2`, `tavall-executor-shared-ci-3`) following the `CI_CD.md` verification ladder (`tavall-ci#154`, `#94`). Retired legacy `/usr/local/bin/tavall-cloud-github-operation` and `tavall-cloud-github-bot.service` are intentionally inactive and prohibited by `ci.wrapped-gh-cli-no-legacy-github-operation`. | `tavall-ci/progression-20261204`, `tavall-ci#154`, `tavall-ci#94`, live systemd check |

## Rollout Stage Timeline

| Stage | Status | Summary | Evidence |
| --- | --- | --- | --- |
| 1. Authority & 10-pass intake reconciliation | `VERIFIED` | Reconciled all `217` ten-pass positions (`130` individual, `85` grouped, `2` unverified gaps `55–56`), owner chat/Graphiti directives, and Notion-sole-authority rule with pinned SHA-256 authority pointers. | `docs/quality/tavall-lint-rules.json` |
| 2. Modular AST & wrapped third-party tool engine | `VERIFIED` | Split engine into `scripts/ci/tavall_lint/` with all `8` third-party linters/parsers owned behind canonical `tavall-<tool>` wrappers in `scripts/ci/tavall_lint/wrappers/` (no raw `subprocess` third-party calls in rule modules). | `scripts/ci/tavall_lint/wrappers/`, `scripts/ci/tavall_lint/` |
| 3. Tavall Module & Deep Code Architecture pack | `VERIFIED` | Added `22` rules directly pinned to `MODULE_SEPARATION.md`, `MODULE_TYPES.md`, `THIRD_PARTY_TOOL_BOUNDARIES.md`, and delegated `code-architecture/*` chapters (`202` total executable checks). | `scripts/ci/tavall_lint/rules_module_code_arch.py` |
| 4. Strict gate & baseline debt ratchet | `VERIFIED` | Implemented `0/1/2/64` strict exit contract, `EXPIRED_BASELINE` and `STALE_BASELINE` enforcement, fail-closed shallow-clone detection, and evidenced baseline entries for legacy `.tavallai/tavallai.json` and legacy raw-`gh` `scripts/ops/apply_issue_types.py:80`. | `docs/quality/tavall-lint-baseline.json` |
| 5. Redundancy cleanup in `tavall-docs` | `VERIFIED` | Removed redundant `scripts/ci/test_verify_docs.py` (138 lines) and `scripts/ci/test_commit_format.py` (187 lines), plus duplicate `verify_docs.py` runs in `scripts/ci/verify`. | Commit `aa8eeeb` |
| 6. Multi-repo benchmark & CLI/SARIF/autofix | `VERIFIED` | Benchmarked 10 live Tavall repositories (`p50 = 5127.6 ms`, `p95 = 28913.2 ms`), shipped `scripts/ci/tavall-lint` wrapper, `preflight`, `--changed`, `--module`, `--category`, `--fix`, SARIF 2.1.0, text output, and per-rule `durationMs` telemetry. | Benchmark table below, `scripts/ci/tavall-lint` |

## 10-Repository Live Benchmark (Wrapped Linters + Full Rule Pack)

Executed on 2026-12-06 via `tavall-lint check --mode strict --target <repo_root>` against live checkouts on this host.

- **Sample size:** `n = 10` repositories
- **Latency summary:** `min = 2054.5 ms`, `p50 = 5127.6 ms`, `p95 = 28913.2 ms`, `max = 28913.2 ms`
- **Completeness:** `9/10` repositories returned `0 INCOMPLETE`; `tavall-cloud` returned `1 INCOMPLETE` (`git.commit-range-format`) because its local `repo_root` is a shallow checkout, confirming fail-closed range enforcement.

| Repository | Revision | Status | Wall (ms) | PASS | DEBT | NA | FINDINGS | INCOMPLETE | Slowest Rule |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `tavall-docs` | `f51d25bd6b50` | `PASS_WITH_DEBT` | `4652.2` | `62` | `1` | `115` | `0` | `0` | `docs.markdownlint-hygiene` (`2496.6 ms`) |
| `tavall-cloud-networking` | `186e89c090b6` | `FINDINGS` | `2743.7` | `102` | `0` | `76` | `1` | `0` | `docs.markdownlint-hygiene` (`609.3 ms`) |
| `tavall-filesystem` | `39324794ba8f` | `FINDINGS` | `5991.0` | `101` | `0` | `73` | `5` | `0` | `java.jdeps-boundary-audit` (`3955.5 ms`) |
| `tavall-eventbus` | `d70ea36251ec` | `FINDINGS` | `2054.5` | `96` | `0` | `77` | `6` | `0` | `java.jdeps-boundary-audit` (`480.7 ms`) |
| `tavall-di` | `d16c1de2c205` | `FINDINGS` | `3417.4` | `95` | `0` | `74` | `10` | `0` | `docs.markdownlint-hygiene` (`723.5 ms`) |
| `tavall-cli` | `6164e1b42a6f` | `FINDINGS` | `3599.2` | `100` | `0` | `73` | `6` | `0` | `java.jdeps-boundary-audit` (`1656.0 ms`) |
| `tavall-content` | `8b836cdddfb6` | `FINDINGS` | `5603.0` | `116` | `0` | `51` | `12` | `0` | `docs.markdownlint-hygiene` (`754.7 ms`) |
| `tavall-ci` | `2c3bce44f6c1` | `FINDINGS` | `8832.4` | `106` | `0` | `56` | `17` | `0` | `docs.markdownlint-hygiene` (`1211.4 ms`) |
| `tavall-cloud` | `6aa2ba99337a` | `INCOMPLETE` | `28913.2` | `107` | `0` | `45` | `26` | `1` | `shell.shellcheck-lint` (`10427.6 ms`) |
| `tavall-web` | `add383c58ff6` | `FINDINGS` | `24697.4` | `107` | `0` | `34` | `38` | `0` | `java.jdeps-boundary-audit` (`3867.8 ms`) |

## Redundant Test Cleanup & Follow-On Pruning Targets

- **Completed in `tavall-docs` (PR #187):** deleted `scripts/ci/test_verify_docs.py` (138 lines) and `scripts/ci/test_commit_format.py` (187 lines), consolidated into `scripts/ci/test_lint_shadow.py` (`10` behavioral test methods), and removed duplicate `verify_docs.py` execution in `scripts/ci/verify`.
- **Identified follow-on pruning candidates (per-repo PRs under CI #144, not mutated from PR #187):**
  - `tavall-content`: `VideoModuleBoundaryTest.java` (118 lines)
  - `tavall-cloud`: `CloudRedisOnlyArchitectureTest.java`, `CloudExecutorModuleBoundaryTest.java`, `CloudServiceRootArchitectureTest.java`, `CloudArchitectureNamingConventionTest.java`, `TavallArchitectureContractsTest.java`, `TavallArchitectureContractsCloudTest.java`
  - `tavall-eventbus`: `EventArchitectureTest.java`
  - `tavall-di`: `DependencyArchitecturePolicyTest.java`
  - `tavall-hytale-resource-game`: 6 `*DependencyPolicyTest.java` suites

## Duplication Family (dup.*)

Owner direction 2026-12-09: check for and clear up duplications of every kind (Docs #199). Fourteen `dup.*` rules land in `scripts/ci/tavall_lint/rules_duplication.py`, registered in `tavall-lint-rules.json` pinned to `TAVALL_LINT_TECHNICAL.md` §Duplication family (dup.*):

- `dup.code-clone-blocks` — normalized Java/JS/TS/Python clone blocks ≥80 tokens or ≥12 lines; report only.
- `dup.java-type-name-across-modules` — same top-level type name in ≥2 Gradle modules; report only.
- `dup.http-route-mapping` — same HTTP method + literal path mapped twice; report only.
- `dup.config-keys` — duplicate `.properties`/JSON/TOML keys; autofix `.properties` keep-last only.
- `dup.gradle-dependency-and-include` — duplicate Gradle dependency lines and `include(...)` entries; autofix removes exact duplicates.
- `dup.ci-source-pins` — duplicate repository pins in `.tavallci/ci.yaml`; autofix only byte-identical lines.
- `dup.java-imports` — duplicate Java import lines; autofix removes repeats.
- `dup.doc-headings-and-paragraphs` — duplicate same-level headings in one doc; identical ≥200-char paragraphs across `docs/`; report only.
- `dup.plugin-skill-agent-ids` — duplicate `SKILL.md` names and agent ids (`registry.yaml`, `AGENT.md`); report only.
- `dup.workflow-manifest-ids` — duplicate ids in workflow manifests; report only.
- `dup.test-bodies` — identical normalized JUnit bodies and duplicate `@Test` names; report only.
- `dup.lint-inventory` — duplicate ids/titles/engine+scope in `tavall-lint-rules.json`; report only.
- `dup.binary-assets` — byte-identical (SHA-256) assets ≥4 KiB at different paths; report only.
- `dup.ignore-file-lines` — duplicate ignore-file lines; autofix drops repeats.

Every finding names the canonical location to keep (first by path order; last-wins for `.properties`) and the duplicates to remove. Rule counts move to `182` binding-ready and `46` advisory (`240` records, `228` executable); the two heuristic rules (`dup.code-clone-blocks`, `dup.doc-headings-and-paragraphs`) land as shadow/proposed until their thresholds are proven on legacy corpora.

## Open Gaps & Follow-On Alignment

- **Adoption:** The local benchmark shows candidate behavior. Per-repository rollout requires source-matched CI evidence and proof that any replaced test assertions still run at their original entry points.

- **JDT/TIDI incremental diagnostics lane (`tavall-ci#94`):** follow-on work in `tavall-ci` extends the persistent Eclipse JDT LS / TIDI `DependencyAccessSourceLowerer` lane to emit the same typed Tavall Lint report without creating a second Java parser service.
- **Unverified inventory positions `55–56`:** original transcript entries for positions `55–56` are absent from local authority bundles and remain explicitly tracked as `unverified-gap` without invented rules.
- **Legacy raw `gh` debt in `tavall-docs`:** `scripts/ops/apply_issue_types.py:80` is baselined under `THIRD_PARTY_TOOL_BOUNDARIES.md §Migration Rule` (`reviewBy: 2027-01-31`) until migrated to `tavall-gh` (`tavall-ci#132`).
- **Notion sync:** mirror `TAVALL_LINT_PROGRESSION.md` and updated `TAVALL_LINT_TECHNICAL.md` into Notion (sole authored authority) after PR #187 review.

## DOC TODO:

- [ ] Mirror `TAVALL_LINT_PROGRESSION.md` and updated `TAVALL_LINT_TECHNICAL.md` into Notion (canonical authority).
- [ ] Connect `tavall-ci#94` JDT/TIDI incremental diagnostics lane to the unified Tavall Lint report contract.
- [ ] Open per-repo follow-on PRs under CI #144 to prune the redundant Java architecture test suites listed above and migrate `scripts/ops/apply_issue_types.py` to `tavall-gh` under CI #132.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `BACKUP_DRAFT` | `TavallStudios/tavall-docs/docs/quality/TAVALL_LINT_PROGRESSION.md` | 2026-12-06 | Branch `working/tavall-lint-design-186` (Docs #186 / PR #187) |
| Notion | `PENDING_SYNC` | Pending canonical Notion page creation under Tavall Lint | 2026-12-06 | Notion is sole authored authority; GitHub copy is backup |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-06 | GitHub | `CREATED` | `docs/quality/TAVALL_LINT_PROGRESSION.md` | None | Docs #186 / PR #187 | Recorded 180-rule engine, CLI wrapper, 10-repo benchmark, and redundancy removals |
| 2026-12-06 | GitHub | `UPDATED` | `docs/quality/TAVALL_LINT_PROGRESSION.md` | Same path | Docs #186 / PR #187 | Corrected Tavall CI architecture (wrapped `tavall-gh`, active `tavall-cloud-agent` + shared Executors, `ci-gate`/`java-gate` ladder), added `202` rules with Module & Code Architecture pack, and wrapped all `8` third-party tools behind `tavall-<tool>` wrappers |
| 2026-12-08 | GitHub | `UPDATED` | `docs/quality/TAVALL_LINT_PROGRESSION.md`, `docs/quality/AGENT_ARCHITECTURE.md`, `docs/quality/tavall-lint-rules.json` | Same paths | `working/lint-rules-20261208` | Added five binding-ready orchestration-governance rules (#198–#204 directives) and codified AGENT_ARCHITECTURE §9 items 14–18; refreshed authority pins |
| 2026-12-09 | GitHub | `UPDATED` | `docs/quality/TAVALL_LINT_DESIGN.md`, `docs/quality/TAVALL_LINT_TECHNICAL.md`, `docs/quality/TAVALL_LINT_PROGRESSION.md` | Same paths | Docs #199 | Added the `dup.*` duplication family section; engine, rule registration, and tests land with the family implementation |
| 2026-12-09 | GitHub | `UPDATED` | `docs/quality/TAVALL_LINT_PROGRESSION.md` | Same path | Docs #199 | Corrected dup counts: 12 exact rules binding-ready/approved, 2 heuristic rules shadow/proposed (`182`/`46`, `240` records, `228` executable) |

</details>
