# Tavall Agent Stack V2 Architecture

> **Status:** Active  
> **Applies to:** Tavall AI stack, Agent definitions, skills, runtime modules, plugins, and harnesses  
> **Authority:** `TavallStudios/tavall-docs/docs/quality/TAVALL_TERMINOLOGY.md`  
> **Purpose:** Establish the canonical architecture for the Tavall Agent Stack V2, standardizing Agents as the only top-level capability abstraction, defining the mandatory work entry path, and formalizing the coordination, design, PR workflow, acceptance, and delivery agent families.

## 1. Core Architectural Principle

Tavall exposes **Agents as the only top-level AI capability abstraction**.

AI workers, orchestrators, harnesses, users, automations, and callers route strictly to **Agents**. Callers never route directly to:
- skills;
- MCPs;
- tools;
- scripts;
- CLIs;
- model adapters;
- documentation readers;
- plugins.

These mechanisms are internal implementation details owned and orchestrated by Agents.

```text
Agents = Tavall AI API
Skills = agent implementation
Docs = authority
Tools/MCPs/scripts/etc. = implementation mechanisms
```

**Accepted 2026-11-28 (owner upgrade, [TavallStudios/tavall-ai#238](https://github.com/TavallStudios/tavall-ai/issues/238)):** For reusable capability packages, **Skills are the primary provider-neutral discoverable capability**. A Skill can route to Markdown instructions, MCPs, CLIs, APIs, code, other Skills or explicit Agent delegation, and activating a Skill does not have to launch a new Agent. **Agent** is reserved for an executing entity: an agent instance, a delegated worker, or `NODE_AGENT`. Skills reach an Account as private, account-gated Workflows added from the site (owner, 2026-12-04). Until the #238 migration lands, the existing Agent routing above stays in force; the migration moves reusable role packages to Skills without changing executing agents, runtime lifecycle, Function Catalog or permissions.

## 2. Mandatory Work Entry Sequence

All Tavall work enters through this exact sequence:

```text
INPUT (User / AI / Harness / Event / Automation)
  ↓
tavall-agent-memory
  ↓
tavall-agent-ledger
  ↓
tavall-agent-provenance : START
  ↓
tavall-docs-agent
  ↓
tavall-orchestrator
  ↓
selected Tavall Agents
  ↕
tavall-agent-provenance : UPDATE
  ↓
tavall-agent-provenance : FINALIZE
  ↓
HANDOFF / OUTPUT
```

### Hierarchy of Context, Coordination, and Authority

1. **Memory (`tavall-agent-memory`)**: Reads the shared typed `MEMORY_PLANE` for exact, structural, semantic-candidate, and temporal context. Memory is **contextual evidence** and **must never override current canonical documentation, code, or runtime evidence**. Durable writes use the explicit `recordMemory` boundary; ordinary prompts and provider results are retrieval-only.
2. **Ledger (`tavall-agent-ledger`)**: Resolves worker identity, claims scope, inspects concurrent workers, prevents collisions, and records dependencies before substantive work begins.
3. **Provenance (`tavall-agent-provenance`)**: Maintains the repo-local and module-local raw AI work provenance layer (`.tavallai`). Operates strictly as a `ROLE` to link active runs, threads, and handoffs into Git, Cloud, Memory, and Ledger authorities using deterministic JSON.
4. **Docs (`tavall-docs-agent`)**: Executes a **skinny JIT pass** to identify likely governing documents and section pointers without preloading bodies.
5. **Orchestrator (`tavall-orchestrator`)**: Coordinates the smallest valid Agent graph for the task.

The provider roles, authority order, ingestion, rebuild, and retrieval contract are defined in [Tavall AI Memory Plane](../architecture/TAVALL_AI_MEMORY_PLANE.md).

## Tavall VPC operations evidence

Owner direction 2026-12-10: infrastructure operations resolve the Tavall VPC and gateway route before executing. A private-looking IP, a successful provider API call, or one mounted NFS path is not proof of complete discovery or VPC use.

- Every agent execution record includes `opsNetwork`: `USED` with hash-bound native inventory/operation receipts, or `NOT_APPLICABLE` with a reason when no infrastructure operations occurred. Missing evidence fails the existing execution-evidence handoff gate.
- Resolve node identity, admission, current private addresses, gateway/interface and actual kernel route. Execute through typed Tavall CONTROL or the resolved VPC. Record target, tool/command identity, connected address, route observation, timestamp and actual exit code. Reject public transport, stale inventory, wrong interfaces, unresolved/revoked nodes and changed receipt bytes.
- An alternate route requires an actual failed VPC attempt, explicit existing authorization, a scoped reason and expiry. Never silently treat a public SSH/provider path as equivalent VPC evidence. Provider API discovery does not prove a host operation traversed the VPC.
- Before storage migration or capacity changes, reconcile CONTROL, local configuration, admitted VPC nodes, gateways, mounts and physical backing devices. Keep inaccessible/revoked sources explicit. Different exports/datasets on one backing do not add capacity. Production-local free space is not automatically development shared-storage capacity. Unknown or conflicting inventory closes the mutation gate.
- Tavall AI owns the validator in `agents/tavall-orchestrator/tools/execution-evidence/ops_network.py`; Tavall Lint rule `agent.vpc-operations-evidence` invokes that owner. A missing validator is INCOMPLETE, not PASS. The handoff gate requires the disposition even when repository lint has no execution record to inspect.
- These checks validate supplied receipt integrity and consistency. They are not cryptographic network attestation or an interception of every shell command; native command capture and provider-hook coverage must remain separately evidenced.

## 3. Canonical Agent Groups

```text
COORDINATION
├── tavall-agent-memory
├── tavall-agent-ledger
├── tavall-agent-provenance
├── tavall-docs-agent
└── tavall-orchestrator

DESIGN
├── tavall-code-design-agent
├── tavall-agent-code-architecture
├── tavall-agent-module-boundaries
├── tavall-agent-product-design
└── tavall-agent-user-experience

SELF-EVOLUTION
└── tavall-agent-authoring

PR WORKFLOW
├── tavall-agent-pr-workflow
├── tavall-agent-pr-intake
├── tavall-agent-pr-topology
├── tavall-agent-pr-development
├── tavall-agent-pr-readiness
├── tavall-agent-pr-review
├── tavall-agent-pr-reconciliation
├── tavall-agent-pr-integration
└── tavall-agent-pr-promotion

ACCEPTANCE
├── tavall-agent-acceptance
├── tavall-agent-ci-validation
├── tavall-agent-architecture-validation
├── tavall-agent-integration-validation
├── tavall-agent-e2e-validation
└── tavall-agent-acceptance-finalization

DELIVERY
├── tavall-agent-versioning
├── tavall-agent-artifact
├── tavall-agent-release-readiness
├── tavall-agent-deployment
└── tavall-agent-post-deployment-validation

DOCUMENT STATE
├── tavall-agent-readme
└── tavall-agent-progression

DOMAIN
├── tavall-agent-platform
├── tavall-agent-cloud
├── tavall-agent-networking
├── tavall-agent-security
├── tavall-agent-data
├── tavall-agent-minecraft
├── tavall-agent-web
├── tavall-agent-builder
├── tavall-agent-ci-cd
└── coding-with-jev-agent
```

**Canonical commit and PR title format:** Every agent-authored commit subject and pull-request title uses the typed capitalized format owned by [GIT_WORKFLOW.md §5.2](GIT_WORKFLOW.md#52-commit-messages-and-pull-request-titles) — exact allowed type prefixes `Build`, `Added`, `Changed`, `Removed`, `Fixed`, `Refactor`, `Clean`, `Test`, `Docs`, `License`, `TODO`, `Misc` — with lowercase conventional prefixes (`feat:`, `fix:`, `chore:`) and untyped subjects prohibited. Enforcement is provider-neutral (Codex, Claude, Gemini/Antigravity, DeepAI, OpenCode, GitHub PR review gates) and validated by `scripts/ci/check_commit_format.py`.

**Canonical PR and CI process rules:** Every agent, worker, and automation also follows the four owner process rules owned by [GIT_WORKFLOW.md](GIT_WORKFLOW.md) (owner directive 2026-11-21, codified 2026-11-26):

- **R1 every commit belongs to a pull request** — no unreviewed direct commit to `main` or `staging`; each commit lands through a tracked pull request linked to its authorizing issue/task ([Section 4.4](GIT_WORKFLOW.md#44-pull-requests-are-working-branches)).
- **R2 ledger check before CI runs** — verify the exact SHA is the current pull-request head, belongs to an open pull request, and is not already queued, running, or passed in the CI ledger before enqueuing hosted `tavall-ci-gate`, within the 24-hour full-CI quota ([Section 4.11](GIT_WORKFLOW.md#411-ci-ledger-preflight-before-hosted-ci)).
- **R3 staging fast path** — working and staging pull requests are accepted on the `compilation`/`build` gate plus targeted local tests and a real end-to-end run with a `TAVALL-VERIFIED <sha7>` PR comment; full `all` CI is reserved for batched promotion, migrations/SQL, security, artifact publication, and build/CI configuration changes ([Section 4.12](GIT_WORKFLOW.md#412-staging-fast-path)).
- **R4 workers end tasks `MERGED` or `CLOSED`** — delegated and autonomous workstreams terminate with an explicitly merged or closed pull request, the reason recorded on the linked issue/QA Task Board, and no orphaned open pull request or dangling worktree ([Section 4.13](GIT_WORKFLOW.md#413-worker-task-completion-and-cleanup)).

## 4. Agent Modes

First-party Tavall Agents support two normalized execution modes:
- **`ROLE`**: The active AI context assumes the Agent responsibility directly. No distinct worker is created. This is the preferred default mode for low-overhead, in-context operations.
- **`AI_SUBAGENT`**: A separate, bounded AI worker is spawned in an isolated context. The worker **must register with `tavall-agent-ledger`** before performing any mutations.

## 5. Canonical Document Sections via Local Docs Toolkit

**Accepted 2026-10-29:** Section content is no longer represented by one generated skill per Markdown heading. Genuine procedural Agent skills remain; document knowledge stays in its canonical GitHub/Notion owner.

```text
Tavall AI + one procedural Docs entry skill
                  |
                  v
  policy.py routing / local_docs.py
       search → exact read → SHA256 receipt
                  |
                  v
   canonical GitHub / Notion document
```

The installed Tavall Docs Agent uses its existing Python parser and ripgrep, not a new Java system, independent service, or database authority. Its commands are `local_docs.py search`, `read`, `index` and `check`. An exact read reports the matched heading path, document hash, section hash, and **verified local Git revision**. The locally indexed revision is never assumed to match GitHub `main` unless independently checked. Search results are candidates, not policy reads.

The previous per-heading `SKILL.md` generator and stale `section-index.json` have been retired from the active plugin; other meaningful procedural and domain Agent skills are preserved. A compatibility reader continues to support surviving section-bearing Agent skills without maintaining generated wrappers.

**Source implementation:** [Tavall AI PR #81](https://github.com/TavallStudios/tavall-ai/pull/81). Provider installation, remote-head freshness, GitHub/Notion reconciliation and E2E source-to-agent compliance are independently verified outcomes, not things this design presumes.

## 6. Typed Tavall AI Directory Format (`.tavallai`)

`.tavallai/` is a typed directory format, not a path-based guess. Every root has a `tavallai.json` discovery entrypoint validated against `docs/schemas/tavallai-directory.schema.json`; `schemaVersion` and `directoryType` are required.

### Directory types and owners

| `directoryType` | Scope | Authority | Allowed mutation |
| --- | --- | --- | --- |
| `PROVENANCE` | `REPOSITORY_ROOT` or `MODULE_ROOT` | `tavall-agent-provenance` | Raw run/thread/work/handoff records and references only. It must not store or mutate durable Memory Plane state. |
| `MEMORY_PLANE` | `TAVALL_INSTALLATION` | `tavall-agent-memory` and its authorized ingestion/provider tools | Shared provider manifests, source identity/checkpoints, derived exports, and rebuildable indexes. |

The canonical installed Memory Plane root is `/srv/dev-storage/.ai/plugins/Tavall/.tavallai`. Repository and module roots remain `PROVENANCE`; they reference shared memory rather than copying it.

### Architectural principles

1. **Explicit type**: Never infer semantics from the directory path. A missing, unknown, or invalid `directoryType` is a fail-closed condition; do not mutate it automatically.
2. **Owner gate**: `tavall-agent-provenance` may mutate only validated `PROVENANCE` roots. Only the Memory Plane owner may mutate validated `MEMORY_PLANE` state. Unknown types are read-only until an explicit migration classifies them.
3. **JSON exclusively**: `.tavallai` metadata and state use deterministic JSON (2-space indentation, stable key ordering), never YAML or Markdown.
4. **References, not duplication**: `PROVENANCE` roots reference authorities (`authority`, `ref`, `observedAt`, `revision`) and do not duplicate docs, provider stores, Git history, or Cloud execution state. The `MEMORY_PLANE` stores manifests and derived indexes, not duplicate authoritative databases or full source corpora.
5. **Scope hierarchy**: Each repository has a `PROVENANCE` root; each independently testable/deployable source or build module may have a `PROVENANCE` root with a relative parent reference. Circular links are forbidden.
6. **Pass lifecycle**: `START` binds active run, provider thread, Ledger scope, Git/Cloud/Memory authorities; `UPDATE` records meaningful transitions, not every tool call; `FINALIZE` records a handoff and clears active state.

**Thread, worktree, and lease metadata.**

- **Provider enum**: `antigravity-cli`, `claude-code`, `codex`, `devin`, `gemini-cli`, `human`, `ci`, `unknown`. Legacy values normalize to this enum (`Codex`, `Codex Desktop`, and `codex-desktop` become `codex`); records outside the enum are findings.
- **Thread records**: `threads/index.json` entries carry `id`, `provider` (enum), `observedAt` (UTC ISO-8601), `ref`, optional `runIds`, and `title`; `threads/refs/<thread-id>.json` carries `threadId`, `provider`, `associatedAt`, and `runs`. Schemas: `docs/schemas/tavallai-thread-index.schema.json` and `docs/schemas/tavallai-thread-ref.schema.json`.
- **Active run**: `runs/active.json` `activeRun` adds `heartbeatAt`, `expiresAt`, `worktree` (logical repo-relative label, never a host path), `branch`, and `files`. An `ACTIVE` run without a fresh heartbeat (30 min) or past `expiresAt` (default TTL 24 h) is stale and is finalized with status `STALE`. Schema: `docs/schemas/tavallai-run-active.schema.json`.
- **Worktree leases**: leases live in one local folder outside repositories (`/srv/dev-storage/workspaces/.tavallai/leases/<repo>/<leaseId>.json`), never in tracked repository files, so they never dirty a worktree. A lease records `schemaVersion` (1), `leaseId`, `repo`, `branch`, `worktreePath`, `threadId`, `provider`, optional `parentThreadId`, `principal`, `files[]`, `acquiredAt`, `heartbeatAt`, `expiresAt`, `state` (`ACTIVE`, `EXPIRED`, `RELEASED`, `ORPHANED`), and optional `laneId`. Default lease TTL is 60 min; `lease reap` marks expired or orphaned leases and never deletes a worktree, branch, or file. Schema: `docs/schemas/tavallai-lease.schema.json`.
- **Executable writer**: `agents/tavall-agent-provenance/tools/tavallai/tavallai.py` performs atomic JSON writes under a local lock, validates records against these schemas, preserves unknown keys, and never mutates a `MEMORY_PLANE` root. Harness and git hooks record thread, worktree, branch, and files without the model choosing to; they fail open.
- **Warn-only first release**: provenance lint rules and hooks report warnings; the local `blocking` setting exists and defaults to `false`. Missing or unreadable metadata reports `INCOMPLETE` or unverified, never a pass.
- **Retention**: thread index entries older than 30 days are stale; history and handoff records are append-only and are never deleted by the tool.

The Docs entry skill documents the retrieval workflow. The local manifest derives exact sections from the canonical checkout and the reader returns bounded verified content on demand. Do not produce a per-heading skill registry; preserve the context budget by retrieving only relevant current sections and recording their hashes.

## 7. Plugin-Native Skill Surface Architecture

Tavall standardizes a **single-source capability architecture** where core business logic, behavioral requirements, and execution instructions exist in exactly one canonical location and project outward into multiple client surfaces via thin, stateless surface adapters.

```text
               ┌────────────────────────────────────────────────────────┐
               │  Canonical Single-Source Skill                         │
               │  /srv/dev-storage/.ai/plugins/Tavall/.../SKILL.md      │
               └───────────────────────────┬────────────────────────────┘
                                           │
             ┌─────────────────────────────┼────────────────────────────┐
             ▼                             ▼                            ▼
   ┌───────────────────┐         ┌───────────────────┐        ┌───────────────────┐
   │    Web Adapter    │         │    CLI Adapter    │        │    MCP Adapter    │
   │  (Web console,    │         │  (Headless stream,│        │  (Tool schema,    │
   │   markdown/UI)    │         │   CLI arguments)  │        │   JSON RPC)       │
   └───────────────────┘         └───────────────────┘        └───────────────────┘
```

### Architectural Principles

1. **One Canonical Capability / Skill**:
   Every skill is declared once inside its owning Agent directory within the canonical plugin (`/srv/dev-storage/.ai/plugins/Tavall/agents/<agent>/skills/<skill>/SKILL.md`). Business logic, validation rules, and domain policies must never be duplicated across surfaces.

2. **Multiple Surface Adapters**:
   Surface adapters project the canonical skill into specific caller environments without modifying its core contract:
   - **Web Surface**: Formats inputs for web chat/console interaction, renders rich markdown/diagrams, and supports interactive prompts.
   - **CLI Surface**: Invoked via command-line arguments and stdin/stdout streams, supports headless batch execution, and emits POSIX exit codes.
   - **MCP Surface**: Exposes the skill as a standard Model Context Protocol tool with validated JSON schema parameters and structured tool results.
   - **Harness Surface**: Enables automated CI testing, regression sweeps, and deterministic mock evaluation.

3. **Surface Metadata Schema**:
   Every projected adapter exposes standard capability metadata:
   - `mode`: `HEADLESS` (non-interactive, automation-safe) vs `INTERACTIVE` (requires user dialogue or confirmation).
   - `input_schema`: Strict JSON Schema defining accepted arguments, types, required fields, and validation constraints.
   - `output_representation`: Expected format (`JSON`, `STREAMING_TEXT`, `STRUCTURED_MARKDOWN`, `EXIT_CODE`).
   - `permission_profile`: Bounded access rights (`READ_ONLY`, `WORKSPACE_MUTATION`, `NETWORK_OUTBOUND`, `PRIVILEGED`).

4. **Projection & Anti-Drift Rules**:
   - **Never Hand-Edit Projections**: Surface manifests, tool declarations, and CLI wrappers are strictly derived from the canonical skill. Hand-editing projected copies is strictly prohibited.
   - **Automated Regeneration**: Projections are regenerated deterministically via adapter toolchains.
   - **Stale Projection Detection**: Projected adapter manifests record the canonical source SHA-256 content hash (`canonical_source_hash`). During build, CI, and agent execution, drift detection verifies that the projection matches the active canonical skill file; mismatches fail validation.

## 8. Chat skill-candidate review

The existing `tavall-agent-authoring` executes a lightweight ROLE review in every chat at entry and before handoff. Revisit it when a continuation reveals a recurring workflow, repeated correction, durable user preference, missing governing section or accepted new capability. This is an authoring judgment, not a second task router or an automatic requirement to create a skill after every prompt.

For Tavall work, the orchestrator always selects this review after the established Memory → Ledger → Provenance → Docs entry and records its outcome in the existing work ledger/provenance. For unrelated chats, perform only the inexpensive in-context review; do not initialize Tavall Cloud, create repositories or invoke memory ingestion merely to run it. Verified unchanged instructions can be reused.

The reviewer must inspect existing canonical Agents/skills and applicable source evidence before proposing a change, then choose one outcome:

- `REUSE`: an existing owner/skill already covers the reusable responsibility.
- `UPDATE_EXISTING`: the existing skill needs a clarified trigger, exact documentation pointer, missing operational step or stale contract repair.
- `CREATE_SECTION_SKILL`: a current governed section needs a tiny exact section projection.
- `CREATE_WORKFLOW_SKILL`: a repeatable multi-step capability has a clear consumer, inputs, outputs, authority and acceptance criteria.
- `CREATE_AGENT`: a distinct top-level responsibility has an independent ownership/handoff boundary that cannot fit an existing Agent.
- `DEFER`: useful candidate, but source authority, external configuration or validation is missing.
- `NONE`: no reusable change is justified by the chat.

Record a concise reason and source references; for changes also name matching existing owners, target paths, trigger, scope, implementation/validation and resulting PR/proof. Repetition strengthens the case, but an explicit user request or a substantial clearly reusable workflow may justify a skill without waiting for another occurrence. Do not convert one-off incidental instructions, unstable assumptions, credentials or unverified results into reusable authority.

Apply authorized bounded updates in the existing owner and workflow. Discovery does not authorize unrelated product changes, production deployment, new databases or silent Memory Plane writes. Durable memory remains behind its explicit write authority. Skills must be useful and precise; use current section bodies rather than copy policy into competing summaries. Provider adapters expose the same review behavior and must not own separate skill-generation policies.

Before Tavall handoff, the execution evidence gate rejects an absent/unreasoned authoring review. A valid NONE or DEFER decision is complete review work; it is not a reason to fabricate a new skill. This gate validates recorded decisions and references, not cryptographic proof of a model's judgment.

## 9. Orchestration Model, Concurrency, Escalation, and Review Authority

**Accepted 2026-11-24:** Canonical operating policy for `tavall-orchestrator` sessions and delegated subagent execution.

1. **Orchestration Model Approval & Mode**: Orchestration chats and sessions must run on an approved Tavall AI Orchestration model (for example, Gemini 4 Neon High on Antigravity, alongside other approved orchestrator models) and remain primarily in Orchestration mode (`tavall-orchestrator` routing, tracking, review, and coordination).
2. **Delegated Subagent Concurrency & Tier Cap**: Delegated Gemini workers/subagents are capped at **at most 2 concurrent other Gemini agents running on Medium effort/tier** (for example, `gemini-4-neon-medium` / Gemini Medium, or other Gemini Medium pools) to keep provider usage limits reliable. Do not exceed 2 concurrent delegated Gemini agents or assign High/XHigh Gemini tiers to routine delegated workers.
3. **Stuck-Work Escalation to the Orchestrator**: When a delegated worker is stuck, looping, or blocked on difficult implementation or debugging work, the Orchestration chat/model itself is authorized to produce direct output to unblock and finish the work, then return to Orchestration mode.
4. **Orchestrator Final Choice, Review, and Acceptance Authority**: The Orchestrator remains the final authority for technical and design choices, code/design review, merge and deployment gating, and acceptance. All orchestrated and directly unblocked work continues to follow the mandatory work entry sequence and canonical tools (`tavall-agent-memory` [Graphiti + Graphify] → `tavall-agent-ledger` [GitHub Issues + QA Task Board, per [Work Tracking](WORK_TRACKING.md)] → `tavall-agent-provenance` → `tavall-docs-agent` → `tavall-orchestrator` → Execution Evidence Gate). Do not create or maintain local Markdown orchestration ledgers.

**Accepted 2026-11-25:** Owner directive on DeepAI free-tier subagent delegation and non-disruptive automated check-ins.

5. **Orchestrator Model Stability & Standards Enforcement**: The Orchestrator stays on `gemini-4-neon-high` and enforces Tavall documentation standards and quality gates on all orchestrated work.
6. **DeepAI Free-Tier Subagent Delegation Preference**: New subagent delegations should prefer DeepAI free-tier agents (`deepai/glm-5.3-flash` and `deepai/deepseek-v4.1-flash` via `providerInstanceId: "deepai"`, `driverKind: "pi"`) instead of spawning additional Neon subagents. Any already-running Neon subagents complete undisturbed; they are not stopped or restarted to switch providers.
7. **Non-Disruptive Automated Check-Ins**: Scheduled automated check-ins are strictly non-disruptive and must never stop or interrupt in-flight workers, CI runs, or deployments; they observe and report status only.
8. **Product Standards Compliance**: Product creation and modification must strictly follow the authoritative `tavall-docs` engineering/product standards.

**Accepted 2026-11-26:** Owner directive that nothing ephemeral is used by default.

9. **Durable Executor Execution Only**: Every agent, console, and CI execution path uses the existing durable shared Tavall Executor. A command, job, prompt, or CI request is never authorization to create or request a sandbox, namespace, container, or per-command Executor, and no Agent may introduce sandbox architecture, sandbox-era terminology for ordinary work, or an ephemeral execution default in prompts, skills, documentation, or tooling. Bounded `TEMPORARY` Executors remain explicit overflow only, exactly as owned by [NEEL and Service Ownership](NEEL_AND_SERVICE_OWNERSHIP.md) ("Executor lifecycle: durable shared by default"). Any prompt or rule that reintroduces sandbox architecture is obsolete and must be corrected rather than followed.
**Accepted 2026-11-26:** Owner process rules codified from [TavallStudios/tavall-docs#152](https://github.com/TavallStudios/tavall-docs/issues/152) and owned by [GIT_WORKFLOW.md](GIT_WORKFLOW.md) Section 4.

10. **Worker Task Completion and CI Capacity Discipline**: Orchestrators and workers follow the canonical process rules owned by [GIT_WORKFLOW.md](GIT_WORKFLOW.md): hosted CI is enqueued only after the CI ledger preflight ([Section 4.11](GIT_WORKFLOW.md#411-ci-ledger-preflight-before-hosted-ci)), working and staging pull requests use the staging fast path instead of full CI ([Section 4.12](GIT_WORKFLOW.md#412-staging-fast-path)), and every worker task terminates `MERGED` or `CLOSED` with the reason recorded on its issue/QA Task Board task and no dangling worktree ([Section 4.13](GIT_WORKFLOW.md#413-worker-task-completion-and-cleanup)).

**Accepted 2026-11-26:** Owner directive that CI and infrastructure blockers never stall product milestones ([TavallStudios/tavall-docs#165](https://github.com/TavallStudios/tavall-docs/issues/165)).

11. **Parallel Product Milestone Continuity**: Orchestrators MUST keep product milestones actively progressing in parallel while CI or infrastructure blockers are diagnosed and repaired in separate bounded worker streams. A CI or infrastructure incident MUST NOT silently stall unrelated product work, and MUST NOT consume the entire orchestration turn or budget while authorized product work can still compile, test locally, review, or ship.
    - A product milestone genuinely blocked by an infrastructure or CI defect MUST carry an **owner-visible blocker note** on its canonical GitHub Issue and on its QA Task Board task: `status: BLOCKED` with the exact blocker link, the concrete technical gap, what local or otherwise unblocked verification already succeeded, and the next action. The note contract is owned by [Work Tracking](WORK_TRACKING.md) ("Owner-visible blocker notes for infrastructure and CI defects").
    - A product-milestone prompt MUST NEVER drift into an open-ended CI-only investigation without reporting product milestone status alongside the CI blocker: the orchestrator reports what product milestones advanced, halted, or remained unblocked, and keeps CI/infrastructure diagnosis inside its own bounded worker stream.

**Accepted 2026-11-27:** Owner directive on approved design AI models and provisional A/B/C deployability.

12. **Approved Design AI Models & Provisional A/B/C Deployability**: For the QA A/B/C design-review board and all UI/product designs, **only approved design AI models** — currently **Claude Opus** (e.g. `claude-opus-5-5` via `claudeAgent_2`) and **Gemini 4 Neon** (e.g. `gemini-4-neon-high` / `gemini-4-neon-medium` via Antigravity) — may author designs and select a provisional candidate to ship and deploy first even before a human owner chooses a winner. Mark the QA board task/design review explicitly as **AI reviewed (`<candidate>`, `<approved-design-model>`) · Pending human · Deployable** while keeping the human decision open (`decided=false`), so delivery remains deployable and the human owner can still confirm or override the design at any time.

**Accepted 2026-11-29:** Owner upgrade to the approved design AI models.

13. **Claude Sonnet Joins the Approved UI/UX Models**: Claude Opus, Claude Sonnet (e.g. `claude-sonnet-5-5`) and Gemini 4 Neon may author UI/UX and product designs and select the provisional A/B/C candidate under item 12. Every other part of item 12 is unchanged.

**Accepted 2026-12-04/05/07:** Owner directives on Claude budget pacing, bounded discovery workers, worker monitoring, Durable Jobs check-ins, and DeepAI worker approval mode ([TavallStudios/tavall-ai#198](https://github.com/TavallStudios/tavall-ai/issues/198), [#199](https://github.com/TavallStudios/tavall-ai/issues/199), [#200](https://github.com/TavallStudios/tavall-ai/issues/200), [#203](https://github.com/TavallStudios/tavall-ai/issues/203), [#204](https://github.com/TavallStudios/tavall-ai/issues/204)).

14. **Claude Budget Pacing, Compaction, and Work Batching**: Claude five-hour window burn never exceeds pacing targets — sustained burn of 20–25% per hour and at most 60% inside the first three hours. Orchestrators compact proactively before context bloat, keep discovery in bounded subagents, and offload large reads and bounded implementation to free-tier DeepAI workers. At the 45% compaction floor the orchestrator compacts and batches compatible PRs into one full CI/deploy wave; at the 65% soft throttle (or 80% of the weekly budget) Claude keeps review only; at 75% of the five-hour window or 90% of the weekly budget no new Claude workers launch and in-flight work drains or hands off.
15. **Single Claude Orchestration Session and Bounded Discovery Workers**: Exactly one main Claude orchestration session runs — never parallel Opus orchestrator fan-out. Bounded Claude discovery/research workers keep `max_context_tokens=100_000` with proactive auto-compaction at `85_000`; Haiku on DeepAI Code only may raise its default to `1_000_000` with auto-compaction at `850_000`. Rejected spawns carry typed signals (`SINGLE_MAIN_SESSION_REQUIRED`, `WORKER_CONTEXT_CAP_EXCEEDED`, `WORKER_USAGE_CAP_EXCEEDED`, `WORKER_CONCURRENCY_EXCEEDED`, `PACING_PAUSE_ACTIVE`).
16. **Bounded Worker Monitoring and Disconnect-Resilient Notifications**: Worker check-in cadence stays inside the 15–30 minute band (default 30), a hard unattended execution bound of 60 minutes without a heartbeat/progress check-in applies, and a worker silent for 90 minutes is a hard stale alert — silent workers are never silently healthy. Completion notifications are written to durable server-side surfaces (GitHub Issue/PR comments, QA Task Board status/evidence, durable notification spool), never solely to an attached desktop UI socket. Periodic scheduled check-ins run only on the existing Durable Jobs scheduler (`tavall-cloud-jobs`) with `intervalHours: 6`, `maxRunsPerDay: 4`, idle-skip escalation after 12 idle hours, and owner pause enabled — never a second scheduler, polling loop, or heartbeat daemon.
17. **DeepAI Worker Approval Mode**: A non-interactive DeepAI worker (`providerInstanceId: "deepai"` or `"deepai-code"`, `driverKind: "pi"`) is delegated with explicit `runtimeMode: "full-access"` scoped to a dedicated git worktree, or `"auto"` when workspace policy already bounds write scope to an isolated worktree; `"auto-accept-edits"` is allowed only with the `SHELL_APPROVAL_STILL_REQUIRED` warning; `"approval-required"` is rejected with `WORKER_APPROVAL_STALL_RISK`. Interactive human-attended sessions keep per-command approvals.
18. **Canonical Worker Session Naming and Agent Identity**: Every spawned worker is named `<task>-<model>-<instance>` (lowercase ASCII alphanumerics, single hyphens between groups) and that exact name is reused as the worker/thread title, session name, and delegation `clientRequestId`. Every autonomous or delegated operation carries an `AgentIdentity`/`AttributionRecord` (`tavall.attribution/1` or the `tavall-attribution:` trailer) with mandatory `delegatedByAccountId` for workers; actors are never anonymous and an agent is never conflated with its human owner.

## 10. Factory Goal, Owning Issue, and Typed-Doc Read Chain

- Before any substantive mutation, every agent on every provider reads in order: the owning Factory goal in Tavall Account Storage (`atlas.tavall.org` / Account Files) Goals, Deadlines & Choices and the docs it links; then the owning GitHub issue and the docs it links; then the exact typed doc sections (DESIGN, TECHNICAL, PROGRESSION, DEPLOYMENT).
- Also read Factory Choices and Graphiti/Graphify memory before the run and during it; write new or changed choices back in the same run.
- If the goal or issue has no owning typed doc, create one per [DOCUMENTATION_STANDARDS](DOCUMENTATION_STANDARDS.md) and [DOCUMENT_TYPES](DOCUMENT_TYPES.md) in Tavall Account Storage first (Account Storage is sole authority; Notion is retired history) and record its pointer before mutating.
- Record the reads in the execution-evidence record (`factoryGoal`, `owningIssue`, `docChain`, `choices`) with read times and linked-doc pointers; `NOT_APPLICABLE` requires a reason and is only for non-Tavall work.
- Enforced by lint rule `agent.factory-issue-docs-chain` (ERROR) and the `tavall-orchestrator` execution-evidence gate (`check.py`).

## 11. Default Test Account Production Verification

- Every prompt or run that changes or verifies user-facing production behaviour MUST observe the result as a public user would: signed in with the **default test account** on prod, through a real browser or an equivalent public-ingress request carrying its session. Anonymous-only checks never verify signed-in behaviour.
- The default test account is the owner Account (`881a7e95-0d45-4dcb-96de-738c071196a0`) with its connected machines, read-only for tests. Its credential lives only at the restricted reference `/srv/dev-storage/application-data/tavall-ai/owner-test-account/credential.env` on CONTROL (mode `0600`). Never print the token or copy it into records, issues, or chat; refer to it by path. Do not create ephemeral test accounts.
- The SYSTEM verification account (`/srv/dev-storage/application-data/tavall-ai/system-account/credential.env`) is a fallback only when the owner default test account is unavailable; record that fallback and its reason in the execution record.
- Record the outcome in the execution-evidence record as `systemAccountVerification`: `{status: VERIFIED, accountRef, surface, observedView, evidence}` stating what was actually seen at which host/path, or `{status: NOT_APPLICABLE, reason}` only when the run touches no user-facing production surface.
- The default test account mirrors an ordinary SSO public user. Never grant it staff or superuser authority except a temporary audited operator grant (for example a serving-slot switch) revoked in the same run; verification views are taken without staff grants unless the surface under test is itself staff-only.
- Enforced by lint rule `agent.system-account-prod-verification` (ERROR) and the `tavall-orchestrator` execution-evidence gate (`check.py`).

## 12. Tavall MCP on Every Prompt, Every Provider

Every single prompt/call, including follow-ups, continuations and non-initial turns, must call Tavall MCP before acting. Call tavall_get_account_context and tavall_workflow_hook (action resolve) with only the Workflow phrases your prompt hook matched on this machine, or "-" when it matched none (https://mcp.tavall.org/mcp/tavall). By default send only those phrases. Discover tools, skills, machines, inference, memory and workflow output points through MCP. Follow every matched Workflow in order, fetch incomplete entries and apply its lint rules. Only when unreachable or unauthenticated, read each enabled Workflow local checkout (tavall-workflow.json hooks and output_points) and explicitly log that the fallback ran.


- Every prompt on every provider (Claude Code, Codex, Gemini/agy, OpenCode, Kilo, CodeBuddy, DeepAI, Muse, Devin, T3 and hosted connectors) calls the Tavall MCP dynamic phrase hook `tavall_workflow_hook` (`action: resolve`) with only the Workflow phrases matched on its side and follows every returned Workflow in order. There is no provider-specific rule copy.
- The resolver is the existing dynamic hook architecture (`EVERY_MESSAGE`, `INTENT` and `EVENT` hooks in each enabled Workflow's `tavall-workflow.json`). Providers do not add a second hook system.
- Remote option: the hosted Tavall MCP (`https://mcp.tavall.org/mcp/tavall`, signed-in Account). Local option: when the MCP is unreachable or unauthenticated, read the hook entries from the enabled Workflows' local checkouts (the `resolve_hooks_sim.py` mirror resolves them the same way) and say that the fallback ran.
- Each provider's instruction file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `CODEBUDDY.md` or its equivalent) is a thin pointer that names the resolver and the local fallback. Provider-native prompt hooks, where the provider has them, only add host context such as environment health.
- Platform capabilities use minimal action-dispatched MCP tools (`tavall_entry`, `tavall_tool_call`, `tavall_workflow_hook`) rather than one MCP tool per endpoint. Every dispatched action keeps the same caller authority, limits and audit evidence as the CLI and API.
- Enforced by lint rule `agent.tavall-mcp-every-prompt` (ERROR) on provider adapter files and, on a host, `check_provider_mcp_pointer.py --host`.

## 13. Lint-Backed Owner Rules

- Every owner rule in a Workflow rules package (`rules.md` and `rules/*.md` of a package with `tavall-workflow.json`) maps to at least one Tavall Lint rule id in the package's `lint-map.json`. Prose alone is not enforcement.
- A rule with no mechanical check yet is mapped as `unchecked` with a reason. It is reported on every run as open debt until a check exists; it is never described as enforced.
- A mapping names only rule ids that exist in the Tavall Lint rule pack (a `family.*` prefix covers a family). A changed rule bullet needs its mapping refreshed in the same change.
- Enforced by lint rule `rules.lint-backed` (ERROR).

## 14. Single Source of Truth — Replace, Never Stack

- Every calculator, chart, dashboard, specification, page, and runtime model MUST have **one canonical source of truth**.
- When a better architecture, formula, UI surface, or configuration supersedes an older one, **delete and replace the inferior version in-place**. Never leave a worse version standing beside the new one, never stack "reconciled" comparison tables onto the bottom of an active calculator, and never overlay legacy unoptimized baselines onto the same production chart as the target architecture.
- Simulations, calculators, and planning visuals MUST model the **current target architecture** (target caching, weight store, batching, GPU cluster topology, progressive loading, and billing models) — never unoptimized legacy cold-start baselines (such as 10-minute unoptimized cold boots) as default operating curves.
- Historical receipts and dated provenance belong in archived ledgers or dated evidence records, never competing inline inside an active calculator, chart, or user-facing page.
- Enforced by lint rule `arch.single-source-of-truth` (SHADOW → ERROR).
