# Tavall Studios CI/CD

> **Status:** Active
> **Authority:** Binding for Tavall Continuous Integration, Continuous Delivery, validation evidence, artifact promotion, and CI execution boundaries
> **Applies to:** All Tavall repositories, contributors, automation, AI-assisted development, CI callers, and deployment workflows
> **NEEL authority:** [NEEL_AND_SERVICE_OWNERSHIP.md](NEEL_AND_SERVICE_OWNERSHIP.md)
> **Versioning authority:** [VERSIONING.md](VERSIONING.md)

Tavall CI is intentionally simple. It is one Tavall CI system with one shared Gradle orchestration/composition layer. Repositories remain separate repositories and are materialized into separate workspace folders. Cross-repository development is composed from those exact-source workspaces. Containers are optional execution boundaries, not the default CI architecture.

Do not turn CI into a mandatory Node -> Lane -> Environment -> Workspace -> Executor pipeline. NEEL objects are Cloud capabilities and ownership/context objects. Tavall CI may use those capabilities where appropriate, but they are not CI stages.

## Canonical model

```text
GitHub event / Tavall CLI / operator / bot
                    |
                    v
                Tavall CI
                    |
                    v
        exact-source materialization
                    |
                    v
             CI workspace root
        +-----------+-----------+
        |           |           |
        v           v           v
      repo A      repo B      repo C
    exact SHA    exact SHA    exact SHA
        \           |           /
         \          |          /
          +---------+---------+
                    |
                    v
       one Tavall CI Gradle system
   composite builds / source substitution
                    |
                    v
        build / test / validation
                    |
                    v
          evidence + artifacts
```

The workspace diagram is logical. Physical paths are provider/materialization details and do not become repository, build, service, Lane, Environment, Workspace, or Executor identity.

## Core rules

1. Tavall has **one CI system**.
2. Tavall CI has **one Gradle orchestration/composition system** for Gradle repositories.
3. Each repository remains a normal independent Gradle repository with its own project tree.
4. Each repository participating in one candidate is materialized at an exact source identity into its **own workspace folder**.
5. Cross-repository source development uses Gradle composite builds / `includeBuild(...)` / explicit dependency substitution against those exact workspaces.
6. Repositories are not flattened into a synthetic monorepo and modules are not copied between repositories to make CI work.
7. Containers are **optional**. A job may run directly on an authorized execution provider or inside an explicitly selected supported container boundary when isolation or reproducibility requires it.
8. Container choice does not change source identity, dependency identity, build identity, workspace ownership, or artifact identity.
9. Lane, Environment, Workspace, Executor, Node, and service objects are not mandatory CI stages.
10. GitHub is source/review/event/check presentation. GitHub Actions may run build and test jobs for extra compute (owner 2026-12-07, 2026-12-09); it never publishes, deploys, promotes or replaces Tavall CI evidence.

## Ownership

### Repositories

Each repository owns its actual Gradle project:

- `settings.gradle` / `settings.gradle.kts`;
- `build.gradle` / `build.gradle.kts`;
- modules and `include(...)` topology;
- dependency intent;
- wrapper and repository-specific Gradle behavior;
- lockfiles and version catalogs where used;
- source-owned build/test tasks and scripts;
- module and repository `.tavallci` definitions.

A repository does not surrender its Gradle structure to Tavall CI.

### Tavall CI

`TavallStudios/tavall-ci` owns the shared CI system:

- parsing repository/module `.tavallci` definitions;
- resolving exact source;
- materializing one isolated repository workspace folder per exact source;
- composing cross-repository development candidates;
- the shared Gradle planning/orchestration layer;
- dependency substitution and exact-source aggregation;
- approved build/dependency policy;
- build, dependency-resolution, and artifact identities;
- typed execution planning;
- validation/evidence collection;
- immutable artifact publication;
- delivery validation, promotion policy, and rollback policy.

Tavall CI must not duplicate Tavall Cloud's node, provider, NEEL, scheduling, runtime-placement, or service-lifecycle systems.

### Tavall Cloud / execution providers

