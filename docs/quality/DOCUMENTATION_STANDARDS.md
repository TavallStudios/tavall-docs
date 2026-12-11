# Tavall Documentation Standards

> **Status:** Active  
> **Applies to:** Tavall system, architecture, command, message, format, progression, deployment, repository README, operational, and quality documentation  
> **Purpose:** Keep each document's authority clear and prevent planned behavior, implementation status, deployment state, and final contracts from collapsing into one contradictory pile.

## 1. Core Rules

Documentation is part of the engineering contract.

- Every document must state what it owns and what it must not define.
- One subject must have one canonical source of truth.
- For authored **technical SVG diagrams**, use [Tavall Technical Diagram Standards](DIAGRAM_STANDARDS.md): Agent WebMCP visual language by default, verified editable source and consistent Notion/GitHub output. System facts and document-surface ownership remain with their existing authorities.
- Final documents define accepted behavior; progression documents report audited implementation status.
- Draft documents may propose behavior but must not claim that the behavior is implemented or approved.
- Code, schemas, tests, issues, and pull requests provide implementation evidence. A confident paragraph does not.
- Extend an existing owning document before creating a parallel document for the same rules.
- **Founder default-intake directive, 2026-11-04:** material Tavall ideas from discussion are approved to be captured in their current owner document types and queued as appropriately typed implementation/research candidates unless expressly rejected, revoked or superseded. This is no longer a fresh approval request for each *documentation/task-intake* handoff. Record design maturity, source, dependencies and authorization separately; do not claim production readiness, approved spending, licensed content, legal terms or settled revenue. Existing accepted docs and broad issue families should be updated before opening duplicate pages or tasks.
- **Discussion-to-document intake:** when a conversation changes an accepted Tavall contract, reconcile its actual source, decision state, implementation state and owner against CURRENT documentation; update all affected **existing** GENERAL/PRODUCT/DESIGN/TECHNICAL/PROGRESSION/MARKETING/OPERATIONS types and Notion ↔ GitHub twins as applicable. A conversation is source provenance, not a replacement document or automatic feature request.
- **No backfill dump pages:** do not create standalone Notion recap/backfill pages to compensate for unsynchronized canonical docs. If a topic has an existing owner, extend that owner in place. Proposals, rejected/superseded ideas, unapproved experiments, confirmed requirements and shipped features must have distinguishable status and dated rationale.
- **Tasks vs documentation:** approved implementation acceptance lives in owner GitHub Issues and Tavall QA typed tasks according to [Work Graph](WORK_TRACKING.md). DESIGN specifies behavior, TECHNICAL specifies constraints, PROGRESSION cites what was actually built/tested/deployed. Notion and Linear planning do not substitute for QA state. A chat output never counts as source validation or authorization.
- **Launch/economics:** commercial promises and monetization priorities go to existing PRODUCT/MARKETING and portfolio records, implementation gates to owner issues, observable release evidence to PROGRESSION/DEPLOYMENT, and settled financial evidence to actual financial/commerce owners. Measure public/paid outcomes separately. Do not invent revenue, paid customers, product readiness or production access.
- **Agent responsibility:** the existing Tavall AI primary supervisor may propose reconciliation work and delegate docs upkeep, but GitHub Bot/QA/CI/Cloud retain their own authorization and receipt contracts; no parallel task ledger or new infrastructure justified merely by a conversation.
- Split a supporting document only when the main owning document would become materially harder to read.
- The main system document must summarize and link any delegated command, permission, format, message, schema, or integration document.
- Human-facing times in maintained documentation use a **12-hour clock in Pacific Time**, with `AM`/`PM` and `PST` or `PDT` as actually applicable. Do not use 24-hour clock, raw UTC, or bare numeric offsets for ordinary prose/tables unless quoting an external or machine-owned timestamp. When an external machine timestamp matters, preserve it as evidence and also give the reader the Pacific-time equivalent.

### Delegated Architecture Documentation

When one architecture document delegates a topic to a specialized chapter:

