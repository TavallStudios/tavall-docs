# Tavall Studios Code Review, Git Hygiene, and Engineering Issue Workflow

> **Status:** Active  
> **Applies to:** Contributors, maintainers, repository owners, automation, and AI-assisted development  
> **Purpose:** Protect production, preserve professional traceability, and keep engineering decisions understandable after their original context fades.

## 1. Applicability and precedence

This document owns shared Git review, PR topology, integration, and promotion policy for all Tavall and personal projects. Repository runbooks own deployment mechanics; this workflow does not redefine product architecture or claim implementation status.

Repository-specific files such as `CONTRIBUTING.md`, `README.md`, release procedures, synchronization contracts, staging manifests, and deployment runbooks may impose stricter requirements. Stricter repository-specific rules take precedence when they protect public source-of-truth history, automated synchronization, release integrity, security, or production safety.

A TavallStudios Git repository must not hand-maintain `AGENT.md` or `AGENTS.md` unless explicitly allowlisted because a required external tool mandates that tracked path. Actual Tavall agent definitions under explicit agent-definition directories are exempt.

A repository-specific supplement may not silently remove accountable review, truthful validation reporting, or production traceability. Any intentional exception must be explicit and attributable to an authorized maintainer or repository owner.

## 2. Core policy

GitHub is the authoritative record for repository review and active integration work.

A pull request is not merely a final merge request. For Tavall development, an open pull request is the durable GitHub-visible work surface for its remote branch: implementation, review history, dependency relationships, validation, agent handoff, and reconciliation all continue on that PR until its scope is merged, superseded, or intentionally abandoned.

There is no organization-wide limit on the number of open pull requests and no global rule that freezes creation of unrelated pull requests merely because reconciliation is active elsewhere. Large open-PR counts are normal for sufficiently active repositories. Coordination happens through accurate targets, stacking, dependency metadata, staging files, and reconciliation, not by serializing the entire organization behind one integration queue.

Pull-request merge readiness is governed by exact-head Factory/Git pipeline validation and documented work-graph metadata: the ordinary compile-and-package gate plus every change-impact check selected for the candidate's source and affected-module graph (see [CI_CD.md](CI_CD.md) and [Autonomous Factory Merge and Production Promotion](TAVALL_AUTONOMOUS_CI_CD_POLICY.html)), combined with valid PR metadata, constitutes full standing authorization to merge. Do not require a blanket `REQUIRED_ALL` full-suite run, a test per class, an arbitrary test-count threshold, or a separate `TAVALL-VERIFIED` comment when the typed receipt already carries the result.

**No PR may wait on a human review gate:**
- Once exact-head Factory/Git checks have passed and documented metadata conforms, the PR is merged directly into its authorized target branch without pausing for independent human approval, review ceremonies, or an "awaiting review" gate.
- Independent review and Owner Self-Review provide valuable architectural, security, and operational feedback, and continue asynchronously or post-merge; they do not constitute a blocking gate that halts continuous automated integration.
- Draft status is an implementation-in-progress indicator, not a merge blocker: when authorized changes and checks are complete, Draft PRs are merged directly via standard merge commit or squashed per repository policy.

Pull-request promotion requires configured checks to pass unless an authorized owner explicitly accepts an override, blocking conversations to be resolved, requested changes to be cleared, and the change to reach `main` through the GitHub merge flow.

Authorized repository owners retain direct commit, push, force-push, check-bypass, and merge-bypass authority where repository-specific synchronization or protection rules do not impose a stricter path.

When an owner changes `main` directly:

- the pushed change should be surfaced for human review on GitHub by configured review automation when available;
- review may occur after the push but before the corresponding production deployment;
- the owner may explicitly override review when they accept responsibility for the change;
- the change must be reconciled into affected active pull-request branches, staging state, or synchronization branches;
- direct owner authority does not extend to ordinary contributors or automation merely because those actors have write access.

A commit reaching `main` does not automatically mean that a production service has been updated.

### Operational flows

Independent work:

```text
remote working branch <-> open PR
-> active Development Staging/Runtime/Staging PR ancestry (when used)
-> exact-head Factory/Git compile-and-package + risk-selected checks
-> autonomous merge to authorized target / main
-> typed Tavall CI/CD autonomous production promotion (with backup, readiness, health and rollback guardrails)
```

Stacked dependent work:

```text
PR A: architecture branch -> active Development Staging/Runtime/Staging PR branch
PR B: behavior branch -> PR A branch
PR C: follow-up branch -> PR B branch

A merges
-> B rebases/retargets to the integration target
-> C continues on B until B merges
```

Parallel work:

```text
PR A ---------> integration target
PR B ---------> integration target
PR C ---------> integration target

staging file records intended composition, dependencies, validation, and conflicts
```

Owner-authored pull-request work follows the same automated graph; Owner Self-Review or asynchronous review does not block promotion.

Trusted owner direct work, when repository-specific rules permit it:

```text
owner push to main
-> reconcile affected open PRs and staging state
-> typed Tavall CI/CD promotion with backup, health and rollback guardrails
```

An authorized owner may explicitly override review when necessary. Deployment remains a separate decision.

## 3. Branch and integration model

The canonical model is PR-first rather than queue-first:

```text
working branch <-> pull request
        |            |
        |            +-> may target another PR branch when stacked
        |
        +-> active Development Staging/Runtime PR (when used) -> active repository/release Staging PR -> main
```

A repository-specific contribution or synchronization workflow may use `working/**`, personal-fork branches, `sync/**`, `upstream/**`, `staging/**`, or another documented path while preserving the same review and production boundaries.

`main` is the authoritative production source. Deployment from `main` is manual unless another production document explicitly changes that behavior.

### 3.1 Working branches and pull-request branches

Ordinary changes begin on a focused remote branch such as:

```text
working/<short-description>
```

Examples:

```text
working/runtime-audit-recovery
working/docs-quality-foundation
working/release-validation
```

Once a pull request exists for that branch, treat the PR and its branch as one durable unit of work.

- One active thread per work folder (owner 2026-12-25): the thread record names its machine and its one work folder; two active threads never share a work folder. Agents read everywhere the person allows and write only in their own thread's work folder. See [LINUX_SECURITY.md](LINUX_SECURITY.md#agent-access-rules-one-thread-one-work-folder).
- Continue meaningful work on the existing PR branch instead of creating replacement PRs for the same scope.
- Push coherent commits to GitHub while work is in progress. Do not leave the authoritative or most useful state only in a local worktree or uncommitted local execution state.
- Keep the PR description, dependencies, validation, and linked issues current as the branch evolves.
- Draft status means the work is still active or not yet reviewable; it does not mean the branch is disposable.
- A PR may stay open across multiple implementation and reconciliation passes when it remains the correct work boundary.
- A large number of open PRs is not itself a workflow defect. Duplicate, stale, ownerless, contradictory, or misleading PRs are defects.

A working branch should contain one coherent feature, fix, refactor, documentation change, investigation outcome, or dependency layer. Split unrelated systems into separate branches, but do not fragment one coherent system merely to keep PR counts or diff sizes artificially low.

An authorized repository owner may work directly on `main` when another branch provides no meaningful review, integration, synchronization, or safety benefit and repository-specific rules permit it.

### 3.2 Staging state, staging files, and staging branches

Staging is persistent integration state represented by active Development Staging, Runtime, and Staging pull requests and their branches. Every active normal PR must reach this graph through its dependency ancestry. A staging file or manifest records composition and evidence; it does not substitute for an active integration PR.

- **Development Staging PRs** integrate a coherent product, domain, dependency stack, or subsystem and target the next active integration tier.
- **Runtime PRs** integrate a deployable/runtime boundary such as Paper, Velocity, Discord, Web, Agent, or Ingress when the repository uses a runtime-specific tier.
- **Combined Runtime Staging** is the top-level multi-runtime composition role when a repository has several runtime boundaries.
- **Repository/release Staging PRs** form the generic top-level integration and normal promotion boundary toward `main`. In a multi-runtime repository, the Combined Runtime Staging PR may also be this repository-level promotion boundary.
- **Staging files or manifests**, when used, record intended composition, parent relationships, exact source heads, conflicts, validation, supersession, and promotion decisions. GitHub PRs remain the authoritative work surfaces.

Where a repository's accepted runtime graph defines all three named tiers, preserve its documented `Runtime PR -> Development Staging -> Combined Runtime Staging` relationship. Repositories may omit tiers that do not apply, but they must not revive `Sub-Staging` / `SUB_STAGING` as an alias for Development Staging.

Reuse the appropriate persistent integration PR rather than recreating it for each feature. Keep integration roots in Draft while they are continuously collecting or validating work; readiness for an authorized promotion is a separate transition. A green child does not authorize merging a persistent root into `main`.