Cloud or another approved local execution provider supplies compute and capabilities requested by Tavall CI. This may include Java, Gradle runtime support, caches, native tools, networking, or optional container isolation.

The execution provider answers **where/how the planned work runs**. It does not define the CI build graph.

Lane, Node, and Executor policy may be attached when a CI task requires it. A registered service Environment is not a source/build context and must never be created to run CI.

## Verification ladder: traditional CI is the last resort

Tavall verifies a change with the cheapest rung that gives the required guarantee. Because Tavall modules own one SYSTEM, FEATURE or clearly scoped issue each, a change is verified at the module level, not the repository level. Traditional Tavall CI runs only when no earlier rung can give the guarantee.

| Rung | Command | Guarantee | Scope |
| --- | --- | --- | --- |
| L0 Compile | `tavall ci compile` | Changed module compiles with javac/JDT; public API (ABI) unchanged or the change is explicit | Every change; changed module plus direct dependents only when its ABI changed |
| L1 Architecture | `tavall ca` | Tavall architecture rules hold for every changed class (boundaries, DI, naming, anti-patterns) | Every change; compiled production classes of the changed module |
| L2 Targeted behavior | tavall-module-test with the affected module and mapped test selection | Critical behavior or known regressions selected by Factory/Git risk mapping | Affected module and consumers only |
| L3 Runtime proof | tavall module reload or a user-level runtime/API/CLI check | Wiring, configuration, lifecycle or exposed behavior that needs a live runtime guarantee | Only when required by the change-impact map |
| L4 Traditional CI | Tavall CI on the affected-module graph | Composed build, immutable artifact and evidence | Only the cases below |

The canonical `tavall-module-test` executable is `/srv/dev-storage/.ai/plugins/Tavall/agents/tavall-orchestrator/tools/module-test/tavall-module-test`. It composes the exact source pins in the checkout's `.tavallci/ci.yaml`, runs the dependency preflight, resolves plugins and dependencies from the pinned offline dependency snapshot and approved local caches, and runs only the requested module's `test` task (including `compileTestJava`). It emits a typed result with test counts and the report path. `--mode affected` is the default: it diffs the worktree against `--base` (then `TAVALL_CI_BASE_REVISION`, then the merge-base with `origin/main`) and runs only changed test classes plus test classes that reference changed main classes; build-script, resource, deletion or `.tavallci` changes fall back to the whole module suite with an `affectedFallback` reason, and `--mode all` or an explicit `--tests` filter restores the previous behavior. Public repositories are removed from resolution; the tool does not run repository-wide `check` or traditional CI.

A candidate may merge when the exact-head Factory/Git receipt reports the ordinary compile-and-package gate plus every change-impact check selected for that source and affected-module graph. Targeted module tests run only when the risk map identifies security/authentication, money/state, migrations/data safety, public contracts or known regressions. A runtime reload or end-to-end check runs when the changed behavior needs a live runtime guarantee. The pipeline attaches durable evidence to the exact candidate; a PR comment is not a separate acceptance gate when the typed receipt already contains the required result.

L4 is selected by the Factory/Git change-impact and risk map when targeted checks cannot establish the required guarantee. It is required for affected build/CI/CD definitions, dependency locks or Gradle composition, database migrations and SQL, security/authentication, mapped public contracts or known regressions that need composed integration validation. Promotion through staging, main, or production does not by itself force a blanket full-suite run; the exact candidate still must pass its mapped production-readiness checks.

When L4 runs, it builds only the affected-module graph (changed modules plus modules whose compile classpath includes a changed ABI), never the whole repository by default. Unknown impact expands verification to the affected module/consumer graph rather than guessing. Failed, missing, stale or mismatched evidence blocks the exact candidate.

Owner policy (2026-11-28, Notion goal `42638458ddfd8112bec3c943196a9b34`):