- put the routing/index information **before** enough topic detail exists for a reader to reasonably stop;
- the root/owning document defines shared invariants, precedence, and routing;
- the delegated chapter owns detailed mechanics, examples, exceptions, and topic-specific review criteria;
- the root may summarize a delegated rule, but it must not become a competing mini-chapter that can drift independently;
- readers and agents must read every delegated chapter relevant to the code being changed; a root summary is not a substitute;
- multi-boundary work may require several delegated chapters;
- delegated chapters link back to the root and state their specialization scope;
- a direct contradiction between root and delegated guidance is a documentation defect and must not be silently resolved by choosing the more convenient paragraph.

Until a discovered contradiction is reconciled, the owning/root invariant controls unless a narrower repository/module authority explicitly and validly strengthens it.

##### Why

Early routing preserves context budget for the document that actually owns the detail. Keeping examples and mechanics in one specialized owner also reduces duplicate policy that can drift into contradictory instructions.

Architecture and pattern documentation must explain both **what** the rule is and **why** the rule exists. A rule without its ownership, lifecycle, testing, failure-mode, or maintainability rationale is easy to copy mechanically and easy to misuse.

For architecture pattern sections, use a concise `##### Why` subsection after a major rule or bad/good example when the rationale is not already obvious from the surrounding text. The rationale should explain the architectural consequence, not merely restate the rule. Production code references remain inline with the rule they support and link back to the source class rather than being collected into a separate evidence catalog.

Documentation should reduce ambiguity. Producing three files that disagree with each other is merely distributed ambiguity with better filenames.

### Repository Instruction Authority (AGENT.md / AGENTS.md Policy)

A TavallStudios Git repository must not hand-maintain `AGENT.md` or `AGENTS.md` unless explicitly allowlisted because a required external tool mandates that tracked path. Actual Tavall agent definitions under explicit agent-definition directories (e.g., `plugins/tavall-ai/agents/<agent>/agent.md` or `/srv/dev-storage/.ai/plugins/Tavall/agents/`) are exempt.

Authored engineering guidance, architecture rules, workflow instructions, and contribution requirements belong in normal repository documentation (`CONTRIBUTING.md`, `README.md`, `docs/architecture/**`, etc.) and the canonical organization authority in `TavallStudios/tavall-docs`.

### Repository and Module README Policy

Repository and module READMEs are **orientation and routing surfaces**, not competing design, architecture, progression, deployment, Git-workflow, or engineering-policy documents.

Canonical README policy and templates live in:

- [README_STANDARDS.md](README_STANDARDS.md);
- [PRIVATE_REPOSITORY_README_TEMPLATE.md](PRIVATE_REPOSITORY_README_TEMPLATE.md);
- [PUBLIC_REPOSITORY_README_TEMPLATE.md](PUBLIC_REPOSITORY_README_TEMPLATE.md);
- [MODULE_README_TEMPLATE.md](MODULE_README_TEMPLATE.md).

Every real source/build module with an independent responsibility boundary has its own README. Module repository-structure graphs visibly mark the current module in **bold** with `← This Module`. Private repository READMEs optimize for getting work done; public repository READMEs optimize for external understanding, adoption, proof, and contribution.

A README `Documentation` section routes to the real owning documents. Do not create a second `Documentation Index` section or duplicate the content of those documents. A deployable README shows only basic current deployment orientation and links the owning Deployment document for the complete current/historical record.

### Canonical Implementation and Tool Authority

When shared documentation describes an existing Tavall library, framework, runtime, or Java tool, the canonical owning repository is the source of truth for that tool's API shape, inheritance model, lifecycle semantics, supported low-level surfaces, and naming vocabulary.

Before adding or materially changing architecture guidance for an existing Tavall tool:

1. inspect the canonical repository at its current accepted revision;
2. read its owning interfaces, implementation classes, tests, `CONTRIBUTING.md`, `README.md`, and system documentation where present;
3. identify which behavior is intended for ordinary application consumers versus framework/tool implementation;
4. preserve intentional library contracts and terminology in shared docs;
5. treat a desired redesign as a separate upstream proposal or migration, not as documentation cleanup.