Every active staging branch must have a corresponding active staging PR. Integration trees must remain coherent and independently testable. Superseded staging lines must identify their replacement, reconnect active descendants, and reconcile metadata before retirement. Do not leave closed roots with active dependents or retain competing active roots without an unambiguous scope boundary.

Normal focused PRs do not promote directly to `main`. Repository/release staging promotion receives the full accountable production review defined here. The narrow explicit owner and incident exceptions in Sections 3.4, 3.5, and 11 retain their authority; they are not a default path for contributors or automation.

#### PR work-graph metadata

Tavall PR metadata describes one recoverable work graph. It has three independent axes. Implementations, staging manifests, CONTROL projections, or automation MUST NOT collapse these axes into one status field.

**PR Type** describes structural location in the Git integration graph:

- `FEATURE`: bounded implementation, repair, test, migration, documentation, or product work;
- `DEVELOPMENT_STAGING`: persistent integration root for a bounded product, subsystem, domain, or development composition contained inside a broader runtime or staging graph;
- `RUNTIME`: persistent integration PR for a deployable or runtime boundary such as Paper, Velocity, Discord, Web, Agent, or Ingress;
- `STAGING`: top-level persistent composition/integration PR before production. In a multi-runtime repository, this may be named Combined Runtime Staging.

PR Type is explicit metadata. Branch naming may help a human locate work but MUST NOT be treated as sufficient evidence for type.

**PR State** describes human/agent lifecycle intent:

- `ACTIVE`: actively being worked or immediately resumable;
- `PAUSED`: intentionally preserved but temporarily stopped, including work interrupted by session/model limits, infrastructure failure, priority switching, or planned handoff;
- `BLOCKED`: unable to progress because of a concrete external dependency;
- `NEEDS_RECONCILIATION`: historical or migrated work whose intent, ownership, or relationships cannot yet be classified safely;
- `REVIEW_READY`: implementation is complete and awaiting review/checks;
- `MERGE_READY`: required review, validation, synchronization, and acceptance are satisfied;
- `MERGED`: successfully integrated into its parent;
- `SUPERSEDED`: intentionally replaced by another PR/source lineage and accompanied by a `supersededBy` relationship;
- `ABANDONED`: explicitly discontinued without a replacement.

`ACTIVE`, `PAUSED`, `BLOCKED`, and `NEEDS_RECONCILIATION` are protected lifecycle states for cleanup purposes. `ABANDONED` MUST NOT be inferred solely from age, inactivity, stopped executors, missing worktrees, closed/inactive GitHub state, or a temporary infrastructure failure. Ambiguous legacy work defaults to `NEEDS_RECONCILIATION`.

CONTROL coordination values such as `CANONICAL` and `SUPERSEDED` describe environment/domain coordination. They are not PR lifecycle states. A feature environment may be superseded at a broad domain while the PR remains `ACTIVE` or `PAUSED`.

**Execution Attachment State** describes current physical/runtime attachment independently of PR lifecycle:

- `LOGICAL_ONLY`: PR/source/lane/environment linkage exists but no current physical worktree exists;
- `MATERIALIZED_SYNCED`: a physical worktree exists and matches authoritative source identity;
- `MATERIALIZED_DIRTY`: a physical worktree contains local uncommitted work;
- `MATERIALIZED_STALE`: a physical worktree exists but local source differs from authoritative remote/CONTROL source;
- `ORPHANED_PHYSICAL`: a physical workspace exists without an authoritative CONTROL/PR owner;
- `ORPHANED_CONTROL`: CONTROL claims a physical attachment that cannot be located;
- `AMBIGUOUS`: conflicting potential owners or identities exist.

`LOGICAL_ONLY` is valid. Reconciliation MUST NOT create a worktree merely to make metadata symmetrical. `MATERIALIZED_DIRTY`, `MATERIALIZED_STALE`, `ORPHANED_PHYSICAL`, `ORPHANED_CONTROL`, and `AMBIGUOUS` are protected attachment states: automation MUST NOT reset, overwrite, relocate, condense, or delete them as cleanup.

**Tavall Work Item Linkage** is mandatory work-graph metadata. Every pull request body MUST include explicit links back to its corresponding Tavall tracking authorities:

- `QA Task:` Typed QA Task Board key or UUID (e.g. `orchestrator/<wave>/<worker-id>` or `github/<owner>/<repo>/issues/<n>`);
- `Issue:` GitHub Issue URL or reference (when backed by an issue);
- `Work Graph Node:` Specific Work Graph node identity;
- `Parent PR:` Explicit reference to parent pull request in the stack (or `None (<target>)`);
- `Staging PR:` Link to the persistent integration root PR for the repository;
- `Thread:` `<provider>:<thread-id>` using the canonical provider enum from `AGENT_ARCHITECTURE.md` §6 (for example `claude-code:<uuid>`, `human:<name>`, or `ci:<run-id>`);
- `Worktree:` `<repo>/<branch>` or `None (logical only)`;
- `Lease:` `<leaseId>` when a local worktree lease is held.

Commit messages may carry the same fields as trailers (`Thread: <provider>:<thread-id>`, optional `Worktree:` and `Lease:`). Merge and revert commits are exempt. The `Thread:`, `Worktree:`, and `Lease:` fields are introduced warn-only in the first release: validators and hooks report warnings, and the local `blocking` setting exists and defaults to `false`.

##### Canonical source identity

The exact work identity tuple is:

```text
repository
+ branch
+ exact commit SHA
+ pull request
+ parent pull request
```

Directory names, historical path conventions, branch-name patterns, timestamps, or process liveness are evidence only. They are never authoritative identity.

A canonical PR metadata document may evolve in storage shape, but it must preserve at least:

```json
{
  "schemaVersion": "tavall-pr:v1",
  "repository": "TavallStudios/example",
  "pullRequest": 123,
  "type": "FEATURE",
  "state": "PAUSED",
  "stateDetail": "Paused after execution limit; safe to resume.",
  "source": {
    "branch": "working/example",
    "headSha": "..."
  },
  "relations": {
    "parentPullRequest": 100,
    "stagingPullRequest": 50,
    "runtimePullRequest": 100,
    "developmentStagingPullRequest": null,
    "supersededBy": null
  },
  "callbacks": {
    "canonicalLaneId": "...",
    "laneHistory": [],
    "currentEnvironmentId": "...",
    "environmentHistory": [],
    "executor": {
      "environmentId": "...",
      "lastJobId": null,
      "lastOperationId": null
    },
    "work": {
      "attachmentState": "MATERIALIZED_SYNCED",
      "workPath": "...",
      "backingWorkPath": "...",
      "localHeadSha": "...",
      "remoteHeadSha": "...",
      "dirty": false
    }
  },
  "resume": {
    "currentTask": "...",
    "nextAction": "...",
    "blockers": [],
    "reason": "SESSION_LIMIT"
  }
}
```

The example is semantic, not a frozen serialization contract. Implementations may normalize or split storage when the current architecture has a better ownership boundary, but they must preserve the three axes, exact identity, relationships, histories, resume intent, and cleanup safety.

##### Bidirectional callbacks and reconciliation

PR/source metadata, Tavall Cloud lanes, immutable environment generations, execution jobs/operations, and physical workspaces form one graph. Reconciliation must make ownership traversable in both directions rather than maintaining disconnected lists that happen to contain similar strings.

- PR metadata callbacks identify repository, branch, exact SHA, parent PR, staging/runtime/development-staging owners, canonical lane, lane history, current environment, environment history, executor/job/operation evidence, and physical workspace when materialized.
- Lane metadata callbacks identify owning PR/source identities and environment generations.
- Environment metadata callbacks identify lane, PR, repository, branch, exact SHA, parent PR, and physical worktree when materialized.
- Workspace metadata callbacks identify owning PR, lane, environment, source identity, and executor evidence where appropriate.
- Executor/job/operation metadata callbacks identify the environment and PR/source identity that authorized execution.

Existing Tavall Cloud callback/index structures should be extended when they own these relationships; implementations should not create a parallel registry merely because migration data is untidy.

Reconciliation is metadata-first and non-destructive by default. It inventories authoritative GitHub PRs and branches, CONTROL lanes/environments, and physical shared worktrees; joins them by exact source identity; reads explicit PR lifecycle state; calculates attachment state; preserves lane/environment/executor history; updates safe callbacks; and emits conflicts as unresolved evidence. A dry-run/audit mode must exist before mutations that can affect physical state. Initial graph reconciliation MUST NOT perform mass deletion, condensation, reset, or relocation.

Age is not abandonment. `STOPPED` is not abandonment. No running executor is not abandonment. No physical worktree is not abandonment. Cleanup becomes eligible only after lifecycle intent is explicitly safe, protected attachment conditions are absent, source/history is preserved, and repository-specific retention rules permit it.