- **Compilation + artifact packaging is the ordinary merge gate.** The `merge-gate` CI profile compiles and packages (`assemble`) every affected project and its consumers in one compatible Gradle invocation — no routine `clean`, per-project caches kept — and consumes the same immutable digest downstream.
- **Targeted tests only for critical behavior**: security/auth, money/state, migrations, contracts and known regressions run as typed checks; changed-file-mapped tests run through affected-only selection. No blanket test-per-class, and no meaningful coverage is removed without equivalent verification.
- **Risk-mapped profiles.** Ordinary merges use compilation/merge-gate; staging and production do not force all/REQUIRED_ALL by default. The change-impact map chooses targeted or affected-graph checks; run a broader suite only when mapped risk or unscoped impact requires it.
- **Unknown impact escalates**: changes the planner cannot scope run the whole-module or affected-graph suite rather than guessing.
- **Measure the ladder**: queue wait, materialization, Gradle task times, cache hit rate and critical path are recorded per run so regressions are visible.

## Production Authorization

Owner direction (2026-12-07) grants standing authorization for Factory/Git automation, acting through a registered Tavall identity, to merge and promote routine exact-head candidates without a separate human approval for each change. Compilation and immutable artifact packaging are the ordinary merge gate. The Factory/Git risk map selects targeted security/authentication, money/state, migration/data-safety, public-contract and known-regression checks for the changed modules and consumers; there is no test-per-class rule, arbitrary test-count threshold or blanket full-suite requirement.

Production promotion uses typed Tavall CI/CD and the same exact source and artifact bytes that passed required checks. Require a registered actor, explicit target/build identity, configured backup or verified no-backup classification, target readiness and health, and a known-good candidate with a safe rollback route. Stop on missing, stale or mismatched receipts, failed readiness/health, unavailable identity or unsafe migration/state conditions. No per-release approval click is required within this standing authorization; changes outside its scope retain their existing authorization.

