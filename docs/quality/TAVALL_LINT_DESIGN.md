# Tavall Lint — DESIGN

> **BACKUP / NOT AUTHORITATIVE.** [Tavall Lint — DESIGN](https://app.notion.com/p/42d38458ddfd8108b5ffe16d94f9ab9b) is canonical.

**Document Type:** DESIGN · **Scope:** SYSTEM · **Lifecycle:** FINAL_DRAFT · **Status:** Designing (founder-directed intake, implementation not verified)  
**Owner:** Tavall architecture governance / Tavall Docs; implementation ownership to reconcile against existing architecture-check workflow and test-suite tooling.  
**Parent:** [Tavall Architecture Governance — Documentation & Executable Enforcement](https://app.notion.com/p/3d838458ddfd81f392b7f4bdc6af8236) · **Work:** [Docs #186](https://github.com/TavallStudios/tavall-docs/issues/186) · **Factory:** [Accelerate Tavall engineering with one artifact-first CI and continuous verification standard](https://app.notion.com/p/42638458ddfd8112bec3c943196a9b34)  
**GitHub draft:** [TAVALL_LINT_DESIGN.md](https://github.com/TavallStudios/tavall-docs/blob/working/tavall-lint-design-186/docs/quality/TAVALL_LINT_DESIGN.md)

## About

Make engineering policy executable at every development surface, without making agents memorize the documentation corpus. Tavall owns rule identity and enforcement semantics; existing analyzers perform analysis.

## Scope & ownership

- Owns: canonical rule projection, applicability, analysis coordination, typed findings and remediation, debt ratchet and verification evidence contract.
- Does not own: policy content (Tavall Docs), TIDI lowering (TIDI), compilation/artifacts/CI evidence (Tavall CI), runtime admission and deployment (domain/Cloud), agent orchestration (Tavall AI), execution (Workflows/Executor).
- Reuse existing architecture-check workflow, validators and CLI; no second CI, rule registry or mandatory server. Module placement is open pending source inspection; no new runtime implied.

## Design contract

- Resolve rules from current canonical owner docs and accepted decisions. Stable IDs; source revision/section, scope, severity, lifecycle, exception, enforcement surface.
- Deduplicate the ten-pass inventory (214 populated categories, numbered through 216; not 214 independent rules). Recover exact individual requirements and provenance; do not treat every extracted proposal as binding.
- Deterministic analysis is inference-free. JDT AST/bindings first for Java, ast-grep for cross-language structural patterns, Oxlint for JS/TS, existing native validators for docs/Git/manifests. Error Prone/Semgrep only complementary when justified. AI semantic review advisory; not an override.
- One typed request/result and finding format across local CLI, MCP, Workflows, IDE/harness and CI. CLI is a projection, not mandatory IPC.
- Preflight applicable docs; analyze edits incrementally; validate changed modules/dependencies/docs; precommit deterministic checks; exact-head CI receipt; domain-owned runtime gates before deploy.
- Severity: CRITICAL blocks the affected authorized operation; ERROR blocks new accepted deterministic violations after activation; WARNING/INFO advisory; REVIEW requires contextual review; DEBT is a disposition, not a severity. Unknown/unresolved analysis must not become PASS.
- Baseline existing migration debt by rule/scope/fingerprint; no new violations or silent suppression; expired or stale exceptions are explicit. Fix only safe deterministic edits; no architecture rewrite by autofix.
- Preserve the existing suspension of organization-wide architecture-test tasks, gates and ArchUnit tools until canonical Docs explicitly authorizes replacement. Shadow evaluation first; accepted/proven rules only become blocking.

## Consumer shape (proposed, not implemented)

<code>tavall lint --changed</code>, <code>--module</code>, <code>--category</code>, <code>--fix</code>, <code>tavall lint explain <rule-id></code>, <code>tavall lint rules</code>. Reconcile existing <code>tavall ca</code> as a compatible projection; no duplicate engine. MCP resolves the same typed capability and exact rule sections.

## Composition & interaction

![Tavall Lint — One policy, every surface](diagrams/tavall-lint-enforcement.svg)

[Editable SVG source](https://github.com/TavallStudios/tavall-docs/blob/working/tavall-lint-design-186/docs/quality/diagrams/tavall-lint-enforcement.svg)

Canonical Docs → versioned Rule Registry → Tavall Lint → deterministic adapters → typed findings → CLI/MCP/Workflows, editor/harness and CI. Optional AI review and supplemental scanners contribute qualified findings. Stages are scoped by risk and impact; deploy admission remains a separate owning gate.

## Data & state boundaries

- Policy registry is a versioned projection, not competing prose authority. Persist accepted source identity and rule pack digest.
- Cache AST/project model/findings locally using semantic inputs; invalidate on relevant source, dependency, lowered source, policy or engine changes. CI owns durable exact-head receipts.
- Local-first Tavall Artifact Store and GitHub Releases synchronization follow versioning policy; no Maven/GitHub Packages authority. Cryptographic policy and PQ migration belong to their owners, not newly invented algorithms in lint.

## Integrations & acceptance

- [Existing workflow](https://github.com/TavallStudios/workflow-java-architecture-check); [CI #94](https://github.com/TavallStudios/tavall-ci/issues/94) (JDT/TIDI); [CI #154](https://github.com/TavallStudios/tavall-ci/issues/154) (gate); [CLI #20](https://github.com/TavallStudios/tavall-cli/issues/20); [AI #241](https://github.com/TavallStudios/tavall-ai/issues/241).
- Prove positive/negative fixtures, correct authored-source mapping, unresolved binding handling, scoped invalidation, debt ratchet, identical local/CI findings and no inference cost. Measure edit-to-diagnostic latency and coverage. Preserve behavioral/security verification.
- Verify chart rendering at native and embedded widths; canonical editable SVG is the source, same-source preview only.

## Decisions & open questions

Founder direction: organization-wide enforceable policy; local-first artifacts, no Maven/GitHub Packages, PQ migration, glanceable typed docs. Proposed technical choices: adapter selection, CLI names, severity details, warm latency targets and module placement. Reconcile conflicts (old SSO, taxonomy, merge gates, Skills terminology, preview, stale workers) before activation.

## Documentation

- Technical: [TAVALL_LINT_TECHNICAL.md](https://github.com/TavallStudios/tavall-docs/blob/working/tavall-lint-design-186/docs/quality/TAVALL_LINT_TECHNICAL.md).
- [CODE_ARCHITECTURE.md](https://github.com/TavallStudios/tavall-docs/blob/main/docs/quality/CODE_ARCHITECTURE.md), [CI_CD.md](https://github.com/TavallStudios/tavall-docs/blob/main/docs/quality/CI_CD.md), [DOCUMENTATION_STANDARDS.md](https://github.com/TavallStudios/tavall-docs/blob/main/docs/quality/DOCUMENTATION_STANDARDS.md), [DIAGRAM_STANDARDS.md](https://github.com/TavallStudios/tavall-docs/blob/main/docs/quality/DIAGRAM_STANDARDS.md).
- GENERAL: parent architecture-governance record; no new competing GENERAL. PROGRESSION: create/update at first verified implementation evidence; not yet created. DEPLOYMENT: not applicable to local library/CLI design.

## Duplication family (dup.*)

Owner direction 2026-12-09: check for and clear up duplications of every kind. Tavall Lint gains a `dup.*` rule family covering code clones, cross-module type names, HTTP route mappings, configuration keys, Gradle declarations, CI source pins, Java imports, documentation headings and paragraphs, plugin skill and agent ids, workflow manifest ids, redundant test bodies, the lint inventory itself, byte-identical binary assets, and ignore-file lines. Each finding names the canonical location to keep (first by path order) and the duplicates to remove. Deterministic mechanical duplicates (properties keys, Gradle lines, CI pins, Java imports, ignore lines) have safe `--fix` behavior; heuristic clone and document matches report only. Existing narrow rules (`docs.readme-duplicate-index`, `config.yamllint-syntax` duplicate YAML keys, `workflow.no-duplicate-mcp-endpoints`, `java.no-redundant-constant-aliases`, `java.extensible-enum-contract`, `module.web-frontend-consolidation-boundary`) remain the authority for their scopes and are not re-implemented by `dup.*`.

## Final rules summary

One policy. One typed analysis capability. Many projections. Deterministic checks first. No new debt. Exact evidence. No activation of suspended or unaccepted rules.

## DOC TODO

- [ ] Complete source-linked rule registry and reconcile conflicting authorities.
- [ ] Confirm implementation owner and actual APIs; verify shadow run and approved activation.
- [ ] Verify SVG/preview native and embedded rendering; maintain substantive GitHub/Notion parity.

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | DRAFT_BRANCH | `docs/quality/TAVALL_LINT_DESIGN.md` | 2026-12-05 | Docs #186; draft branch |
| Notion | DRAFT_TWIN | [Tavall Lint — DESIGN](https://app.notion.com/p/42d38458ddfd8108b5ffe16d94f9ab9b) | 2026-12-05 | Created from same contract; render and parity readback pending |

### Update History

| Timestamp | Surface | Event | Evidence |
| --- | --- | --- | --- |
| 2026-12-05 | GitHub + Notion | CREATED | Founder-directed design intake, Docs #186; no implementation or gate activation |

</details>