### 3.3 `main`

`main` is production and must normally:

- reject direct pushes from ordinary contributors;
- require pull requests for ordinary contributor changes;
- require independent approval or a current Owner Self-Review for pull-request changes;
- dismiss stale approvals after reviewable changes;
- require renewed accountable review after the latest reviewable push;
- require blocking conversations to be resolved;
- require configured checks unless an authorized owner records an override;
- block deletion and force pushes by ordinary contributors;
- restrict merges to trusted maintainers;
- preserve explicit owner bypass authority where stricter repository-specific rules do not prohibit it.

Direct owner changes should be surfaced for human review before the corresponding production deployment unless the owner explicitly overrides review.

### 3.4 Repository owner authority

Repository owner authority is determined by repository or organization access controls and is not enumerated in this public workflow.

When GitHub requires an explicit account or team for mechanical ownership, that assignment belongs in `.github/CODEOWNERS`, organization roles, repository permissions, ruleset bypass configuration, or an access-controlled operational record.

An authorized repository owner may, subject to stricter repository-specific synchronization rules:

- use Owner Self-Review for an authored pull request;
- merge an owner-authored pull request through an explicit ruleset bypass;
- commit or push directly to `main`;
- force-push shared branches when recovery or history repair genuinely requires it;
- bypass a failed or incomplete check while accepting the resulting risk;
- alter release scope;
- authorize production deployment.

Before rewriting shared history, an owner should, when practical, preserve the previous branch state, inspect the rewritten range, identify affected pull requests and branches, communicate the rewrite, and verify that contributors and automation can recover cleanly.

Owner authority exists to preserve operational control, not to force every owner action through ceremony that contributes no safety.

### 3.5 Hotfixes

A production hotfix should:

1. start from the current `main` state;
2. contain only the minimum safe correction;
3. use a pull request when that path remains useful and safe;
4. receive independent approval or Owner Self-Review when using a pull request;
5. run the checks available during the incident;
6. be reconciled into every affected open PR branch, staging state, or synchronization branch;
7. link an incident, blocker, or follow-up issue when work remains.

An authorized repository owner may apply the correction directly to `main` where repository-specific rules permit it. Urgency changes the size of the process, not whether engineering judgment exists.

## 4. Code review and pull-request flow

### Owner process rules (canonical)