The paid Modal/RunPod test prohibition and explicit security, identity, cost and data-safety controls remain in force. See [Autonomous Factory Merge and Production Promotion](TAVALL_AUTONOMOUS_CI_CD_POLICY.html) and the canonical [Tavall Studios CI/CD](https://app.notion.com/p/3e838458ddfd81c9aee9f9240c86b231) page.

## Tavall CD Exact Transport & Default Cross-VPC Ephemeral PQ Transport

- Canonical specification: [TAVALL_CD_AND_EPHEMERAL_PQ_TRANSPORT.md](../architecture/TAVALL_CD_AND_EPHEMERAL_PQ_TRANSPORT.md).
- Tavall CD artifact delivery and all cross-VPC node-to-node / service-to-service transfers default to **Ephemeral PQ Transport over dynamic randomized non-busy ephemeral ports** (`49152–65535`, `SO_REUSEADDR=false`, single-accept listener, temporary exact-peer `/32` firewall rule with TTL auto-expiry, zero static listening data ports).
- Reuses existing Tavall transport primitives: Nebula `1.10.3` as classical underlay (*encrypted, not PQ*), fail-closed hybrid TLS 1.3 `X25519MLKEM768` / `ML-KEM-1024` (`tavall-cloud-networking#18`, `tavall-ai#267`), CONTROL-issued single-use `ML-DSA-65` ephemeral transfer tickets bound to `tavall node join-token` identities (`tavall-cloud#742`), RFC 9266 channel binding, zero session resumption/0-RTT, streaming SHA-256 + `ML-DSA` attestation verification, and Tavall Filesystem atomic staging (`ICloudFileDistributionTransferAdapter`).

## Dependencies resolve before any test runs

Owner direction (2026-12-09): work out every dependency a change needs before tests run. Notion "Tavall Studios CI/CD — TECHNICAL" holds the canonical text.

- **No Maven.** Gradle is the only build tool. The pinned **offline dependency snapshot** (pinned in `.tavallci` as role `MAVEN_MIRROR`) is a frozen, content-addressed copy of Maven Central and Gradle Plugin Portal files in their repository layout. No Maven tool runs.
- **Preflight first.** Every test run starts with `tavall-ci/scripts/ci/dependency-preflight.py check`: an offline resolve of every configuration of every project against only the pinned snapshot plus first-party repositories. Missing third-party coordinates or plugins fail fast as `DEPENDENCY_PREFLIGHT_MISSING` before any test task.
- **Refresh in the same change.** `dependency-preflight.py refresh` packages a strict superset snapshot (no file lost, no existing bytes changed), stages it content-addressed, and re-pins every `.tavallci/ci.yaml` in the worktree.
- **Module size.** Lint rule `module.max-files-per-module` flags oversized modules (tavall-docs#201).

## Workspace model

A multi-repository candidate is laid out as separate repository workspaces under one CI run/materialization root.

Example:

```text
<ci-run-root>/
└── repos/
    ├── tavall-mc/                    # exact SHA A
    ├── tavall-minecraft-framework/   # exact SHA B
    ├── tavall-java-tools/            # exact SHA C
    └── <shared-dependency>/             # exact SHA, only when declared
```

Rules:

- one repository = one repository workspace folder;
- the folder contains that repository's normal source tree;
- exact repository + exact Git SHA is the source identity;
- workspace folder names/paths are materialization details, not source identity;
- neighboring folders are not dependencies merely because they exist;
- Tavall CI explicitly selects and wires participating repositories;
- duplicate/conflicting exact sources for the same repository fail closed;
- mutable leftovers from a previous run are not dependency authority.

A single-repository build is simply the same model with one repository workspace.

## One Gradle system

"One Gradle system" means Tavall CI has one shared Gradle planning/composition model rather than each workflow inventing a private dependency/bootstrap mechanism.

For one repository:

```text
Tavall CI
  -> repository workspace
  -> repository's normal Gradle project
  -> requested typed Gradle tasks
```

For several repositories:

```text
Tavall CI
  -> repo workspace A
  -> repo workspace B
  -> repo workspace C
  -> exact-source composite
       includeBuild(A/B/C as required)
       explicit dependency substitution
  -> requested typed Gradle tasks
```

The shared system owns cross-repository composition and resolution evidence. Each repository still owns its internal Gradle module graph.

Internal development dependencies use exact source or an explicitly selected immutable Tavall artifact. Do not use Maven Local, arbitrary sibling directories, floating mutable snapshots, or a host user's accidental Gradle state as dependency authority.

Each Gradle module keeps a persistent cache entry keyed by repository + module + toolchain/build-policy identity; the former unified shared cache is retired. Every request still gets a private `GRADLE_USER_HOME` for journals and mutable state: CI seeds it from the module's cache entry with hard links to immutable files and promotes new immutable files back under a per-entry lock, so simultaneous builds never share writable state. Entries expire 24–48 hours after last use through the Cloud storage retention class `CI_MODULE_GRADLE_CACHES`, which shrinks the TTL toward 24 hours under build volume and disk pressure. Immutable dependency downloads (the pinned Maven mirror) may be shared read-only. Source workspaces, outputs that require isolation, and run-specific evidence remain attributable to the CI run.

## `.tavallci`

CI intent lives with source.

```text
<repository>/
├── .tavallci/ci.yaml                 # optional repository aggregate
├── module-a/.tavallci/ci.yaml        # module-owned CI
└── module-b/.tavallci/ci.yaml        # module-owned CI
```

Module CI definitions own module checks. A root definition may aggregate them but must not become a stale second copy of every module's build logic.

`.tavallci` may request typed Gradle work, source-controlled scripts, test harnesses, exact-source repository dependencies, immutable artifacts, tools, and additional approved execution capabilities.

**Temporary organization-wide policy (2026-10-28):** Do not declare the Tavall architecture-test plugin, `architectureTest` tasks, task-facing ArchUnit tools, or architecture-only `architecture`/`architecture-tests` checks. They remain suspended until the replacement suite is set up. Keep regular compilation, unit/contract/behavior, integration, runtime, quality, E2E, artifact, and Tavall CI checks that the repository owns.

This suspension changes architecture-test sources and execution entries only. Preserve any existing repository-root `.tavallci/` and `.tavallcd/` directories and their user metadata; do not remove either directory as cleanup.

A typed Gradle check may declare up to 32 `gradleProperties` string entries for its primary build. Each entry is passed as a separate `-Pname=value` argument, preserving spaces and punctuation as part of one value. Property names are bounded identifiers; values are non-empty single-line text up to 4096 characters. Shell checks cannot set Gradle properties. `includeInAll: false` keeps a named check out of the default profile while allowing an explicit request for that check.

Gradle properties do not select or replace exact source inputs. Tavall CI rejects CI-owned `org.gradle.*`, `tavallCi*`, `tavallSource*`, `tavallDependency*`, `tavallArtifact*`, and `tavallBuildPolicy*` properties. A property name supplied by exact-source version or plugin metadata is also reserved and cannot be set by a check.

## Typed execution

Gradle is a first-class typed Tavall CI execution path. Shell remains available for source-owned scripts and work that is not naturally Gradle work. Additional adapters may exist without creating separate CI systems.

The execution type describes how a planned step runs. It does not create a new source/build identity model.

## Optional containerization

Containerization is optional.

```text
CI step
├── direct/provider-native execution
└── optional selected container boundary
```

Use a container only when the task needs that isolation/runtime boundary. Do not wrap every build in a container merely because containers exist.

The exact supported container-type vocabulary belongs to the execution/provider contract. CI documentation must not invent an enum that has not been canonically defined.

Regardless of execution boundary, the candidate remains the same exact repository workspaces and the same Tavall CI build/dependency graph.

## NEEL relationship

NEEL is not the CI pipeline.

Incorrect:

```text
CI -> Lane -> Environment -> Workspace -> Executor -> build
```

Also incorrect:

```text
CI -> Lane -> Executor -> Workspace -> build
```

Correct relationship:

```text
Tavall CI plan
    |
    v
approved execution capability
    |
    +--> selects Node/placement when required
    +--> runs on the existing shared Executor by default
    +--> carries Lane policy when the source workflow requires it
    +--> materializes exact sources in an operation-scoped Workspace
    +--> may target an existing service Environment for runtime integration checks
    +--> may use an optional container boundary
```

A CI job never creates or owns a service Environment. These are execution/context choices around the CI plan, not a mandatory ordered NEEL chain.

## Exact source and cross-repository candidates

Every participating repository is identified independently:

```text
repository A + exact Git SHA A
repository B + exact Git SHA B
repository C + exact Git SHA C
```

Tavall CI records the resolved source set and dependency-resolution identity. A source-head change creates a new candidate and requires fresh evidence.

Cross-repository development should validate source together before fake intermediate releases are published.

## GitHub boundary

GitHub owns source control, pull requests, review, merge history, events, and check presentation.

Typical integration:

```text
GitHub event
  -> Tavall GitHub Bot
  -> typed Tavall CI request
  -> Tavall CI execution
  -> typed evidence
  -> GitHub Check
```

GitHub Actions CI workflows may run alongside Tavall CI to share build and test compute until repository limits exhaust (owner direction, 2026-12-07); CI compute is not restricted to one spot. Tavall CI/CD remains the canonical artifact store and production-promotion authority: GitHub Actions workflows must not publish to retired GitHub Packages (`maven.pkg.github.com`), invoke banned paid Modal/RunPod tests, or bypass typed Tavall CD to deploy directly to production hosts.

`tavall-github-runner` is a GitHub caller identity for submitting typed exact-source requests to Tavall CI alongside any repo-local or GitHub Actions CI runs.

Direct Tavall CLI/API/operator requests may invoke the same Tavall CI system without GitHub.

### Bounded Console execution

ChatGPT MCP Console and retained CLI/CONTROL execution entrypoints submit an authorized command process to the existing shared SYSTEM Executor. CONTROL owns orchestration and authorization; the Executor enforces configured permission identity and invocation isolation. A command is not a request to create an Executor, sandbox, namespace, container, or service Environment. When source work requires bounded materialization, an operation Workspace scopes its state/output and a Lane retains exact-source/repository authority. Those relationships remain individually optional for commands that do not materialize source; registered service Environments own deployed runtimes.

Sequential commands reuse the configured durable Executor with distinct invocation IDs. A busy/unavailable Executor returns a bounded result without provisioning fallback or elevated permissions. Process timeout/cancellation preserves the shared Executor. Nonzero command exits are command failures, separate from authorization rejection, timeout, cancellation, and unverified provider/transport failure. HOME and working-directory selection follow the authorized invocation context. Artifacts remain scoped to their source invocation.

The CI and console default is the durable shared Executor; no sandbox or ephemeral Executor is used by default, and a bounded `TEMPORARY` Executor exists only as explicit overflow when the durable pool is exhausted. Executor lifecycle rules and the complete Linux-user permission roles (`STANDARD`/`FULL` profiles, `SHARED_USER`/`ISOLATED_USER` modes, the root supervisor/`tavall-cloud` control boundary, and privilege boundaries) are owned by [NEEL_AND_SERVICE_OWNERSHIP.md](NEEL_AND_SERVICE_OWNERSHIP.md) ("Linux-user permission roles").

## Evidence and artifacts

Evidence binds to the exact candidate actually executed. It should include enough identity to reconstruct:

- participating repositories and exact SHAs;
- resolved `.tavallci` definition set;
- build/dependency policy identity;
- resolved cross-repository composition;
- requested execution profile;
- execution/provider information relevant to reproducibility;
- test/validation results;
- produced artifact identities and digests.

Execution details such as a temporary host path or optional container instance are evidence/provenance, not source identity.

An immutable package release manifest records its Maven coordinates, channel, exact artifact identity/digest, and durable CI-evidence reference. The evidence must resolve to the candidate's exact source and show `REQUIRED_ALL` plus `ACCEPTED_MAIN` before `ReleaseIndex` publication. The package index resolves through Tavall's existing SHA-256 artifact store; it has no GitHub API dependency. A generated Maven file-repository view is a consumer projection over those immutable objects, not a second artifact authority or build system. The manifest remains the rollback target, and the view is regenerated from it.

## Direct-to-live self-deploy E2E

The live self-deploy contract, owner default test account, three-tier loop, telemetry schema and current verified gaps are in [SELF_DEPLOY_E2E.md](SELF_DEPLOY_E2E.md). Deploy directly to live `ai.tavall.org` on each iteration through the canonical CI/CD, CLI, Cloud and TIDI primitives; never bypass them with ad-hoc scripts or GitHub Actions.

## CD boundary

Module-aware deployment distinguishes immutable artifact selection (canonical version + SHA-256 digest per [VERSIONING.md](VERSIONING.md#versions-vs-runtime-revisions-retiring-generation-as-identity)), the target's versioned desired module profile, and observed runtime module state. A build module is not automatically hot-loadable; the runtime/registry must prove support for load/unload/reload and epoch-safe cleanup without treating internal revision/epoch counters as version identity. For the accepted SYSTEM/FEATURE split, target-specific profile composition, Paper/Velocity single-JAR constraints and host acceptance, read [Module Separation and Ownership Boundaries](code-architecture/MODULE_SEPARATION.md#7-module-aware-cicd-profiles-and-host-loading) alongside this CD policy. Pure Tavall DI module-profile resolution does not itself perform runtime mutation.

CI builds and validates immutable artifacts. CD promotes the already validated artifact rather than rebuilding a supposedly equivalent one for each target.

```text
exact source workspaces
  -> build/test
  -> immutable artifact + digest
  -> delivery validation
  -> deployment target
  -> readiness
  -> exact-head promotion under standing owner authorization
```

`.tavallcd` is deployment/service-local configuration for deployable services/runtimes. It is not a required source-repository container around ordinary CI and pure libraries do not need deployment state merely to build.

When `.tavallcd/` exists, keep its directory and existing metadata during architecture-test suspension; deployment configuration ownership is unchanged.

### Deployment and Runtime Ownership

Service/Environment ownership and deployment topology are governed by Cloud/NEEL authority, not by the CI workspace layout.

## Final rules

- One Tavall CI system.
- One shared Tavall CI Gradle orchestration/composition system.
- Normal independent Gradle repositories remain normal independent Gradle repositories.
- Separate workspace folder per participating repository.
- Exact source for every repository in a candidate.
- Cross-repo development through explicit Gradle composite/source substitution or immutable artifacts.
- No synthetic monorepo requirement.
- No Maven Local or accidental sibling-workspace dependency authority.
- Containers are optional execution boundaries.
- Do not invent container enums that have not been canonically defined.
- NEEL is available to CI; NEEL is not the CI pipeline.
- GitHub Actions is extra build/test compute only, never CI/CD authority.
- Dependencies resolve before any test runs; a missing dependency fails the preflight, never a test.
- Build once, record immutable identity/digest, and promote that artifact unchanged.
- Factory/Git owns risk-mapped acceptance and durable exact-source receipts; routine exact-head merge and promotion are covered by standing owner authorization.
- Production promotion uses typed Tavall CD with registered actor, backup/readiness/health checks and safe rollback; no per-release approval click is required.
- Verify with the cheapest sufficient rung (L0 compile, L1 `tavall ca`, L2 module tests, L3 `tavall module reload`); traditional CI is the last resort and runs on the affected-module graph only.
- Per-module persistent Gradle caches with request-private writable overlays; no single mutable shared Gradle home.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `TEMPORARY_DRIFT` | `TavallStudios/tavall-docs/docs/quality/CI_CD.md` | 2026-12-07 5:45 AM PST | Branch `working/tavall-lint-design-186`, PR #187; updated backup pending push/main promotion. |
| Notion | `PRIMARY` | [Tavall Studios CI/CD](https://app.notion.com/p/3e838458ddfd81c9aee9f9240c86b231) | 2026-12-07 5:45 AM PST | Risk-mapped verification and standing autonomous promotion policy updated; embedded HTML source TAVALL_AUTONOMOUS_CI_CD_POLICY.html, SHA-256 36f5b0a178151d9ce2bfd3816a347408ad99231d8b021d62f3fcce1970641360. Readback confirmed the embed. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-04 | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/CI_CD.md` | Same path | [tavall-ci#154](https://github.com/TavallStudios/tavall-ci/issues/154) | Owner 2026-11-28 policy: merge-gate profile (compile+package) is the ordinary merge gate; targeted tests only for mapped/critical behavior; affected-only module tests; Notion twin needs the same text. |
| 2026-12-07 5:45 AM PST | Notion | `UPDATED` | Tavall Studios CI/CD | Same page | HTML attachment TAVALL_AUTONOMOUS_CI_CD_POLICY.html; SHA-256 36f5b0a178151d9ce2bfd3816a347408ad99231d8b021d62f3fcce1970641360 | Replaced per-change L2/L3 and blanket staging-suite requirements with Factory/Git risk mapping; granted standing exact-head merge and typed-CD production promotion. |
| 2026-11-16 11:16 PM PST | Notion | `UPDATED` | Tavall Studios CI/CD | Existing CI/CD Notion twin | [PR #155](https://github.com/TavallStudios/tavall-docs/pull/155) | Added the exact L2 module-test command and staging verification ladder; GitHub main promotion pending. |
| 2026-11-17 01:09 AM UTC | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/CI_CD.md` | Same path | [PR #155](https://github.com/TavallStudios/tavall-docs/pull/155) | L2 now names the exact `tavall-module-test` command and its module-only guarantee. |
| 2026-11-16 09:20 AM UTC | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/CI_CD.md` | Same path | [Issue #131](https://github.com/TavallStudios/tavall-docs/issues/131) | Owner P0: staging merges use compile + module tests + real e2e (TAVALL-VERIFIED comment); traditional CI only at promotion to main and for migrations/SQL/security. |
| 2026-11-16 02:45 AM UTC | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/CI_CD.md` | Same path | [Issue #131](https://github.com/TavallStudios/tavall-docs/issues/131) | Owner P0: verification ladder, traditional CI as last resort on the affected-module graph, per-project Gradle caches. Notion twin not updated. |
| 2026-11-14 10:26 PM PST | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/CI_CD.md` | Same path | [PR #130](https://github.com/TavallStudios/tavall-docs/pull/130) | Documented CI evidence and immutable local package publication. Notion reconciliation remains pending because the connector failed. |

</details>