Shared docs may classify **when** a Tavall tool should be used and may impose cross-project consumer rules, but they must not silently redesign the tool itself.

Examples of prohibited documentation drift include:

- replacing intentional collection inheritance with composition because composition is generically fashionable;
- declaring an inherited API forbidden when the canonical tool intentionally supports it for framework or advanced use;
- inventing a new abstraction or naming layer for behavior already represented by the canonical tool;
- documenting a remembered or proposed API as if it were the current checked-in contract;
- using one downstream consumer's wrapper as the source of truth for the shared tool.

##### Why

Shared architecture exists to make Tavall's real systems coherent. If documentation can redefine a canonical tool without inspecting that tool first, it stops being governance and becomes a parallel implementation written in Markdown.

## 2. Shared Quality Policy vs Repository/System Specialization

Cross-project engineering policy belongs under `docs/quality`, including:

- [CODE_ARCHITECTURE.md](CODE_ARCHITECTURE.md)
- [GIT_WORKFLOW.md](GIT_WORKFLOW.md)
- this document
- the detailed chapters under `docs/quality/code-architecture/`

[PRODUCT_DESIGN_STANDARDS.md](PRODUCT_DESIGN_STANDARDS.md) is the cross-product authority for free-first product access, capacity-based admission, adjacent monetization, common UX principles, and routing to specialized visual design systems. Product-specific PRODUCT/USER EXPERIENCE/DESIGN documents specialize the policy without duplicating it. It is explicitly dual-surface (GitHub ↔ Notion).

Shared quality documents define Tavall defaults. Repository- or module-specific documents may **strengthen or specialize** those defaults when a narrower runtime/product boundary requires it, but they must not silently weaken or contradict shared policy.

Project Novus and other production systems may appear as examples inside shared quality documents. An example does not narrow the policy scope.

##### Why

A shared quality repository cannot simultaneously claim cross-project authority and label its binding rules as one product's private architecture. Explicit precedence prevents copied examples from becoming accidental scope restrictions and gives agents one place to resolve conflicts.

## 3. System Document Lifecycle and Naming

The filename patterns in this section apply to **product/system design documents**, not shared quality chapters such as `CLASSES.md`, `BUILDERS.md`, or `GIT_WORKFLOW.md`.

System documents use uppercase descriptive filenames with the system name first.

| State | File Name Pattern | Authority |
| --- | --- | --- |
| Working design | `SOME_SYSTEM_FINAL_DRAFT.md` | Proposed behavior still open to material design changes. |
| Complete candidate without human validation | `SOME_SYSTEM_FINAL_DRAFT_NHV.md` | Candidate final contract awaiting human review and approval. |
| Accepted final contract | `SOME_SYSTEM_FINAL.md` | Canonical product and technical contract for the system. |
| Implementation tracker | `SOME_SYSTEM_PROGRESSION.md` | Audited implementation, integration, and verification status only. |
| Commands and permissions draft | `SOME_SYSTEM_COMMANDS_AND_PERMISSIONS_DRAFT.md` | Proposed command/access contract delegated by the system document. |
| Formats and messages draft | `SOME_SYSTEM_MESSAGES_AND_FORMATS_DRAFT.md` | Proposed visual/message contract delegated by the system document. |

### Promotion Rules

- `FINAL_DRAFT` may change freely while the design is being developed.
- `FINAL_DRAFT_NHV` means the candidate is structurally complete but has not received confirmed human validation.
- `FINAL` requires human review of the current candidate and removal of unresolved draft language.
- Renaming a file does not promote its authority by itself. Owning content, links, status header, and review evidence must also be updated.
- A progression document never becomes a final document. They answer different questions.
- Planned behavior in a final contract must still be reported accurately in progression as `Designed`, `Partially Implemented`, or another evidence-backed status.

## 3.1 Notion ↔ GitHub Surface Placement and 1:1 Synchronization

Tavall uses Notion and GitHub as coordinated documentation surfaces, but not every document type belongs on both.

### Default placement rules