**Accepted 2026-11-21 (owner directive, [issue #152](https://github.com/TavallStudios/tavall-docs/issues/152)); codified 2026-11-26:** these four rules are organization-wide. They apply to every Tavall repository, contributor, agent, automation, and owner workstream, and they are requirements rather than preferences. Each rule has one owning section below and a matching author-checklist item in Section 8.

| Rule | Requirement | Owner section |
| --- | --- | --- |
| **R1 — Every commit belongs to a pull request** | No commit lands on `main`, `staging`, a staging root, or any other shared branch except through a tracked pull request linked to its authorizing issue or task. | [Section 4.4](#44-pull-requests-are-working-branches) |
| **R2 — Ledger check before CI runs** | Hosted Tavall CI (`tavall-ci-gate`) is enqueued only after the exact SHA is verified as the current pull-request head, owned by an open pull request, and absent from the CI ledger as already queued, running, or passed. | [Section 4.11](#411-ci-ledger-preflight-before-hosted-ci) |
| **R3 — Staging fast path** | Working and staging pull requests are accepted on the cheap gate (`compilation` profile, or `build` where that is the repository's compilation profile, plus targeted local tests and real end-to-end evidence); full `all` CI is reserved for batched promotion, migrations/SQL, security, and artifact publication. | [Section 4.12](#412-staging-fast-path) |
| **R4 — Workers end tasks `MERGED` or `CLOSED`** | Every delegated or autonomous workstream terminates with its pull request explicitly `MERGED` or `CLOSED`, with the reason recorded on the linked issue and QA Task Board and no dangling branch or worktree. | [Section 4.13](#413-worker-task-completion-and-cleanup) |

### PR Flow: mandatory active staging ancestry

Every active normal pull request MUST always have a valid transitive path into an active Development Staging, Runtime, or Staging PR, continuing through every configured integration tier to one unambiguous active repository/release staging root. This includes feature, fix, architecture, infrastructure, agent, documentation, and dependency work, including Draft PRs and PRs that implement this policy. There is no staging-less grace period.

A valid path uses current open PRs, their actual base/head branches, and the repository's authoritative staging relationships. Branch naming, a body link, a historical merge, or stale manifest membership alone does not establish a valid path. A dependency child may target its parent's working branch; only the appropriate stack root needs direct staging attachment. Preserve dependency ordering and review boundaries rather than retargeting every child directly to staging.

For example:

```text
feature follow-up PR -> feature PR -> foundation PR
                     -> domain Development Staging PR
                     -> Runtime PR when applicable
                     -> repository/release or Combined Runtime Staging PR -> main
```

The final edge to `main` identifies the authorized promotion boundary. It does not exempt intermediate Development Staging or Runtime PRs from active upward ancestry or permit ordinary focused PRs to bypass staging.

#### Creation, update, and recovery

PR tooling and agents own resolving and validating staging ancestry as part of the PR operation. Humans must not need a second manual attachment ritual.

1. Resolve the authorized repository, existing same-scope PR, dependency parents, current exact heads, and correct active integration root before mutation. Reuse coherent existing work and reject conflicting active ownership or ambiguous staging destinations.
2. Ensure the correct persistent Draft integration PR and its upward ancestry first when missing, following repository authority. Do not create a replacement root merely because the existing root is inconvenient.
3. Create or update the focused PR and its staging membership as one recoverable workflow. Preserve the existing stack, record expected source and target heads, and fail closed if they change concurrently.
4. Re-read GitHub and authoritative staging state, verify the complete resulting ancestry and exact heads, and only then report success.

GitHub and staging storage are not one atomic database transaction. Tooling must persist operation identity, intended changes, completed effects, and a bounded retry or compensation plan before a multi-step mutation. Retries must resume idempotently without duplicate PRs or roots. A partial failure is incomplete and not accepted as a valid PR workflow; it must report the actual surviving PRs, branches, heads, and metadata, block integration/promotion, and repair or safely compensate immediately. Do not describe a partially created orphan as successful or leave it awaiting an unspecified future attachment pass. If recovery requires unavailable external authority, report that concrete blocker and retain durable recovery evidence.

Retarget, merge, close, rotate, supersede, and rebase operations must plan and preserve the ancestry of all affected descendants. Establish replacement ancestry before retiring a parent; revalidate after every transition. Never close a parent or delete a branch while active children still rely on it without completing their reconnection. Concurrent mutations require repository-scoped coordination and current-head guards rather than overwriting newer work.

#### Exact-head integration acceptance

Feature, Development Staging, Runtime, and repository/release Staging validation must identify their exact current heads, composition, execution result, and evidence. A head or composition change invalidates prior acceptance for the changed integration state and affected higher tiers. Run relevant integrated build, architecture, regression, and runtime checks at every changed staging tier. Passing child tests do not replace testing the composed head, and intended membership must not be reported as integrated until the current integration tree actually contains the accepted work.

GitHub is SCM, review, checks, and reporting. Tavall/local execution remains the authoritative build, test, and runtime execution surface according to repository policy; GitHub-hosted Actions are not the primary execution infrastructure. Publish truthful evidence for the exact source that ran. Distinguish source failures from provider, infrastructure, timeout, termination, stale-head, and missing-evidence failures.

Topology validation must detect orphan normal PRs and stack roots, orphan Development Staging or Runtime PRs, active staging branches without active staging PRs, cycles, incompatible or ambiguous roots, closed/superseded parents with active descendants, deleted PR references, stale metadata or head mismatches, incorrectly flattened dependency stacks, false integration membership, and stale acceptance. Ordinary PR creation and maintenance are valid only when these checks pass; explicitly authorized narrow exceptions remain attributable and reviewable under Section 11.

### 4.1 Before implementation

- Read `AGENTS.md`, this workflow, `CODE_ARCHITECTURE.md`, and relevant quality, design, progression, and operational documents.
- Search open and closed issues and pull requests for blockers, accepted directions, rejected approaches, overlapping work, and investigations.
- Inspect the existing implementation before proposing new classes or systems.
- Identify owning modules, expected tests, migration risk, failure behavior, rollback, and likely PR dependencies.
- Create or link an issue when the work crosses the issue threshold in Section 7.

### 4.2 During implementation

- Keep the change focused.
- Commit at meaningful working checkpoints.
- Push coherent checkpoints to the remote PR branch while work is ongoing.
- Avoid unrelated cleanup.
- Update linked issues and PR dependency metadata when evidence changes the direction.
- Keep tests and documentation with the behavior they explain.
- Treat generated code as untrusted until its APIs and behavior are verified.
- Extend established systems instead of creating parallel implementations.
- If new work depends on an unmerged PR, prefer an explicit stack over copying, reimplementing, or waiting solely to preserve a flat PR graph.

### 4.3 Before requesting review

The author must:

- review the complete diff;
- remove temporary logging, debug code, dead code, and accidental generated files;
- run relevant automated checks;
- perform required bot or manual verification;
- document untested paths honestly;
- synchronize with the target branch or parent PR and resolve obvious conflicts;
- update documentation and progression evidence when behavior changed;
- link issues accurately with `Closes #...`, `Fixes #...`, or `Refs #...`;
- identify stacked parents or children and any required merge order.

Use `Closes` or `Fixes` only when the pull request fully resolves the issue. Use `Refs` when the work contributes without completing it.

#### 4.3.1 Review evidence and media proof

Every Tavall Git/PR operation evaluates review-evidence applicability through the Tavall PR Workflow Agent. Read-only Git inspection without a reviewable change can record NOT_APPLICABLE with a reason; it does not post unrelated comments. Before claiming PR work ready, complete the evidence step or record the concrete publication blocker.

For changed UI, browser journeys, video/media behavior or other visually observable functions, the PR must carry relevant recordings and screenshots when the authorized execution can produce them. Prefer a recording showing the real interaction/lifecycle; a static screenshot or a test count alone does not establish the behavior. Backend, tooling and documentation work use appropriate logs, reports, structured receipts or other artifacts; do not manufacture irrelevant videos just to check a box.

Live mode is the default evidence path for deployed, visually observable surfaces. The review-evidence tool's `live_capture` runs a committed flow spec as a scripted user journey against a deployed URL, recording one video plus desktop and mobile screenshots of every step, then publishes through the same manifest flow. Two triggers:

- **PR readiness for UI changes:** run the affected product journey against the preview/staging URL before claiming readiness; record the preview URL, tested head and artifact commit.
- **Post-deploy:** after CI/CD propagation completes and health passes, run the affected journey against production and publish on the owning issue or PR; a failed or partial deploy is a blocker, not evidence.

Each product journey has one committed flow spec; add one spec per journey rather than parallel capture systems. Live capture covers public, login-free pages only unless the owner supplies a test-account session by reference, and never records secrets, sessions, CSRF state or private traces.

Review evidence must:

- appear in a clearly labeled PR body section or maintained PR comment, linked to durable artifacts;
- identify the exact tested source commit(s), current PR head, artifact commit/run/storage identity and result;
- describe the scenario, expected/observed behavior and desktop/mobile/provider/runtime scope where applicable;
- distinguish fixture/mock/provider-double checks from real provider and deployed acceptance;
- identify missing, stale, failed or unrun paths rather than presenting them as successful proof;
- retain immutable asset links and hashes where available; a source/head change marks affected evidence stale until revalidated;
- exclude credentials, provider tokens and private production session/CSRF state. Do not blindly publish browser traces or credential-filled sign-in recordings;
- reuse owning evidence storage, Tavall CI/Cloud artifacts and existing GitHub/SCM transport, without introducing a second evidence service or persistent GitHub Actions workflow.

Use supported native GitHub media attachments when the available authenticated tool can create them. Otherwise commit appropriate sanitized media to the owning evidence directory or publish it through an approved durable artifact store, then link the exact version from the PR. Clearly record LINKED versus NATIVE_ATTACHMENT; a repository link must not be described as a native upload. Local-only paths are not sufficient PR evidence. Verify each remote artifact/link and re-fetch the posted PR section/comment before claiming publication.

The Agent-owned review-evidence tool validates manifests, prepares the review section and publishes/updates a bounded PR or issue comment through existing GitHub tools/CLI. Retries update the same evidence block instead of adding duplicate comments. Cross-repository PRs may refer to shared evidence in its owning repository, naming the consumer scope and tested source graph. Captured media does not replace required architecture, persistence, regression, CI, product authorization or promotion checks.

#### 4.3.2 PR output schema per output type

Every PR body declares one PR output type and carries that type's sections and evidence keys (owner direction 2026-12-13). Tavall Lint rule `pr.output-schema-by-type` enforces it. The output type says what evidence the change needs. It is separate from the graph **PR Type** (`FEATURE`, `STAGING`, and so on) in Section 3.2.

- Declare the output type on its own line: `PR-Output-Type: <type>`.
- Sections are `##` headings; evidence keys are `- key: value` lines with real values, not `TODO`, `TBD`, `n/a` or `<...>` placeholders.
- `tested-head` is the exact 40-character commit that the evidence covers.

| PR output type | Required sections | Required evidence keys |
|---|---|---|
| `ui-frontend` | Summary, Changes, Tests, Visual verification | `tested-head`, `preview-url`, `layout-geometry`, `vision-inspection` |
| `backend-service` | Summary, Changes, Tests | `tested-head`, `test-command`, `test-result`, `regression-baseline` |
| `infrastructure-deploy` | Summary, Changes, Deployment, Rollback | `tested-head`, `target-environment`, `health-check`, `rollback-plan` |
| `docs-rules` | Summary, Changes, Validation | `tested-head`, `validation-command`, `validation-result` |
| `carrier-promotion` | Summary, Carried PRs, Integration | `tested-head`, `carried-prs`, `source-tree`, `integration-result` |

- A PR whose diff touches a UI path is checked as `ui-frontend` as well, whatever its declared output type. UI paths extend the `pr-media-lint` classification: markup and style files anywhere, scripts under `src/main` or a frontend folder, `*Page*` classes and templates.
- Mixed PRs declare the output type of their riskiest change; split them when the schemas conflict.

#### 4.3.3 Visual verification of PR photos

Screenshots are evidence only after someone has checked them. Saving or printing them is not enough (owner direction 2026-12-13, after an overlapping-card and horizontal-scrollbar defect shipped with screenshots attached). Tavall Lint rule `pr.inline-photo-visual-verification` enforces it for every UI PR.

- **Inline photos:** embed each screenshot in the PR body or evidence comment with Markdown `![Desktop 1440x900](https://example.org/desktop.png)` or `<img>`. A link-only list does not count. Do not use local paths such as `/home/`, `/tmp/` or `file://`.
- **Viewports:** cover desktop (≥ 1280 px wide, default 1440×900) and mobile (≤ 480 px wide, default 390×844). Name the viewport in the alt text or file name.
- **Layout geometry:** measure each captured page in the browser and record `- layout-geometry: overflow=0 overlap=0`. `overflow` counts the page or card containers that scroll horizontally (`scrollWidth > clientWidth`). `overlap` counts text boxes whose bounding rectangles intersect.
- **Vision inspection:** a reviewer, either an agent with an image-reading tool or a human, opens every inline photo and records `- vision-inspection: PASS <photo file names>`. The line names every embedded photo. The reviewer looks for overlapping text, clipping, scrollbars, missing content and broken layout.
- **Any defect blocks merge:** a non-zero geometry count or a `FAIL` inspection blocks the PR. Fix the layout, capture again and verify again. Never re-label a defect as known or passing.
- A `media-exempt: <reason>` line is valid only for a UI-path change with no visible impact.

#### 4.3.4 Portable Workflow visual output

- `output.html-visual-first-class` requires self-contained, responsive dark HTML with accessible labels. Embed assets locally. Remove broken links, raw paths and placeholders before preview or publication.
- `output.atlas-before-after-required` requires labeled Before and After graph panels whenever a run changes `TAVALL_UNIFIED_ATLAS.html` or `atlas-data.json`.
- `output.image-html-carousel-required` groups two or more screenshots into a captioned carousel with accessible previous and next buttons, arrow keys, a live counter, thumbnails and zoom.
- `output.workflow-output-point-contract` checks optional `output_points` arrays. Give each point a unique `id`, a `kind`, a `title`, a renderer `template` (use `html` for visual output), and nonempty `hooks`, `lintRules` and `requiredSections` arrays. Reference hook IDs in the same release. Match the slot with `data-tavall-output-point`.
- `output.t3-chat-navigable-html-images` requires that whenever an agent outputs images or screenshots in T3 chat (or any HTML-capable chat surface), every image is presented inside a single navigable, self-contained HTML document via `html_preview` + `html_render` (marked with `data-tavall-t3-navigable`, transparent root background, T3 theme CSS variables `var(--foreground)` / `var(--border)`, fluid widths, interactive carousel + lightbox `<dialog>`, and tabs when multiple groups exist) rather than raw paths or static Markdown image dumps.
- Run `scripts/ci/render_visual_output.py --title Review --image one.png --image two.png --atlas-before old.svg --atlas-after new.svg --metrics 12 16 --output-point review -o report.html` (or pass `--t3-navigable` for T3 `html_render` output). Supply static markup without scripts or remote references.
- Run `scripts/ci/check_html_output.py report.html --manifest tavall-workflow.json --output-point review --changed atlas-data.json`. Repeat `--changed` per path. For shadow lint, supply `TAVALL_HTML_OUTPUT` and newline-separated `TAVALL_CHANGED_FILES`. Verify the rendered geometry and inline photos under §4.3.3.


### 4.4 Pull requests are working branches

Treat pull requests as durable branches with review metadata attached, not as paperwork created only after implementation is complete.

**R1 — Every commit belongs to a pull request.** No commit reaches `main`, `staging`, a staging root, or any other shared branch except through a tracked pull request that is linked to its authorizing issue or Tavall task. Open the pull request (a draft is fine) when you push the first commit of a working branch, so every pushed commit is visible, reviewable, and linked to its authorizing work item from the start. Creating a branch from an existing commit adds no commit and needs no pull request of its own.

R1 binds agents, automation, and owners as well as contributors. The authorized owner direct commit under Section 3.4 and the owner hotfix under Section 3.5 are the narrow, explicitly attributable exceptions: the pushed change is still surfaced for review, its authorizing issue records why the direct path was used, and any work the commit leaves open is carried by a pull request rather than by further unreviewed commits. An owner commit is not precedent for ordinary contributors or automation, and an unreviewed direct commit to `main` or `staging` outside those exceptions is a policy violation, not a shortcut.

#### Open-PR scale

Tavall repositories may have tens, hundreds, or eventually more open pull requests when development volume justifies it. Do not invent a low global PR-count ceiling and do not pause unrelated PR creation because another area is being reconciled.

Scale is managed by making each PR legible:

- clear scope and ownership;
- accurate base branch;
- explicit parent and child relationships for stacks;
- current validation status;
- linked issues and design decisions;
- valid transitive active staging ancestry and current composition metadata;
- supersession or conflict metadata when another PR changes its assumptions.

The goal is not a small PR list. The goal is a truthful dependency graph.

#### Existing PR reuse

If a PR already represents the intended scope, continue using it.

Do not create `v2`, `replacement`, `fixed`, or similarly redundant PRs merely because:

- the implementation needs substantial repair;
- architecture changed underneath it;
- another agent takes over the work;
- validation failed;
- the branch needs a rebase or retarget;
- the work spent time in draft state.

Create a new PR when there is a genuinely separate work boundary, a useful independent review boundary, a new stack layer, or the existing branch is intentionally abandoned or unrecoverable.

#### No global reconciliation freeze

Reconciliation does not impose an organization-wide new-PR freeze.

Before opening or extending a PR, inspect relevant active work. Then choose the correct relationship:

- **independent:** keep the PR parallel;
- **dependent:** stack it on the required parent PR;
- **overlapping:** reconcile shared code or scope explicitly;
- **superseded:** close or redirect the obsolete PR with an explanation;
- **same scope:** continue the existing PR instead of duplicating it.

A reconciliation process may temporarily block edits, retargeting, or promotion for the specific PRs it owns while rewriting or validating their relationship. That lock is local to the affected graph, not a global stop-the-world mutex for Tavall development. Civilization has suffered enough global locks already.

### 4.5 Stacked pull requests

Stacking is a first-class workflow, not an exception to apologize for.

Use a stack when one reviewable change logically depends on another unmerged change and waiting for the parent would unnecessarily serialize development.

A typical stack is:

```text
active Development Staging/Runtime/Staging PR branch
└── PR A: architecture/foundation
    └── PR B: behavior using PR A
        └── PR C: follow-up or integration using PR B
```

Mechanically, the child PR targets the parent PR's branch. The PR body and staging state should name the relationship and expected merge order.

When a parent merges:

1. update the child branch from the parent's new destination;
2. retarget the child PR to the appropriate active parent or Development Staging/Runtime/Staging PR branch, preserving its path to the repository/release staging root;
3. verify that the child diff now contains only its intended changes;
4. rerun affected validation;
5. update the staging file or dependency metadata;
6. continue using the same child PR.

Do not flatten a stack by duplicating parent commits into unrelated branches when Git ancestry can express the dependency directly.

Do not merge a child into its parent merely to make the graph disappear unless consolidation is intentionally the better review boundary.

#### Stacking examples

**Architecture before behavior**

```text
PR A: change the unified-JAR/module packaging boundary
PR B: FFA behavior work that must use the new runtime/package boundary

PR B targets PR A's branch.
```

The behavior PR should not continue implementing against an architecture already being replaced, and it should not duplicate the architecture work. It stacks on the architecture PR, keeps its own behavior diff reviewable, and retargets after PR A merges.

**Foundation plus feature plus tests**

```text
PR A: introduce an API or domain model
PR B: implement a feature using that API
PR C: add broad integration or runtime validation that needs both
```

All three can progress simultaneously. Reviewers can inspect each layer independently while staging state records that PR C is not promotable until A and B are reconciled.

**Parallel independent work**

```text
PR A: website commerce UI
PR B: tournament scheduler
PR C: analytics ingestion
```

If they do not depend on one another, they remain parallel. A reconciliation run in the tournament graph is not a reason to forbid the commerce or analytics PRs from existing.

**Architecture changes under an existing PR**

```text
Existing PR B was authored against old architecture.
New PR A establishes the accepted replacement architecture.
```

Prefer rebasing or retargeting PR B onto PR A, repairing B in place, and preserving its issue/review/history context. Do not automatically close B and manufacture another PR that represents the same work.

### 4.6 GitHub review readiness

GitHub Draft/ready-for-review status is a review-presentation signal. It is separate from the Tavall PR lifecycle state defined in Section 3.2. A PR may, for example, be lifecycle `PAUSED` while GitHub still shows it as Draft, or lifecycle `REVIEW_READY` when it is moved out of Draft.

Keep a pull request in **Draft** while implementation, validation, dependency reconciliation, or its description is incomplete.

Mark it ready only when its current scope is complete, the author reviewed the diff, validation is recorded, risks and gaps are disclosed, documentation is current, dependency state is accurate, and the change is reasonably reviewable as one coherent boundary.

During a user-authorized fix-and-merge campaign, an incomplete readiness item is an intermediate work state. Continue repairing the in-scope source, dependencies, local checks, Tavall CI/Bot path, and documentation. Do not return a status-only list of merge gates while authorized repairs remain actionable. Once exact-head `REQUIRED_ALL` PASS and documented work-graph metadata are achieved, the PR is merge-ready: merge immediately into its authorized integration target. Draft status does not prevent an authorized merge: if the normal GitHub merge endpoint rejects the PR only because it is Draft, use the repository-permitted ordinary merge-commit path after exact-head checks. No PR may pause or remain unmerged waiting on a human review gate. Verify GitHub records the PR as merged. Before any transition that could trigger automatic review, disable Codex automatic Code Review in both personal preferences and that repository's Codex settings.

Large coherent systems are allowed. Do not split one system into artificial fragments merely to satisfy an arbitrary line-count preference.

#### Pull request attribution and review assignment

Pull requests created by Tavall automation, ChatGPT, Codex, or another bot must preserve both human ownership and machine contribution instead of letting GitHub's single-opener field erase who actually did the work.

- Attribute `tjXJNOOBIE` as the human owner/requester on Tavall pull requests created on their behalf.
- Attribute every bot or automation that materially authored implementation, documentation, tests, commits, or the pull-request change set.
- GitHub exposes only one pull-request opener. Additional authors or contributors must therefore be named in the pull-request body, and real commit-level co-authorship should use `Co-authored-by:` trailers when an attributable commit identity is available.
- Do not list passive integrations, linkback bots, or status-only automation as authors when they did not materially produce the change.
- Request `tjXJNOOBIE` as a reviewer when they are not the pull-request author. GitHub does not permit an author to review or approve their own pull request, so an owner-authored pull request uses the Owner Self-Review path instead of a fake self-review request.
- Do not request or trigger Codex GitHub Code Review for Tavall PRs. Keep Automatic review disabled in personal preferences and in each connected Tavall repository's Codex settings. Use the Tavall PR Review Agent ROLE for the review pass and the exact-head Tavall CI/GitHub Bot checks for automated acceptance. Keep the GitHub connection available for repository and Check operations.

### 4.7 Accountable review and continuous feedback

Review is continuous and advisory; exact-head integration validation (`REQUIRED_ALL` PASS) and documented metadata govern merge readiness. PRs do not block awaiting human review gates.

Reviewers evaluate:

- correctness against requested behavior;
- compatibility with `CODE_ARCHITECTURE.md` and relevant quality documents;
- system ownership and duplicate-system risk;
- stack and dependency correctness;
- failure and recovery behavior;
- persistence and migration safety;
- concurrency and lifecycle behavior;
- permission and security boundaries;
- performance and operational impact;
- logging and audit behavior;
- test quality and missing validation;
- naming and maintainability;
- unrelated work hidden in the diff;
- fabricated APIs or shallow assumptions in generated code.

Independent approval means the reviewer accepts responsibility for the reviewed state. It is not a ceremonial green button awarded because the diff projected confidence.

Owner Self-Review uses this pull-request comment:

```text
Owner Self-Review

Scope:
- What is being promoted.

Validation:
- Checks, tests, harnesses, and manual verification actually completed.

Untested:
- Known validation not performed.

Risks:
- Material production, data, security, migration, or operational risks.

Rollback:
- Exact revert or recovery approach.

Decision:
- Ready for merge on the current reviewed pull-request state.
```

GitHub records the pull-request head and change history. Contributors are not required to manually locate and paste a commit SHA into the review record. A later reviewable change invalidates the Owner Self-Review.

### 4.8 Changes after review

Review is required again when new commits alter executable or operational behavior, conflict resolution changes the diff, a rebase or stack collapse introduces meaningful changes, generated files or dependency locks change, migration or deployment instructions change, scope expands, or automated fixes modify the implementation.

Approval applies to the current reviewable state, not an older and more emotionally convenient diff.

### 4.9 Automated review and `AGENTS.md`

Automatic Codex GitHub Code Review is disabled for Tavall PRs by user preference. Do not enable it and do not add an `@codex review` request. The Tavall PR Review Agent ROLE handles the in-context review pass. Repository-owned local checks and Tavall CI/GitHub Bot Checks provide exact-source validation; GitHub Actions are not used for this workflow.

Keep the GitHub connection available for source and Check operations. A review preference does not require removing repository access.

When Codex authors or pushes a correction, that correction becomes a new reviewable change and invalidates stale human or owner review.

When Codex is implementing work on an existing PR, it must push coherent commits to that PR branch as it works rather than preserving meaningful progress only in uncommitted local state. This keeps the PR usable as the work ledger and lets other agents inspect, stack on, reconcile with, or continue the exact GitHub-visible state.

Repository-level `AGENTS.md` should link this workflow, `CODE_ARCHITECTURE.md`, relevant quality documents, and owning system documents. Its review guidance should direct Codex to flag meaningful risks involving runtime failures, lifecycle and concurrency defects, unsafe platform APIs, dependency incompatibility, persistence and cache consistency, permissions and trust boundaries, cross-service state, resource leaks, hot paths, duplicated systems, unsafe defaults, missing tests, fabricated APIs, incomplete rollback or logging, and incorrect stack relationships.

Each meaningful automated finding should include severity, affected code, a realistic failure scenario, why it matters, and a concrete correction. Speculative formatting preferences are not defects unless they create a real correctness, compatibility, or maintainability problem.

### 4.10 Merge guidance

- Preserve a PR's branch and identity while its scope remains active; do not replace it merely to obtain cleaner history.
- Use squash merge when intermediate history has no long-term value and squashing does not obscure a stack relationship that still matters.
- Preserve meaningful working commits when their history is intentional.
- Use a merge commit when preserving an integration, release, or stack boundary is useful.
- For stacked PRs, merge the parent first unless an intentional consolidation changes the review boundary.
- After a parent merges, rebase or update and retarget its children, verify their diffs, and continue using the same child PRs.
- Delete merged working branches unless intentionally retained.
- Do not rewrite shared branch history without coordination.
- Repository-specific synchronization workflows take precedence for mirrored public modules.
- Authorized owners retain final merge-method discretion.

For a user-authorized fix-and-merge campaign, conflicts, Draft status, absent hosted TCI, stale blocker records, and missing checks are active work states, not reasons to stop. Refresh current remote PR heads, parent refs, and check state before deciding what remains. After each merge, reconcile `.tavallai` and ledger state to GitHub; superseded blocker text is historical evidence and does not override current user authorization.

Use repository-local exact-source checks, GitHub Actions CI runs (when enabled within repository limits), and Tavall CI / Tavall GitHub Bot typed receipts as the merge evidence surface. When the exact-head compile-and-package gate and risk-selected change-impact checks pass and the target branch rules permit merge, continue even if hosted Tavall CI or CONTROL execution is unavailable. Standing merge authorization applies: merge directly once exact-head required receipts pass and PR metadata is valid. Do not solicit a second confirmation, pause for human review approval, or create artificial blockers. Keep a Draft PR Draft while repairing; do not mark it Ready just to trigger a merge or review. A merge API response that rejects only Draft status is not a stopping condition: push an ordinary two-parent merge commit to the authorized target using the repository's permitted owner path, then confirm the PR's merged state and exact merge commit on GitHub. A conflict, stale base, stale check, or absent check similarly starts another repair pass; do not hand the user a “merge blockers” list while an authorized repair path remains available. Preserve branch protections and use only repository-permitted merge paths.

### 4.11 CI ledger preflight before hosted CI

**R2 — Ledger check before CI runs.** Hosted Tavall CI (`tavall-ci-gate`) is bounded shared capacity, so it is never requested speculatively. Every request is preceded by a preflight against freshly read GitHub state and the Tavall CI ledger, and all four results must hold:

1. **Current pull-request head.** Re-read the pull request and confirm the SHA about to be validated is exactly its current head. A head that moved since planning is superseded: validate the new head, never the stale one. A superseded SHA, a local `HEAD` that differs from the remote pull-request head, or local uncommitted state is never enqueued.
2. **Open pull-request ownership.** The SHA must belong to a pull request that is currently open and is not merged, closed, or superseded. A pushed commit with no open pull request is an R1 defect: establish or attach the pull request first.
3. **Ledger deduplication.** Read the ledger and evidence records for that repository, exact SHA, and check context (the requested `--profile`). Do not enqueue when an entry is already queued, running, or `PASS` for the same profile. Re-request only when the head changed, when existing evidence covers a strictly weaker profile than the guarantee now required, or after a genuine failure has been repaired.
4. **Full-CI capacity.** Full-profile hosted CI is additionally bounded by the canonical 24-hour full-CI quota. Never spend it on a duplicate or speculative run; batch pending work into the next authorized promotion wave (Section 4.12) and record the ledger entry consumed and the remaining capacity on the pull request or linked task.

A preflight that cannot read the ledger is a gap, not an authorization: report the concrete gap, fail closed for the full profile, and use the local exact-source surface when a scoped guarantee is still obtainable. Whatever actually runs, record the CI request and evidence identity on the pull request so GitHub and the ledger describe the same execution.

### 4.12 Staging fast path

**R3 — Staging fast path.** Working-branch and staging pull requests are accepted on the cheapest gate that still gives the required guarantee, which keeps hosted full CI available for the cases that genuinely need it.

At its exact current head, a working, staging, or routine `main` pull request uses the Factory/Git risk-selected path:

- the repository's compile-and-package gate (in `tavall-docs`, `scripts/ci/verify build` or `scripts/ci/verify all`);
- targeted checks selected by the Factory/Git change-impact and risk map for security/authentication, money/state, migrations/data safety, public contracts, and known regressions (no test-per-class mandate, no arbitrary test-count threshold, and no blanket full-suite requirement);
- a runtime reload or live end-to-end check only when the changed user/runtime behavior requires that live guarantee;
- typed durable receipts bound to the exact commit SHA (a separate `TAVALL-VERIFIED <sha7>` comment is optional when the typed receipt already carries the result);
- a completed ledger preflight (Section 4.11) for hosted Tavall CI requests, or an eligible GitHub Actions CI run when combining CI capacity across repositories.

Broader composed (`L4`) validation is reserved for affected build/CI/CD definitions, dependency locks or Gradle composition, database migrations and SQL, security/authentication, and mapped public contracts that require composed integration verification. [CI_CD.md](CI_CD.md) and [TAVALL_AUTONOMOUS_CI_CD_POLICY.html](TAVALL_AUTONOMOUS_CI_CD_POLICY.html) own the verification ladder, the affected-module graph, and autonomous promotion semantics.

The fast path shortens validation, not accountability. Staging ancestry, exact-head identity, pull-request metadata, accountable review, and truthful evidence are unchanged, and every new push invalidates fast-path evidence for its head. A pull request that needs the full rung states why, and a pull request that claims the fast path shows its evidence.

A hosted CI or infrastructure blocker is a bounded worker problem, not a stop for unrelated product work: the orchestrator continues product milestones in parallel and records any genuinely blocked milestone as an owner-visible blocker note, as owned by [AGENT_ARCHITECTURE.md §9 rule 11](AGENT_ARCHITECTURE.md#9-orchestration-model-concurrency-escalation-and-review-authority) and [WORK_TRACKING.md](WORK_TRACKING.md).

### 4.13 Worker task completion and cleanup

**R4 — Workers end tasks `MERGED` or `CLOSED`.** A delegated or autonomous workstream is not a place to park work. Every worker task — subagent, delegated task, review or CI worker, or any autonomous development workstream — terminates with its pull request in exactly one terminal outcome:

- **`MERGED`**: integrated into its authorized target, with GitHub's recorded merged state and exact merge commit verified; or
- **`CLOSED`**: explicitly discontinued with a recorded reason — `SUPERSEDED` (naming the replacement pull request), `ABANDONED`, duplicate scope, or restructure — mapped to the PR State values in Section 3.2.

Terminating correctly means:

- the linked issue and its QA Task Board task record the terminal outcome, and a close records its reason;
- no branch, worktree, or local commit is left dangling: merged and closed branches are deleted or intentionally retained and recorded, merged and closed worktrees are removed, and any remaining physical workspace is recorded as `LOGICAL_ONLY` instead of surviving as an unowned directory;
- the worker reports what actually happened — the exact commits tested, the CI evidence consumed, what is merged, and what was closed and why.

A worker that cannot reach `MERGED` reports the concrete blocker, sets the pull-request lifecycle to `PAUSED` or `BLOCKED` under Section 3.2, records the reason and next action, and hands the work back to the Orchestrator. It must never return silently with an open pull request, an unreported close, or a worktree nobody owns.

## 5. Git hygiene

### 5.1 Atomic commits

Each commit represents one understandable change. It should contain related code, tests, and documentation, remain reviewable within its coherent boundary, leave the branch usable or document an intentional intermediate state, and be revertible without unrelated work.

Avoid mixing formatting with behavior changes, unrelated refactors with features, dependency upgrades with unrelated work, separate fixes without a shared boundary, or generated output without its source or explanation.

Atomic does not mean artificially tiny. A commit may be large when one coherent system boundary genuinely requires it.

### 5.2 Commit messages and pull-request titles

Every commit subject **and** every pull-request title uses the same typed capitalized format. The subject line is one or more typed lines:

```text
Type: Capitalized concise action
```

Commits continue to use the structured body after the subject:

```text
Type: Capitalized concise action

Reason:
- Why the change is needed.

Changes:
- What changed.

Validation:
- What was run or inspected.
```

The exact canonical allowed type prefixes are:

- `Build`
- `Added`
- `Changed`
- `Removed`
- `Fixed`
- `Refactor`
- `Clean`
- `Test`
- `Docs`
- `License`
- `TODO`
- `Misc`

No other type prefix is allowed, and no new type may be introduced by convention drift; this list is the single organization-wide canonical list. `Meta` is not an allowed type.

Multiple typed subject lines may appear when every line describes the same coherent boundary.

The same grammar applies to pull-request titles: a PR title is exactly `Type: Capitalized concise action` using one allowed type prefix (for example `Changed: Codify and enforce typed capitalized commit and PR title format (Refs #164)`). This applies to feature, fix, staging, integration, and documentation PRs alike; merge and revert commits remain governed by the exemptions below.

Prohibited on both commit subjects and PR titles:

- lowercase Conventional Commit prefixes, with or without scopes — `feat:`, `feat(ui):`, `fix:`, `chore:`, `docs:`, `refactor:`, `test:`, `ci:`, `perf:`, `style:`, `revert:`, and any other lowercase prefix;
- untyped subjects, such as `Update README`, `WIP`, or any line lacking an allowed `Type:` prefix;
- untyped catch-all commits that bundle unrelated multi-file work under one vague line. Split unrelated systems into separate typed commits per Section 5.1; a broad change spanning one coherent system keeps its true type (`Changed:`, `Refactor:`, ...) instead of an untyped or vague catch-all;
- vague subjects such as `Update`, `Changes`, `Stuff`, `Fix`, `Final`, or `WIP`.

Git-generated subjects are exempt because Git and GitHub create them mechanically:

- merge-commit subjects such as `Merge pull request #123 from owner/branch`;
- revert subjects such as `Revert "Original typed subject"`.

Examples:

```text
Changed: Codify and enforce typed capitalized commit and PR title format (Refs #164)   # good commit and PR title
Fixed: Reject lowercase conventional prefixes in the commit-format validator            # good
Docs: Document executor ownership roles for Linux users                                # good

feat: add commit format validator                                                      # bad: lowercase conventional prefix
chore(deps): bump gradle                                                               # bad: lowercase conventional prefix
Update README and fix CI and refactor cache layer                                      # bad: untyped catch-all bundling unrelated work
Changed: stuff                                                                         # bad: vague subject
```

Subject and title rules:

- Use `Type: Action`, not Conventional Commit syntax.
- Capitalize the first word after the colon.
- Describe the result, not the act of editing files.
- Use `Refactor`, not the legacy misspelling `Refractor`, for new commits.
- State validation truthfully. Use `Not run: <reason>` when validation was not performed.

Enforcement is provider-neutral. Every Tavall implementation and review surface applies the same format — Codex, Claude, Gemini/Antigravity, DeepAI, OpenCode, and any other agent or automation — and GitHub PR review gates reject non-conforming PR titles. The deterministic validator `scripts/ci/check_commit_format.py` (unit-tested by `scripts/ci/test_commit_format.py` and wired into `.tavallci/scripts/docs-quality.sh`) validates single subjects (`--subject`), PR titles (`--pr-title`), and whole commit ranges (`--git-range <base>..<head>`, with merge/revert exemptions applied) against this exact grammar. Historical commits on `main` that predate this rule are not rewritten retroactively; new commits and PR titles must conform.

### 5.3 Working tree discipline

Before committing, inspect `git status` and the staged diff, stage only intended files, verify the branch, remove temporary artifacts, confirm environment files are ignored, check line-ending churn, and verify that no secrets or sensitive data are included.

Never commit API keys, tokens, passwords, private keys, production credentials, unredacted user data, sensitive database dumps, or local-only environment state.

If a secret reaches Git history, rotate and invalidate it. Deleting the visible line is not remediation. It is putting a blanket over a fire.

### 5.4 Synchronization, reconciliation, and history

Update local knowledge of target branches and relevant open PRs before significant work. Use fast-forward pulls where possible. Rebase personal working branches when it improves clarity. Never rewrite a branch other contributors or synchronization automation use without coordination.

Reconciliation is graph maintenance: determine whether active PRs are independent, dependent, overlapping, superseded, or instances of the same scope. Preserve useful PR history and review context while correcting bases and dependencies.

Use `--force-with-lease` when force-pushing a personal branch. Force pushes to shared staging, synchronization, or production branches follow repository-specific rules and owner authority.

### 5.5 Scope control

Do not make unrelated drive-by changes. Leave unrelated work unchanged, record it in an issue when it meets the threshold, and handle it separately. A small cleanup may remain only when it directly supports the current change and does not obscure review.

### 5.6 AI-assisted work

The human contributor remains responsible for every committed line regardless of who or what typed it.

Provide relevant repository documents, active PR relationships, and issues; require repository discovery; verify referenced APIs and dependencies; run tests rather than trusting generated claims; inspect the complete diff; disclose uncertainty; treat AI-authored fixes as new reviewable changes; preserve established architecture and ownership; and push meaningful progress to GitHub instead of leaving it trapped in a local-only working copy.

## 6. Production promotion and deployment

[CI_CD.md](CI_CD.md) and [Autonomous Factory Merge and Production Promotion](TAVALL_AUTONOMOUS_CI_CD_POLICY.html) own CI execution, exact-source evidence, immutable artifact identity, delivery validation, and standing autonomous production-promotion semantics. This workflow owns the Git, staging, and source-promotion path that carries validated work toward those CI/CD boundaries.

Before merging:

- [ ] The target and source branches are correct.
- [ ] Stack parents are merged, included, or intentionally promoted together.
- [ ] Staging files or manifests reflect the intended integration state when used by the repository.
- [ ] Exact-head compile-and-package and risk-selected change-impact checks pass (or an authorized owner override is documented).
- [ ] Blocking conversations are resolved and issues/PRs are linked.
- [ ] Migration, configuration, rollback, and post-deployment checks are recorded when applicable.

### 6.1 Autonomous typed Tavall CI/CD promotion

Under the 2026-12-07 owner standing authorization, registered Tavall automation may promote routine exact-head candidates merged to `main` through typed Tavall CI/CD (`plan`, `apply`, `verify`, `promote`) without waiting for a separate per-release human click, provided every guardrail holds:

- [ ] The exact source SHA and immutable artifact digest match the passing CI/CD receipts.
- [ ] A registered acting identity and explicit deployment target are recorded.
- [ ] The configured backup is captured or a verified no-backup classification is recorded.
- [ ] Target-specific readiness and health checks pass and a known-good rollback candidate is retained.
- [ ] No destructive data mutation or action outside existing spend/authority grants is included without its own explicit authorization.

Stop immediately and roll back when configured recovery rules permit if any required receipt is missing, stale, or mismatched, the acting identity is unavailable, readiness/health fails, or an unsafe migration/state condition appears.

## 7. GitHub Issues as engineering context

Issues are a durable engineering record, not merely a task list.

Create or update an issue when a challenge blocks progress, may change architecture, exposes a limitation, requires investigation, affects multiple systems, creates production or security risk, records a temporary compromise, has important tradeoffs, or cannot be responsibly explained only in a commit or pull request.

Do not create issues for every tiny task, routine formatting change, temporary note, or trivial correction fully explained by one small pull request.

When an issue is warranted, use exactly one uppercase **issue-title prefix** from [Work Graph §4](WORK_TRACKING.md#4-github-issue-types-and-priority): `TODO:`, `BUG:`, `IDEA:`, `RESEARCH:`, or `OTHER:`. This parallels the existing PR-title and branch-prefix conventions. Features, tasks and parent initiatives all use `TODO:`; relationships, priority and acceptance remain separate. Deduplicate, then read back the **title**. Native GitHub Issue Types are not required and must not block or be changed just to apply a prefix.

Direction-setting issues should document summary, current behavior, why it matters, evidence, constraints, options, current direction, acceptance criteria, related work, and AI implementation context.

Record rejected approaches, link implementation work, and close issues only when acceptance criteria are satisfied.

## 8. Author checklist

- [ ] Branch and target are correct.
- [ ] Existing PRs were checked for same-scope or dependency relationships.
- [ ] Existing same-scope PR was reused instead of duplicated.
- [ ] Stack parent/child relationships are explicit when applicable.
- [ ] Every active normal PR has valid transitive ancestry to an active repository/release staging root; any manifests match the current graph and exact heads.
- [ ] PR Type, PR State, and Execution Attachment State are not conflated when graph metadata is present or reconciled.
- [ ] Ambiguous legacy work is preserved as `NEEDS_RECONCILIATION` rather than inferred abandoned or superseded.
- [ ] Every changed integration tier has its own exact-head validation; child acceptance is not substituted for integrated acceptance.
- [ ] Complete diff was self-reviewed.
- [ ] Scope is focused.
- [ ] Relevant issues, architecture, and quality documents were reviewed.
- [ ] Tests and checks were actually run and recorded.
- [ ] Manual or bot verification is documented where required.
- [ ] Gaps, configuration, migration, rollback, and recovery are documented.
- [ ] No secrets or accidental artifacts are included.
- [ ] Generated code and APIs were verified.
- [ ] Meaningful in-progress work is pushed to the remote PR branch.
- [ ] Every commit in this branch belongs to this pull request and is linked to its authorizing issue or task; nothing was committed unreviewed to `main`, `staging`, or another shared branch (R1, Section 4.4).
- [ ] Hosted CI was requested only after the ledger preflight: exact current pull-request head, open pull request, no queued/running/passed duplicate, and within the 24-hour full-CI quota (R2, Section 4.11).
- [ ] Exact-head Factory/Git compile-and-package and risk-selected check receipts are recorded (a separate `TAVALL-VERIFIED <sha7>` comment is optional when the typed receipt carries the result).
- [ ] The task ends `MERGED` or `CLOSED` with the reason recorded on the linked issue and QA Task Board, and no dangling branch or worktree remains (R4, Section 4.13).
- [ ] The pull request explains what changed and why.
- [ ] `tjXJNOOBIE` and every materially authoring bot or automation are attributed in the pull-request body; real commit-level co-authorship is recorded when available.
- [ ] Exact-head `REQUIRED_ALL` PASS is achieved and documented.
- [ ] PR Type, PR State, Parent PR, Staging PR, and QA Task Board task link are recorded in the PR body; no PR waits on a human review gate before merging once checks pass.
- [ ] The PR body follows its `PR-Output-Type` schema; a UI PR embeds verified desktop and mobile photos inline, with `layout-geometry: overflow=0 overlap=0` and a `vision-inspection: PASS` line naming every photo (Sections 4.3.2–4.3.3).
- [ ] Tavall PR Review Agent ROLE pass is recorded and meaningful findings are addressed or explained.
- [ ] Local exact-source checks and current-head Tavall CI/GitHub Bot checks are recorded. List any unrun gate explicitly and continue its repair while authorized work remains.

## 9. Reviewer checklist

- [ ] Review provides continuous architectural, security, and operational feedback; exact-head `REQUIRED_ALL` PASS and metadata govern merge authorization without blocking on human gates.
- [ ] Requested behavior is implemented correctly.
- [ ] Architecture and repository-specific rules are respected.
- [ ] No duplicate or parallel system was introduced.
- [ ] PR base and stack relationships are correct.
- [ ] PR lifecycle intent is not inferred from GitHub Draft/closed status, CONTROL coordination state, executor liveness, age, or worktree presence.
- [ ] Protected dirty, stale, orphaned, ambiguous, paused, blocked, active, or reconciliation-required work is not treated as cleanup-safe.
- [ ] The displayed diff excludes already-reviewed parent work where expected.
- [ ] Failure, recovery, data, security, permission, lifecycle, performance, and operational behavior were considered.
- [ ] Tests are meaningful and passing.
- [ ] Documentation and migration notes are sufficient.
- [ ] Issue decisions were followed or intentionally amended.
- [ ] Tavall PR Review findings and blocking conversations were inspected.
- [ ] Review applies to the current diff.
- [ ] Deployment remains separate from merge approval.

## 10. Recommended repository configuration

### Pull-request branches / `working/*`

- Allow contributor and authorized automation pushes and draft pull requests.
- Treat an existing PR branch as the durable work ledger for that scope.
- Run relevant checks on pushed checkpoints.
- Allow child PRs to target these branches for explicit stacks.
- Allow `--force-with-lease` on personal branches where repository policy permits it.
- Delete after merge unless intentionally retained.
- Do not impose an arbitrary organization-wide open-PR cap.

### Staging state and `staging/*`

- Keep repository-defined staging files or manifests authoritative for intended integration composition when that mechanism is enabled.
- Maintain a corresponding active persistent Draft integration PR for every active staging branch. Reuse the correct root and connect every Development Staging and Runtime tier upward.
- Enforce the mandatory PR Flow invariant on creation and every topology transition; reject ambiguous roots and stale head/metadata matches.
- Allow trusted owner integration where repository-specific rules permit it.
- Run local exact-source checks and current-head Tavall CI/GitHub Bot checks on promotion diffs. Keep Codex automatic Code Review disabled.
- Block deletion of active shared staging branches and discourage uncoordinated history rewrites.

### `main`

- Require pull requests for ordinary contributors.
- Require independent approval or Owner Self-Review for pull-request promotion.
- While there is only one qualified maintainer, set required approving reviews to zero or grant that owner an explicit ruleset bypass.
- Do not require CODEOWNERS approval until another qualified code owner can approve owner-authored pull requests.
- Dismiss stale review, require conversation resolution, and run configured checks.
- Block deletion and force pushes by ordinary actors.
- Preserve explicitly authorized owner bypass authority where repository-specific synchronization rules permit it.
- Surface direct owner pushes for review through repository automation when available.
- Use CODEOWNERS to identify responsibility without creating an impossible self-approval requirement.

### Codex and `AGENTS.md`

- Keep Codex Automatic review disabled in personal preferences and each connected Tavall repository. Do not request `@codex review`. Keep repository access available for source and Check operations.
- Use the Tavall PR Review Agent ROLE for review findings and exact-head Tavall CI/GitHub Bot Checks for automated acceptance. GitHub Actions are not used for this workflow.
- Link this workflow, `CODE_ARCHITECTURE.md`, and relevant quality and system documents from `AGENTS.md`.
- Keep repository-specific review priorities in `AGENTS.md`.
- Teach implementation agents to inspect active PRs, staging state, and stack relationships before choosing a base, preserve dependency stacks, and establish or repair active staging ancestry as part of creating or updating the PR.
- Require agents to push coherent implementation checkpoints to the remote PR branch while working.
- Treat Codex-authored fixes as new reviewable changes.
- Do not treat automated review as independent approval.

## 11. Adoption and exceptions

Changes to this workflow should be introduced through a documentation pull request and reviewed before enforcement rules change, unless an authorized owner intentionally applies the organization-wide canonical policy directly.

Any exception must be explicit, narrow, attributable to an authorized maintainer or owner, and reviewable on GitHub when practical.

Automation cannot grant itself an exception or convert automated output into independent human acceptance.

An undocumented contributor exception is not flexibility. It is policy decay wearing business casual.
