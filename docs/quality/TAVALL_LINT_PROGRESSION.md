# Tavall Lint — PROGRESSION

> **BACKUP / NOT AUTHORITATIVE.** Notion is the sole authored documentation authority; `tavall-docs` on GitHub is a versioned backup only.

**Document Type:** PROGRESSION · **Scope:** SYSTEM · **Lifecycle:** WORKING_DRAFT · **Status:** Implemented and verified on branch `working/tavall-lint-design-186`; hosted Tavall CI execution blocked by missing runner JAR  
**Owner:** Tavall Architecture Governance / Tavall Docs  
**Work:** [Docs #186](https://github.com/TavallStudios/tavall-docs/issues/186) · **PR:** [Docs #187](https://github.com/TavallStudios/tavall-docs/pull/187)  
**Companion:** [TAVALL_LINT_TECHNICAL.md](TAVALL_LINT_TECHNICAL.md) · [tavall-lint-rules.json](tavall-lint-rules.json) · [tavall-lint-baseline.json](tavall-lint-baseline.json)

## Current State Summary

All rollout stages for Tavall Lint have been implemented on `working/tavall-lint-design-186` and verified locally across unit tests, strict/shadow gates, clean full and shallow repository snapshots, and a 10-repository live benchmark.

| Dimension | Verified State | Evidence |
| --- | --- | --- |
| Rule pack coverage | `180` unique `binding-ready` rules (`129/129` individual categories, `85` grouped Passes 1–4, `2` unverified gaps `55–56`, `0` deferred) | `docs/quality/tavall-lint-rules.json` validated by `test_10` |
| Factory linters wired | `7` real binaries (`oxlint 1.96.0`, `ast-grep 0.51.3`, `markdownlint-cli2 0.24.2`, `ruff 0.17.6`, `yamllint 1.38.0`, `shellcheck 0.11.0`, `jdeps 25.0.5.1`) + Tree-sitter Java/HTML AST | `scripts/ci/tavall_lint/rules_factory_tools.py`, `test_05` |
| Strict & shadow gates | Selectable `strict` (`0/1/2/64`) and `shadow` (`0/2/64`) modes with evidenced baseline ratchet (`tavall-lint-baseline.json`) | `scripts/ci/lint_shadow.py`, `test_08` |
| CLI & agent projections | `scripts/ci/tavall-lint` (installed at `~/.local/bin/tavall-lint`) with `check`, `preflight`, `rules`, `explain`, `inventory`, `--changed`, `--module`, `--category`, `--fix`, `--format json|text|sarif`, timing telemetry | `scripts/ci/tavall-lint`, `test_08` |
| Notion authority rule | Live rule `docs.notion-sole-authority-github-backup` enforcing Notion sole authority and GitHub backup-only posture | `scripts/ci/tavall_lint/rules_subbullets_pack2.py`, `test_07` |
| ArchUnit posture | Permanently prohibited and enforced via `ci.arch-tests-suspended` | `scripts/ci/tavall_lint/rules_docs_git_ci.py`, `test_03` |
| Local verification (`tavall-docs`) | `PASS_WITH_DEBT` (`62 PASS`, `1 DEBT`, `115 NOT_APPLICABLE`, `0 FINDINGS`, `0 INCOMPLETE`); `10/10` unit tests passing | `bash scripts/ci/verify all` |
| Hosted Tavall CI | `BLOCKED` on host infrastructure: `/opt/tavall-cloud-github-operation/tavall-cloud-github-runner-all.jar` is missing and `tavall-cloud-control` / `tavall-ci` services are inactive | Host service check (2026-12-06) |

## Rollout Stage Timeline

| Stage | Status | Summary | Evidence |
| --- | --- | --- | --- |
| 1. Authority & 10-pass intake reconciliation | `VERIFIED` | Reconciled all `216` ten-pass positions (`129` individual, `85` grouped, `2` unverified gaps `55–56`), owner chat/Graphiti directives, and Notion-sole-authority rule with pinned SHA-256 authority pointers. | `docs/quality/tavall-lint-rules.json` |
| 2. Modular AST & factory-tool engine | `VERIFIED` | Split engine into `scripts/ci/tavall_lint/` (`ast_helpers.py`, `rules_docs_git_ci.py`, `rules_java_ast.py`, `rules_web_db_sec_ops.py`, `rules_org_ai_chat.py`, `rules_factory_tools.py`, `rules_extended_coverage.py`, `rules_subbullets.py`, `rules_subbullets_pack2.py`). | Commits `1851c2d`, `f51d25b`, and current HEAD |
| 3. Strict gate & baseline debt ratchet | `VERIFIED` | Implemented `0/1/2/64` strict exit contract, `EXPIRED_BASELINE` and `STALE_BASELINE` enforcement, fail-closed shallow-clone detection, and legacy `.tavallai/tavallai.json` debt entry (`reviewBy: 2027-01-31`). | Commit `297c3de`, `docs/quality/tavall-lint-baseline.json` |
| 4. Redundancy cleanup in `tavall-docs` | `VERIFIED` | Removed redundant `scripts/ci/test_verify_docs.py` (138 lines) and `scripts/ci/test_commit_format.py` (187 lines), plus duplicate `verify_docs.py` runs in `scripts/ci/verify`. | Commit `aa8eeeb` |
| 5. Multi-repo 10-repo live benchmark | `VERIFIED` | Executed all 180 rules + 7 factory linters against 10 real Tavall repositories (`p50 = 5127.6 ms`, `p95 = 28913.2 ms`; `9/10` with `0 INCOMPLETE`, `1/10` authentic shallow-clone `INCOMPLETE`). | Benchmark table below |
| 6. CLI & agent preflight/autofix/SARIF | `VERIFIED` | Added `--changed`, `--module`, `--category`, `--fix` (safe deterministic CRLF→LF and Ruff `F401`), `--format json|text|sarif` (SARIF 2.1.0), `preflight`, per-rule `durationMs`, and `scripts/ci/tavall-lint` wrapper. | `scripts/ci/lint_shadow.py`, `scripts/ci/tavall-lint` |

## 10-Repository Live Benchmark (180 Rules + 7 Factory Linters)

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

## Blockers and Open Gaps

- **Hosted Tavall CI runner unavailable:** `/usr/local/bin/tavall-cloud-github-operation` fails with `Unable to access jarfile /opt/tavall-cloud-github-operation/tavall-cloud-github-runner-all.jar`, and `tavall-cloud-control` / `tavall-ci` systemd units are inactive. Local exact-source snapshots (`scripts/ci/run --expected-head <HEAD> --profile all`) serve as the verified local substitute until hosted CI is restored.
- **Unverified inventory positions `55–56`:** original transcript entries for positions `55–56` are absent from all local authority bundles and remain explicitly tracked as `unverified-gap` without invented rules.
- **Notion sync:** mirror this progression record to Notion as sole authored authority once PR #187 is reviewed and merged.

## DOC TODO:

- [ ] Restore hosted Tavall CI runner JAR and verify hosted `scripts/ci/verify all` execution on PR #187.
- [ ] Mirror `TAVALL_LINT_PROGRESSION.md` and updated `TAVALL_LINT_TECHNICAL.md` into Notion (canonical authority).
- [ ] Open per-repo follow-on PRs under CI #144 to prune the redundant Java architecture test suites listed above.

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
| 2026-12-06 | GitHub | `CREATED` | `docs/quality/TAVALL_LINT_PROGRESSION.md` | None | Docs #186 / PR #187 | Recorded 180-rule engine, 7 factory linters, CLI wrapper, 10-repo benchmark, redundancy removals, and hosted CI blocker |

</details>