| Document type | Notion | GitHub | Default sync behavior |
| --- | --- | --- | --- |
| Design Draft / Final | Required | Required | 1:1 shared document. |
| Technical Draft / Final | Required | Required | 1:1 shared document. |
| Progression / Evidence | Required | Required | 1:1 shared document. |
| Deployment | Required for deployable systems | Required for deployable systems | 1:1 shared operational deployment record. |
| GENERAL | Required | Prohibited by default | Notion-only. Do not create or mirror GENERAL documents in GitHub unless TJ explicitly changes the rule. |
| ARTICLE / PRODUCT / MARKETING / USER EXPERIENCE | Allowed | By request | Share only when explicitly requested or when a narrower owning rule designates the document as dual-surface. |
| Quality / standards / operational / reference documents | Allowed | Allowed | Share by request or explicit document-specific policy. This document is explicitly dual-surface. |

A 1:1 shared document is one logical document with two surface representations, not two independent authorities. Surface-native formatting, links, mentions, and tables may differ, but the owned rules, status, lifecycle, and substantive content must remain equivalent.

When a shared document changes, update both surfaces in the same coherent documentation pass whenever practical. Do not intentionally leave one surface as a stale secondary copy. If drift is discovered, reconcile from verifiable current evidence rather than guessing which prose is newer.

GENERAL remains the human-readable rendezvous point in Notion. It may link to shared Design, Technical, Progression, and Deployment documents, but it must not be committed to GitHub merely to make the surfaces symmetrical. Symmetry is useful. Pointless duplication is how humans manufacture chores for future humans.

### HTML documents and the unified Atlas — December 7, 2026; starting point updated December 10, 2026

Owner direction supersedes Markdown-first and dual-authority wording for new or materially updated authored documentation:

- Author new or substantially updated documents as self-contained .html files. Attach each file to its owning Notion page and render it with Notion's supported embed attachment form. Notion remains the canonical owner, type, access and lifecycle surface; the attached HTML supplies the document body.
- Store a GitHub backup as .html only when its visibility is permitted. Include the owning Notion URL and content hash in the backup record. Never place private Notion or private-repository content in a public repository.
- Keep existing documents in place and migrate them to HTML when materially updated. Do not bulk-convert pages or create parallel replacement documents.
- Maintain one active Tavall Atlas: the Notion page Tavall Unified Atlas — Code, Products & Workflows at https://app.notion.com/p/Tavall-Atlas-42f38458ddfd81008f59dd8f5cf7c9cb (owner-confirmed starting point, 2026-12-10). Its typed graph spans organizations, repositories, modules, code, products, workflows, documents, issues, builds, artifacts, environments, deployments and runtime services. Living coverage inventory and the authorized HTML backup live in `TavallStudios/tavall-docs-private` under `docs/atlas/`; this public repository holds generic pointers only, never private Notion content. Keep stable graph IDs and zero orphaned charts; a fetched payload is not a read document.
- Visual-first Atlas rule (owner direction 2026-12-11; lint `atlas.visual-first-deliverable`): the Atlas deliverable is charts, diagrams, interactive simulations, comparison tables and concise bullets converted from fully read documents and conversations, reconciled chronologically with supersessions labelled. The complete Factory section renders at the top, collapsed. Rebuild inadequate charts instead of preserving them by default. The coverage inventory is supporting infrastructure only and must never be presented as the Atlas. Completion requires understood documentation, reconciled knowledge, constructed and connected visuals, established source coverage, and validated Atlas integration; retrieval, link verification, preserved chart IDs, or a passing render alone do not constitute conversion. Documentation links serve as provenance, not as substitutes for the converted information.
- Use source-linked, typed relationships and label each one verified, inferred or unknown. The Atlas routes to the owners; it does not replace code, product contracts, workflow policy or runtime evidence.
- Existing Idea and Architecture Atlas pages remain historical provenance. Do not delete or reactivate them, and do not create another active Atlas.

See [HTML Documentation and Unified Atlas Policy](TAVALL_DOCUMENTATION_AND_ATLAS_POLICY.html).

Other document types are shared only by request. A document-specific rule may opt a quality or operational document into 1:1 synchronization without changing the default for its whole type.

### Sync enabled by default (2026-12-04 owner upgrade)

- Tavall documents sync Notion ↔ GitHub by default.
- Personal pages never sync.
- A document opts out only by an explicit per-document setting; record the reason in its Update History.
- This adds to the placement rules above; it does not replace them.

### Progression Documentation Consolidation Loop

The recurring documentation automation is a **documentation reconciliation worker**, not a coding worker.

Its responsibilities are to:

- find duplicate, split, stale, or contradictory progression/evidence documents across Tavall repositories;
- consolidate implementation evidence into the correct progression owner without inventing product behavior;
- keep required Notion ↔ GitHub shared documents synchronized 1:1;
- preserve GENERAL as Notion-only;
- sync optional document types (including MARKETING) only when explicitly requested or already designated dual-surface;
- backfill and maintain the Documentation Update State section from verifiable Git/Notion history;
- normalize human-facing document times to the canonical 12-hour Pacific Time format while preserving machine/original timestamps as evidence when needed;
- update links after document moves or renames;
- use source, commits, PRs, tests, runtime evidence, and accepted Final/Design documents only as evidence for documentation state;
- never turn a documentation reconciliation run into opportunistic production-code work.

A documentation-only pass may use the repository's authorized documentation fast path for PR → `main` promotion when checks pass and the change contains no production code, runtime configuration, schema, dependency, or executable behavior changes.

## 4. Final Tech and Design Document

The final tech/design document is the main source of truth for one system.

Use only sections that apply, normally in this order:

1. **About**
   - Purpose and user/operator/developer value.
   - Scope and non-goals.
2. **Ownership Rules**
   - What the system owns.
   - What connected systems own.
   - Behavior the system must not duplicate.
3. **System Rules and Behavior**
   - Canonical product rules.
   - State transitions and invariants.
4. **Technical Structure**
   - Owning modules/packages.
   - Important handlers, services, orchestrators, registries, caches, persistence boundaries, routers, interfaces, and platform adapters.
5. **Data Model and Storage**
   - Authoritative storage.
   - Cache/registry/file/runtime/distributed ownership.
   - Recovery, reconciliation, migration, and audit requirements.
6. **Runtime Flows**
   - Success paths.
   - Failure, cancellation, expiration, reload, shutdown, and recovery paths.
7. **Commands and Permissions Summary**
8. **Formats and System Messages Summary**
9. **Integrations**
10. **Validation Requirements**
11. **Final Rules Summary**

Do not add empty sections merely to satisfy the list.

## 5. Delegated Command and Permission Documents

Use a delegated command/permission document only when command/access complexity justifies it.

It owns detailed command syntax and access behavior. It must not redefine the system's product rules, storage model, or shared architecture.

Every command identifies its owning runtime. Shared backend behavior may be platform-neutral, but registration, sender types, and delivery belong to the platform exposing the command.

Recommended content:

- ownership/access rules;
- command syntax/aliases/arguments/defaults;
- permission/rank/power requirements;
- targeting/cooldown/confirmation/audit behavior;
- success/failure behavior;
- permission nodes/matrix.

## 6. Delegated Format and Message Documents

Use a delegated format/message document when a system has substantial visual formats, placeholders, reusable messages, or delivery-specific behavior.

Formats describe rendered structure. Messages describe user-facing/operational communication. They may share a document because both communicate system state rather than store or mutate it.

Cover:

- ownership;
- placeholder keys/data ownership/missing behavior/escaping;
- player/staff/admin/log/web/Discord/native-UI formats where applicable;
- success/failure/permission/admin/recovery messages;
- delivery/rendering/reload/cache behavior.

The document must provide raw format text or a precise textual description even when images exist.

### Visual Artifacts During Design, Build, and Deployment

For any product, interface, game, physical deliverable, or user-visible flow where appearance matters, **agents capture and maintain visual artifacts as part of the ordinary work**, rather than deferring them to a presentation or launch pass. This extends existing DESIGN, USER EXPERIENCE, PROGRESSION, and Deployment authorities; it does not create a new document type.

- **DESIGN / USER EXPERIENCE:** Author or link concept art, mockups, visual references, prototype frames, storyboards, product photography references, and short interaction demos when they materially communicate the intended result. Label each artifact `CONCEPT`, `REFERENCE`, `PROTOTYPE`, or `ACCEPTED_DESIGN`; generated art is not an actual product screenshot. Cite source, rights/permission, current design revision, and the behavior or appearance it illustrates. Include an accessible text specification; visuals do not become the sole design contract.
- **PROGRESSION:** During meaningful implementation and validation milestones, use available browser, game-client, capture, or device tooling to take **real screenshots, screen recordings, or short clips** of the running work. Capture representative success, failure, responsive/mobile, and interaction states where relevant, and link each to the exact audited source/build and test or QA result. Mark `IMPLEMENTATION`, `STAGING`, or other accurately observed environment; a screenshot by itself cannot establish correctness.
- **Deployment:** For user-visible independently deployable systems, link production-captured screenshots or video to the verified deployed release/runtime and target. Label `PRODUCTION` only when the environment, release, and capture were actually verified. Deployed screenshots supplement, never replace, release and runtime evidence.
- **Continuous loop:** An agent developing a visual surface should compare intended DESIGN imagery with observed implementation at meaningful slices, capture after functional/visual changes and before claiming visual acceptance, record discrepancies and next work in PROGRESSION, and capture production again after significant promotions. Avoid recording every insignificant commit. For nonvisual/backend-only changes, visual capture is not mandatory.
- **Evidence metadata:** Every retained capture must identify what is shown, artifact kind and truth status, source URI/path, capture environment, revision/build/release when applicable, date/time (12-hour Pacific in prose), capture tool/device/browser/viewport where relevant, scenario, and linked issue/PR/QA evidence. Identify superseded captures and preserve useful history. Use stable, access-controlled artifact storage; keep image assets under the owning system's `imgs/` when appropriate, and link substantial videos rather than bloating Git history. Mirror links/embeds on required Notion ↔ GitHub document surfaces without creating competing asset authorities.
- **Trust and safety:** Never imply a generated mockup is live, use a local/staging capture to claim production, fabricate a screenshot, or claim visual inspection when the agent lacks visual access. Redact secrets, tokens, customer data, and sensitive UI before sharing; obey asset licenses and environment permissions. If capture or asset synchronization is unavailable, record it as `NOT_CAPTURED`/`UNVERIFIED` with the blocker and next validation action.

##### Why

A visual design that cannot be compared with the running product is easy to misimplement, and a progress report without observable UI evidence can mistake code passing for an experience working. Keeping visual artifacts attached to their existing owners makes differences inspectable without inventing another documentation system.

## 7. Progression Documents

Progression documents report what is demonstrably implemented, integrated, tested, blocked, or missing at an exact audited commit.

They must not:

- define new product behavior;
- replace the final system contract;
- infer completion from file/class/test-file counts;
- claim visual success from a harness that cannot observe visuals;
- hide omitted tests, manual checks, blockers, or unverified recovery paths.

Update progression in the same coherent change as the implementation/audit evidence it reports.

Progression consolidation may merge or retire duplicate trackers, but only after preserving unique evidence and updating inbound links. Consolidation must never erase a historical implementation claim merely because the current state changed; superseded evidence should remain attributable to the source commit or archived history.

## 8. Folder and Delegation Rules

System documentation lives beneath the narrowest owning system folder when the repository has a system-doc tree:

```text
docs/<system>/
├── SOME_SYSTEM_FINAL.md
├── SOME_SYSTEM_PROGRESSION.md
├── SOME_SYSTEM_DEPLOYMENT.md
├── SOME_SYSTEM_COMMANDS_AND_PERMISSIONS_DRAFT.md
├── SOME_SYSTEM_MESSAGES_AND_FORMATS_DRAFT.md
└── imgs/
```

Only create files the system actually needs. `SOME_SYSTEM_DEPLOYMENT.md` exists only for an independently deployable system; a repository with one unambiguous deployable system may use `DEPLOYMENT.md` instead.

Cross-project engineering policy belongs under `docs/quality`, including:

- [CODE_ARCHITECTURE.md](CODE_ARCHITECTURE.md)
- [GIT_WORKFLOW.md](GIT_WORKFLOW.md)
- [CI_CD.md](CI_CD.md)
- this document

Rules:

- Keep executable schemas/migrations with executable source; summarize/link them from owning docs.
- Keep images beneath the owning system folder unless genuinely shared.
- Do not create global command/message/schema documents that erase system ownership.
- Delegated documents link back to their owning final document once it exists.
- Final documents summarize delegated rules so readers do not reconstruct the contract through a scavenger hunt.

## 9. Archive Rules

Archive a document when it is obsolete, conflicts with an active owner, or would otherwise compete as a source of truth.

- Archived documents are historical evidence only.
- Every archive identifies former path/authority, reason, and current replacement/owner.
- Update normal inbound links to active replacements.
- Do not rewrite archived content to look current.
- Record archives in the repository's archive index when one exists.

## 10. Change and Review Rules

Documentation changes follow [GIT_WORKFLOW.md](GIT_WORKFLOW.md).

Before accepting a documentation change, confirm:

- [ ] Document type/lifecycle/authority are explicit.
- [ ] Shared quality policy and repository/system specialization have correct precedence.
- [ ] Required Notion ↔ GitHub surface placement is correct for the document type.
- [ ] 1:1 shared documents were reconciled on both surfaces, or the unresolved sync gap is explicitly recorded.
- [ ] GENERAL remains Notion-only unless TJ explicitly changed the rule.
- [ ] Deployment documents exist only for independently deployable systems and preserve exact current/history evidence without replacing Progression or Technical authority.
- [ ] Repository/module READMEs route to owning docs and do not become competing architecture/progression/deployment/Git documents.
- [ ] The Documentation Update State footer exists and contains only documentation-state metadata.
- [ ] Human-facing times use a 12-hour Pacific Time clock with `AM`/`PM` and the applicable `PST`/`PDT` label.
- [ ] Root/delegated routing appears before enough duplicate detail for readers to stop early.
- [ ] A root summary does not compete with a delegated chapter for the same mechanics/examples.
- [ ] Multi-topic architecture guidance names every specialized chapter readers must inspect.
- [ ] The owning system/folder are correct.
- [ ] The document does not duplicate another source of truth.
- [ ] Proposed behavior is not presented as implemented behavior.
- [ ] Final behavior has required human validation.
- [ ] Progress claims name evidence and an audited commit.
- [ ] Delegated documents are summarized/linked by their owner.
- [ ] Commands, permissions, formats, messages, schemas, and integrations are defined in the correct document.
- [ ] Architecture pattern rules explain why the pattern exists rather than only prescribing shape.
- [ ] Existing canonical Tavall tools were inspected before their API, inheritance, lifecycle, or naming patterns were documented or changed.
- [ ] Shared docs preserve accepted tool contracts unless a separate upstream migration has changed the canonical owner first.
- [ ] Production examples are linked inline to source instead of copied into a competing evidence catalog.
- [ ] Links resolve and examples use current repository/module/class names.
- [ ] Obsolete drafts are removed, archived, or clearly marked so they cannot compete with accepted contracts.

## 11. Documentation Update State

Every maintained document ends with one dedicated collapsed **Documentation Update State** section. This section is metadata about the document itself. It must not contain product state, engineering acceptance state, implementation TODOs, design decisions, or roadmap work.

Use two tables:

1. **Current Locations** — where the logical document currently lives on each applicable surface.
2. **Update History** — an append-only event log of document creation, content updates, synchronization, moves, renames, archive/restoration, imports, and historical backfill.

Required current-location columns:

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub / Notion / other designated surface | `PRIMARY`, `1:1`, `NOT_APPLICABLE`, or explicit temporary drift state | Current path or page | 12-hour Pacific Time (`YYYY-MM-DD h:mm AM/PM PST/PDT`) | Commit, PR, page/revision metadata, or other verifiable source |

Required update-history columns:

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 12-hour Pacific Time (`YYYY-MM-DD h:mm AM/PM PST/PDT`) | GitHub / Notion / designated surface | `CREATED`, `UPDATED`, `SYNCED`, `MOVED`, `RENAMED`, `ARCHIVED`, `RESTORED`, `IMPORTED`, or `BACKFILLED` | Location after the event | Prior path/page when applicable | Commit SHA, PR, or page metadata | Optional short explanation |

For Git-backed documents, historical backfill should use repository commit history for the file, including rename/move history. Prefer evidence equivalent to `git log --follow --name-status -- <path>` or GitHub's commit/file history. Preserve the original commit timestamp and SHA as evidence, but render human-facing table times in the canonical 12-hour Pacific format. Use rename detection when available; do not invent a move or rename that cannot be supported by history.

For Notion, record future updates at synchronization time and backfill only history that can be verified from available page metadata, revision/export evidence, prior synchronization records, or linked Git history. A current `last_edited_time` proves the latest edit time, not every historical Notion edit. Convert human-facing displayed times to the canonical Pacific format; preserve source-native timestamps in evidence/notes when they matter. Missing revision history is a gap, not an invitation to hallucinate a very organized past.

When a document moves or is renamed, preserve the old location in Update History and update Current Locations. The footer travels with the logical document.

For historical repositories, the consolidation loop should backfill these rows incrementally across `TavallStudios/tavall-docs` and other TavallStudios repositories rather than rewriting unrelated document content.

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `TEMPORARY_DRIFT` | `TavallStudios/tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md` | 2026-12-07 5:45 AM PST | Branch `working/tavall-lint-design-186`, PR #187; HTML-policy backup pending push/main promotion. |
| Notion | `PRIMARY` | [Tavall Documentation Standards](https://app.notion.com/p/3e738458ddfd813aa513f13de0975985?pvs=204) | 2026-12-07 5:45 AM PST | Owner HTML/Atlas rule rendered from `TAVALL_DOCUMENTATION_AND_ATLAS_POLICY.html`; source SHA-256 `27955d64b2d9172706358c17eeadcb8c675d49a7ea54ab95ebcb99c331c5b871`. Readback confirmed the embed. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-06 9:19 PM PST | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md` | Same path | [Commit](https://github.com/TavallStudios/tavall-docs/commit/1695de74cb1d53261e7ee955a76fd18b6a55907b) | Added visual media lifecycle: design concepts, real build/QA capture, verified production capture; synced matching section to Notion. |
| 2026-12-07 5:45 AM PST | Notion | `UPDATED` | Tavall Documentation Standards | Same page | HTML attachment TAVALL_DOCUMENTATION_AND_ATLAS_POLICY.html; SHA-256 27955d64b2d9172706358c17eeadcb8c675d49a7ea54ab95ebcb99c331c5b871 | Added HTML-source lifecycle and the single cross-domain Atlas rule; verified embedded render. |
| 2026-11-06 9:19 PM PST | Notion | `SYNCED` | Existing canonical Notion twin | Same page | Notion page edit and readback | Mirrored the visual media policy section; no broader content drift audit performed. |
| 2026-09-27 11:45 AM PDT | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md` | Same path | Direct docs-only update to `main`. | Added README routing authority and required 1:1 Deployment placement. |
| 2026-09-26 9:22 AM PDT | Notion | `CREATED` | `Tavall / Tavall Documentation Standards` | — | Notion page creation | Created as the requested 1:1 shared counterpart to the GitHub documentation standards. |
| 2026-09-26 9:22 AM PDT | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md` | Same path | Docs-only PR | Added 1:1 surface placement, progression consolidation automation, and documentation update-state rules. |
| 2026-12-04 4:10 AM PST | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md` | Same path | Docs-only PR | Added "Sync enabled by default" to §3.1 (owner upgrade). |

</details>