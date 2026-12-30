# Tavall Studios Code Architecture

> **Status:** Active  
> **Authority:** Binding shared architecture root for Tavall Studios and projects that consume `tavall-docs`  
> **Applies to:** Production modules, contributors, automation, generated code, reviews, and AI-assisted development

This document owns **cross-project architecture invariants and topic routing**. It is intentionally not the full implementation manual for every pattern.

Detailed chapters under [`docs/quality/code-architecture/`](code-architecture/) are **binding specializations** for the topics they own. When a topic has a delegated chapter, the summary in this file is not a substitute for reading that chapter.

Project Novus is used frequently as production evidence because it exercises many Tavall systems in one codebase. Those examples demonstrate shared rules; they do not make this document Project Novus-only.

## Purpose

Tavall architecture optimizes for:

- clear ownership;
- small coherent classes;
- typed data flow;
- stable lifecycle behavior;
- reuse of Tavall infrastructure;
- testable boundaries;
- honest failure and recovery semantics.

Decorative abstraction is not architecture. A class is not improved merely by acquiring an interface, builder, repository, or vaguely important suffix.

## Required Reading and Delegation

Before changing architecture:

1. Read this file for shared invariants and topic routing.
2. Read **every delegated chapter relevant to the code being touched**.
3. Read repository/module `AGENTS.md`, regular test contracts, and local design rules. The organization-wide architecture-test suite is suspended; do not require or invoke it until canonical Docs policy re-enables it.
4. Read the current checked-in Tavall tool/module contracts used by the implementation.
5. Inspect the current lifecycle/composition owner and production behavior before designing a replacement.

Before an implementation edit, record the exact target source files, existing owner classes and behavior tests, module type and runtime owner, and the delegated sections needed. For every changed or added production Java type, record its package/class role and whether Tavall DI, Registry, Cache, Database, Event routing, Concurrency, or Java utilities apply, with a reason for each inapplicable tool. Capture this evidence before editing; do not reconstruct it afterward.

When a rule concerns an existing Tavall tool, inspect that canonical tool's interfaces, implementation, tests, and owning documentation before changing shared guidance. Canonical Tavall tools own their API shape, inheritance model, lifecycle semantics, supported low-level/framework surfaces, and naming vocabulary. Shared architecture may classify when a tool is used and constrain ordinary application consumers, but it must not silently redesign the canonical tool itself. A desired redesign belongs in the owning tool first and in shared docs only after that change becomes the accepted tool contract.

**Route by concern, then by owner:** this root classifies and routes; a delegated chapter owns its specific application role; a canonical Tavall Java Tool repository owns the precise tool API/access pattern. Read the relevant tool access guide where one exists (for example [Tavall DI](https://github.com/TavallStudios/tavall-di/blob/main/docs/DI_ACCESS_STYLES.md), [Registry](https://github.com/TavallStudios/tavall-registry/blob/main/docs/REGISTRY_ACCESS_STYLES.md), or [Database](https://github.com/TavallStudios/tavall-database/blob/main/docs/ENTITY_ACCESS_STYLES.md)). Do not duplicate tool implementation recipes into the shared chapters or treat a simplified old example as newer than its tool contract.

A change may require several delegated chapters. A Handler using Tavall DI, Cache, and persistence must not read only `HANDLERS.md`; it also requires the DI and state/persistence chapters that own those boundaries.

### Required Topic Routing

| Topic being changed | Required delegated chapter |
| --- | --- |
| Packages, class names, fields, locals, OOP, DRY, type safety | [Namespaces, Variables, OOP, DRY, and Type Safety](code-architecture/NAMESPACES_VARIABLES_AND_OOP.md) |
| Module vs package/repository split, SYSTEM/FEATURE fan-in, primary types and secondary roles, runtime-owned APIs, module-aware CD/profile composition, load/unload and E2E migration, product Web frontend repository consolidation | [Module Separation and Ownership Boundaries](code-architecture/MODULE_SEPARATION.md), [Module Types](MODULE_TYPES.md), and [CI/CD](CI_CD.md) |
| Class roles and suffix responsibilities | [Classes](code-architecture/CLASSES.md) |
| Method naming, shape, parameters, locals, data/cache/database method ownership | [Methods](code-architecture/METHODS.md) |
| Interfaces, abstraction, substitution boundaries | [Interfaces and Abstractions](code-architecture/INTERFACES_AND_ABSTRACTIONS.md) |
| Tavall DI, dependency access, default consumers, orchestration, cleanup | [Dependency Injection and Orchestration](code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md) |
| Handler/DataHandler/MetaDataHandler behavior | [Handlers](code-architecture/HANDLERS.md) |
| Builders and construction-only behavior | [Builders](code-architecture/BUILDERS.md) |
| Requests, results, data resolvers, viewers, formatters | [Requests, Results, Resolvers, Viewers, and Formatters](code-architecture/REQUESTS_RESULTS_RESOLVERS_AND_FORMATTERS.md) |
| Routers and delegation | [Routers and Delegation](code-architecture/ROUTERS_AND_DELEGATION.md) |
| Registry, Cache, Redis, operation state, durable-state classification, file-backed NFS state | [Registries, Caches, and Persistence](code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md) |
| Application-owned mutable maps/sets/keyed collections | [Application-Owned Mutable Maps](code-architecture/APPLICATION_OWNED_MUTABLE_MAPS.md) |
| Tavall Database entity persistence and `*Repository` migration | [Entity Persistence](code-architecture/ENTITY_PERSISTENCE.md) |
| Validation, fallbacks, prohibited patterns, direct Thread ownership | [Validation, Fallbacks, and Anti-Patterns](code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md) |
| Utilities and pure/static boundaries | [Utilities](code-architecture/UTILITIES.md) |
| Enums, extensible enum families, and CustomEnum | [Enums and Extensible Enums](code-architecture/ENUMS.md) |
| Third-party tool, vendor SDK, and integration boundaries | [Third-Party Tool Boundaries](code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md) |
| SVG diagrams, architecture graphs, Notion visual presentation | [Tavall Technical Diagram Standards](DIAGRAM_STANDARDS.md) |
| Effect/animation sequences and timing ownership | [Effect Sequences](code-architecture/EFFECT_SEQUENCES.md) |
| CLI commands, arguments, options, routers, execution results | [CLI Framework](code-architecture/CLI_FRAMEWORK.md) and [CLI Architecture](CLI_ARCHITECTURE.md) |
| Test structure and Git-facing architecture expectations | [Testing and Git](code-architecture/TESTING_AND_GIT.md) and [Git Workflow](GIT_WORKFLOW.md) |
| Language-agnostic primitive contract and non-Java mapping | [Primitive Specifications](primitives/README.md) |
| Rust crate/module boundaries, traits, composition, typed errors, capability guards, bounded I/O, banned Rust patterns | [Rust Code Architecture](RUST_CODE_ARCHITECTURE.md) |
| Rust mapping of every Tavall primitive (composition/DI, reloadable lifecycle, registry, cache, storage/DB, CLI, logging, EventBus, config) | [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) and [Primitive Specifications](primitives/README.md) |
| Rust/Tokio task lifecycle, cancellation, drop safety, bounded line/frame readers, child-process stderr draining, launch guards, transport backpressure, locking | [Rust Concurrency and I/O](rust/RUST_CONCURRENCY_AND_IO.md) |
| Rust test layout, deterministic in-memory pipes/fakes, `cargo test`, `cargo clippy`, and Rust Tavall Lint rule proposals | [Rust Testing and Lint](rust/RUST_TESTING_AND_LINT.md) and [Testing and Git](code-architecture/TESTING_AND_GIT.md) |

### Rust Specialization

Tavall-owned Rust code follows [Rust Code Architecture](RUST_CODE_ARCHITECTURE.md) as the binding Rust specialization of this root. Java-specific mechanisms in this root (`tavall-di`, `@DelegatesTo`, `DependencyAccess`, `IDependencyMap`, JVM threads, Gradle modules, and Java lint rules) map to idiomatic Rust in [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) and [Rust Concurrency and I/O](rust/RUST_CONCURRENCY_AND_IO.md); the underlying ownership, lifecycle, validation, capability, and bounded-resource invariants remain binding.

### Conflict Rule

A delegated chapter may specialize a shared invariant for its topic, but it must not silently contradict this root document.

If a direct conflict is discovered:

1. treat it as a documentation defect;
2. follow the root invariant until the conflict is reconciled;
3. inspect current regular tests and owning module contracts before changing behavior; do not run the suspended architecture suite;
4. fix the conflicting documentation in the same coherent work when practical.

Do not choose whichever paragraph is more convenient and call that architecture.

##### Why

Routing must happen before enough detail exists for a reader or agent to stop early. The root explains what must remain true; delegated chapters explain how that invariant applies to the specific pattern being changed.

Architecture review is required for a new persistence/cache authority, lifecycle owner, global registry, cross-module dependency, distributed fallback, reflective/static dependency lookup, direct thread/executor ownership, or a class with more than four managed dependencies.

## Shared Invariants

The sections below are **cross-cutting summaries**. Follow their delegated chapters for detailed pattern rules, examples, exceptions, and review criteria.

## Package Ownership and Class Roles

Packages describe domain ownership and role. Avoid broad new buckets such as `util`, `misc`, `common`, or `manager`; platform-specific code stays in its platform boundary and product/mode-specific code stays with its owner.

Common roles include Handler, Service, Orchestrator, Router, Resolver, DataResolver, Viewer, Formatter, Registry, Cache, Builder, Mapper, Serializer, Reader, Writer, Publisher, Consumer, Listener, Bootstrap, Runtime, and Timer. The suffix must describe actual ownership rather than decorate an implementation after the fact.

Detailed rules: [Namespaces and Class Names](code-architecture/NAMESPACES_VARIABLES_AND_OOP.md#namespaces-and-class-names) and [Class Roles](code-architecture/CLASSES.md). See the [conceptual class-role ownership graph](code-architecture/CLASSES.md#class-role-ownership-graph-conceptual) for module ownership, input adapters, primary behavior and optional supporting capabilities.

### Prohibited `*Repository` Production Type Name

**New Tavall-owned production classes, interfaces, records, enums, or other declared types whose simple name ends in `Repository` are prohibited.** Existing `*Repository` types are migration debt only; the debt set may shrink but must not grow.

Do not evade the rule with `RepositoryImpl`, `RepositoryAdapter`, `RepositoryStore`, or another name whose purpose is preserving the same application repository layer. Third-party APIs may expose externally owned Repository types when unavoidable at an integration boundary.

Detailed migration and persistence rules: [Entity Persistence](code-architecture/ENTITY_PERSISTENCE.md#repository-name-prohibition).

##### Why

`Repository` repeatedly became a generic wrapper that preserved obsolete persistence mechanics. The prohibition forces real behavior to state its actual responsibility while Tavall Database owns ordinary durable persistence.

## Interfaces and Abstractions

> **Governing Doctrine:** Tavall-owned behavior is DI-managed by default and interface-first for **meaningful behavioral contracts**, not for every concrete implementation. Bare `@DelegatesTo` registers a concrete without requiring an interface.

```text
meaningful shared capability:
consumer → interface contract → tavall-di → implementation

concrete-only managed capability:
consumer → concrete token → tavall-di → implementation
```

For a Tavall-owned class, the default assumption is that it participates in `tavall-di`.

Do NOT ask:
> Should this class use DI?

Ask:
> What explicit reason does this class have not to be DI-managed?

Interfaces define meaningful behavioral contracts (`consumer → contract`) and are valuable even with one implementation when multiple consumers, module ownership, testing/substitution, replacement, or lifecycle need a stable boundary. Concrete-only DI registration is supported when an interface would be decorative.

Empty interfaces created without behavioral methods solely to satisfy a syntactic rule MUST NOT be created. The purpose of interface contracts is architectural boundaries, substitution, testing, lifecycle control, and dependency ownership.

Pure data structures (records, immutable values, DTOs, serialization models, configuration value objects, enums, exceptions) are explicit exceptions and do not have meaningless interfaces forced onto them.

Detailed rules: [Interfaces and Abstractions](code-architecture/INTERFACES_AND_ABSTRACTIONS.md).

## Direct Java Capability and Adapter Default

Tavall-owned Java capabilities expose their typed semantic Java API as the canonical reusable boundary:

- **Same JVM / composition**: ordinary Java consumers call that typed API directly rather than shelling out to CLI, calling localhost HTTP/MCP, or rebuilding domain behavior in an adapter. External adapters (CLI, HTTP, MCP, Web/UI) project that same capability; they do not become duplicate business authorities.
- **Separate runtime / process**: cross-process Java consumers use a typed integration client that encapsulates transport and protocol details. Business, domain, and controller code do not scatter raw HTTP requests, JSON envelopes, CLI commands, MCP tool names, socket framing, or remote service ports.
- **No decorative over-abstraction**: if a canonical Tavall tool (`tavall-database`, `tavall-registry`, `tavall-cache`, `tavall-di`, `tavall-concurrency`, etc.) already exposes the correct semantic API, use it directly. A new facade or interface requires a real ownership, substitution, dependency-direction, or process boundary.

Detailed rules: [Interfaces and Abstractions](code-architecture/INTERFACES_AND_ABSTRACTIONS.md#direct-java-capability-and-adapter-default).

## Dependency Injection

`tavall-di` is the first-class architectural invariant and default runtime composition system for all Tavall-owned behavioral components.

### Classes That Normally Participate in DI

Any Tavall-owned class that does one or more of the following MUST normally be DI-managed. Use an interface when the capability contract adds value; otherwise `@DelegatesTo` may register a concrete without an `IFoo` interface:

- defines application or domain behavior;
- coordinates other components;
- owns lifecycle behavior;
- owns meaningful runtime state;
- performs I/O;
- accesses infrastructure;
- implements business/domain logic;
- participates in a runtime subsystem;
- is consumed across class/module boundaries;
- represents a service;
- represents a handler;
- represents an orchestrator;
- represents a repository / data access coordinator;
- represents a provider;
- represents a controller;
- represents a gateway;
- represents an adapter;
- represents a cache with behavioral semantics;
- represents an event component;
- represents networking behavior;
- represents command behavior;
- represents integration behavior.

This applies broadly across Tavall systems, including `TavallEvent`, `AbstractCache`, CLI commands, networking, web services, storage, authentication, AI systems, cloud systems, and Minecraft systems.

### Consumer Rule

Consumers use the narrowest meaningful contract. A concrete-only managed capability may instead be resolved by its typed concrete token:

```text
consumer → meaningful interface or concrete token
                        ↑
                     tavall-di
                        ↓
                  implementation
```

The object graph is owned by `tavall-di`. Arbitrary consumers MUST NOT construct implementations themselves (`new UserServiceImpl(...)` outside approved composition boundaries is prohibited).

### DependencyAccess Rule

`DependencyAccess<...>` is the normal Tavall-facing access mechanism where generated/static typed access is appropriate. Generated typed accessors (`getInstance().userService()...` or single-token `getInstance()`) MUST be preferred over manually interacting with the underlying dependency map.

Production consumers MUST NOT directly use:

```java
IDependencyMap
DependencyMap
```

No production class may declare an `IDependencyMap` or `DependencyMap` field or constructor parameter, and `@CompositionBoundary` is retired. Only `org.tavall.dependency.*` DI infrastructure and generated dependency-access classes may hold the map. Consumers register through `@DelegatesTo` annotation-driven discovery and resolve collaborators through typed `DependencyAccess<...>` contracts.

The map is infrastructure. `DependencyAccess<...>` and typed contracts are the consumer-facing architecture.

### Explicit DI Exceptions

Reasonable exceptions where an interface/DI is not required include:

- immutable values;
- records;
- DTOs;
- serialization models;
- configuration value objects;
- enums;
- exceptions;
- builders whose sole responsibility is object construction;
- factories / composition roots;
- generated code;
- foreign/framework objects Tavall does not own;
- tiny ephemeral local implementation-detail objects with no architectural dependency role;
- test fixtures, mocks, and fakes.

These exceptions MUST NOT become a second hidden dependency graph. A class cannot escape DI merely because direct construction is convenient.

### Composition Boundaries

Direct construction of DI-managed implementations is valid ONLY in clearly identified, narrow boundaries:

- Tavall DI bootstrap and `org.tavall.dependency.*` infrastructure;
- factories whose explicit responsibility is construction;
- generated DI code;
- framework adapters where the external framework owns construction.

There is no annotation that exempts a consumer class from DI participation or direct map-access checks. `@CompositionBoundary` and `@ExplicitNonDi` are retired.

Detailed registration, generated access, alias identity, default-consumer, orchestration, and cleanup rules: [Dependency Injection and Orchestration](code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md).

## Builders, Handlers, Services, Orchestrators, and Routers

- **Builder:** constructs typed output only.
- **Handler:** owns one focused behavior/operation family.
- **Service:** provides one cohesive reusable domain capability.
- **Orchestrator:** owns ordered cross-boundary workflow/lifecycle coordination.
- **Router:** selects and delegates without becoming the implementation.
- **Listener/command/controller:** adapts external input/output and delegates reusable domain behavior.

Detailed rules: [Builders](code-architecture/BUILDERS.md), [Handlers](code-architecture/HANDLERS.md), [Dependency Injection and Orchestration](code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md#orchestration-pattern), [Routers and Delegation](code-architecture/ROUTERS_AND_DELEGATION.md), and [CLI Framework](code-architecture/CLI_FRAMEWORK.md).

## Typed Data, Requests, Results, Keys, and Local Types

Prefer typed immutable values where value semantics fit. `*Request` carries operation input, `*Result` represents expected outcomes, `*Data`/`*State` carries named values, `*MetaData` represents derived/display-ready values, and stable keys use typed identities rather than raw strings.

Production Java local variables under `src/main/java` use explicit declared types; Java `var` is prohibited there. Tests, fixtures, generated source, and tooling may define narrower rules independently.

Detailed rules and Bad/Good examples: [Namespaces, Variables, OOP, DRY, and Type Safety](code-architecture/NAMESPACES_VARIABLES_AND_OOP.md#local-variables), [Methods](code-architecture/METHODS.md), and [Requests, Results, Resolvers, and Formatters](code-architecture/REQUESTS_RESULTS_RESOLVERS_AND_FORMATTERS.md).

##### Why

Tavall uses visible types as architecture documentation. Explicit type boundaries make API and domain changes visible during review and refactoring.

## Validation and Mutation Ordering

Validate before mutation. A normal multi-step mutation is:

```text
validate
  -> resolve required dependencies
  -> authorize/check invariants
  -> commit through the authoritative durable boundary
  -> update/invalidate caches and registries
  -> publish typed events/projections
  -> return typed result
```

A different order must document authority, partial-failure behavior, retry ownership, and reconciliation.

Detailed validation/fallback rules: [Validation, Fallbacks, and Anti-Patterns](code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md).

## Concurrency and Operation State

Ordinary off-thread application work routes through Tavall concurrency; platform-affine mutation routes through the owning platform scheduler. Ordinary feature code does not create worker threads or private executors merely to obtain concurrency.

The current checked-in [`AsyncTask`](https://github.com/TavallStudios/TavallMonoRepo/blob/8d3891ec9620e008405f9367b80b0e5c7bd0ab34/tavall-java-tools/tavall-concurrency/src/main/java/org/tavall/internal/utils/concurrent/AsyncTask.java) uses a virtual-thread-per-task executor and exposes `CompletableFuture` completion. Retain an explicitly typed `CompletableFuture<T>` only when completion is part of the caller's contract.

Direct Thread construction is limited to canonical concurrency infrastructure or a JVM/platform/integration API that structurally requires a Thread object, with an explicit reason and lifecycle owner.

Detailed Bad/Good examples and exceptions: [Direct Thread Ownership Pattern](code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md#direct-thread-ownership-pattern).

Planned `ThreadRegistry` and CPU/core-aware inspection/accounting work is tracked in [TavallMonoRepo issue #7](https://github.com/TavallStudios/TavallMonoRepo/issues/7). It is planned infrastructure, not current behavior.

##### Why

Centralized concurrency keeps virtual-thread policy, lifecycle, diagnostics, and future resource balancing behind one owner.

## Tavall Database and Durable Persistence

For Tavall applications using PostgreSQL/JPA, Tavall Database owns persistence runtime mechanics and the entity model. Application architecture consumes the entity classes and persistence contract defined by the checked-in `tavall-database` version.

Shared application documentation does **not** freeze a concrete Tavall Database accessor. Application code does not recreate EntityManager/factory lifecycle, transaction callbacks, JDBC transaction wrappers, duplicate persistence runtimes, or a new application `*Repository` layer.

When required durable behavior is missing, extend `tavall-database` upstream instead of recreating persistence ownership downstream.

Detailed binding rules: [Entity Persistence](code-architecture/ENTITY_PERSISTENCE.md).

##### Why

Persistence ownership is stable even when Tavall Database's concrete API evolves. The module that implements and tests persistence owns that API.

## Runtime, Cached, Distributed, and Keyed State

Classify state by semantics before choosing a collection or class name:

- durable application truth -> Tavall Database entity model/current contract;
- disposable/reloadable/expiring/stale-able fast state -> Tavall Cache;
- runtime identity/definitions/providers/sessions -> Tavall Registry;
- distributed coordination/projections -> owning Redis/distributed boundary;
- in-flight futures/tasks/retries/cancellation -> dedicated typed operation/runtime owner;
- bounded method-local transforms -> local collection that never escapes;
- immutable snapshots/values -> typed immutable data.

Application-owned mutable maps/sets are prohibited by default. Canonical Tavall tools may intentionally expose collection inheritance or low-level/framework operations as part of their accepted contracts; ordinary consumer restrictions must not be confused with tool implementation rules.

Detailed rules: [Registries, Caches, and Persistence](code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md) and [Application-Owned Mutable Maps](code-architecture/APPLICATION_OWNED_MUTABLE_MAPS.md).

## Cross-Storage Mutation

For PostgreSQL-authoritative state, the normal order is:

```text
validate
  -> commit through the current Tavall Database entity contract
  -> update/invalidate Redis/cache/registry projections
  -> publish typed result/event
```

Any alternative documents source of truth, idempotency, durable commit boundary, retry ownership, partial-failure visibility, restoration, reconciliation, audit, and rollback.

Detailed state/recovery rules: [Registries, Caches, and Persistence](code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md#cross-storage-mutation).

## Tavall NEEL Runtime Terminology

- **NEEL** (formerly NLEW) is Tavall's **Multi-Level Dynamic Containers** architecture: **Nodes, Environments, Executors, and Lanes**. Use **NEELs** when referring to multiple NEEL resources or to the collective NEEL system.
- NEEL is a collective architectural category, not a strict parent-child hierarchy and not a one-to-one mapping to an infrastructure-provider object.
- **Workspaces** are physical materialization locations beside worktree locations (remote 1:1) and are not a separate NEEL isolation layer. Source/CI workspaces are operation-scoped exact-source materializations under the shared Executor; they are not implicit children of Environments.
- **Environments are general-purpose ownership/context boundaries.** Registered services default to Environment ownership, but an Environment with zero services is valid. A repository, branch, PR, CI job, Executor invocation, or source Workspace does not create or require an Environment. Relationships between NEELs are explicit, typed, and individually optional. See [NEEL and Service Ownership](NEEL_AND_SERVICE_OWNERSHIP.md).
- **Reusable NEEL contracts and domain behavior live in `tavall-neel`.** Tavall Cloud consumes them and keeps CONTROL, placement/orchestration, adapters, providers, and runtime activation.
- **Executors are a NEEL layer and reusable execution resources.** Tavall CI selects the shared machine Executor for source/build work; Tavall Cloud resolves an Environment when a registered service runtime or an explicitly typed Environment-owned operation requires one.
- Infrastructure and provider vocabulary must remain below Tavall NEEL and executor abstractions. Public Tavall APIs, documentation, and workflows should use Tavall domain identities rather than provider-specific identities or physical workspace paths.

## Platform Boundaries

Platform adapters remain thin. Paper, Velocity, web, Discord, Cloud, and other platform objects/lifecycle mechanics stay in their owning modules. Listeners/controllers/commands adapt typed input/output and do not absorb durable persistence or reusable domain rules.

## Lifecycle and Cleanup

Every long-lived object has an owner. Define creation, registration, replacement, close semantics, partial-startup cleanup, unload behavior, async draining/cancellation, and reverse-order teardown where applicable.

Do not leave generation-owned caches, listeners, tasks, registries, threads, classloaders, database contexts, or subscriptions reachable after unload.

Detailed DI/runtime cleanup rules: [Dependency Injection and Orchestration](code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md#lifecycle-and-cleanup).

## Error Handling

Expected rejections use typed results. Infrastructure failures propagate operation-specific failures. Fallbacks have an owner/reason, remain observable, never report success for a failed required durable write, and define recovery/reconciliation.

Detailed fallback rules: [Validation, Fallbacks, and Anti-Patterns](code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md#fallback-pattern).

## Testing

Test real behavior at the narrowest meaningful boundary and report exactly what ran and what remains untested. Unit, integration, simulation, and E2E boundaries should match the contract being exercised rather than merely maximize test count.

**Temporary organization-wide policy (2026-10-28):** Tavall architecture-test tasks, gates, and task-facing ArchUnit validation tools are suspended while a replacement suite is prepared. Continue the regular Tavall testing stack and do not require or invoke an architecture-test plugin, `architectureTest`, `architectureAnalyze`, `runArchUnitValidation`, or `runCleanJavaArchUnit` during this period. Written architecture rules remain binding for implementation and review.

Detailed testing rules: [Testing and Git](code-architecture/TESTING_AND_GIT.md). Repository workflow and review requirements remain owned by [Git Workflow](GIT_WORKFLOW.md).

## Architecture Review Checklist

Before accepting a change, confirm:

- [ ] This root document and every relevant delegated chapter were read.
- [ ] Repository/module instructions and current Tavall tool contracts were inspected where relevant.
- [ ] Existing canonical Tavall tools were inspected before changing or documenting their API, inheritance, lifecycle, or naming assumptions.
- [ ] Owner/module/package and class/method roles are correct.
- [ ] No new Tavall-owned production type ends in `Repository`; migration debt does not grow.
- [ ] Tavall-owned behavior is DI-managed by default; interfaces are preferred for meaningful behavioral boundaries, not mechanically generated.
- [ ] Consumers prefer useful contracts, but concrete-only `@DelegatesTo` DI registration is valid when no interface is justified.
- [ ] Direct construction of DI-managed implementations is prohibited outside approved composition boundaries.
- [ ] Ordinary production code uses `DependencyAccess` and typed accessors; `IDependencyMap` / `DependencyMap` is not accessed directly.
- [ ] Tavall-managed dependencies resolve through Tavall DI rather than constructor/static-locator ownership.
- [ ] Builders construct typed output; Handler/Service/Orchestrator/Router responsibilities remain distinct.
- [ ] Production Java locals use explicit declared types rather than `var`.
- [ ] Off-thread application work uses Tavall concurrency/owning platform schedulers rather than direct worker-thread ownership.
- [ ] Durable persistence follows Tavall Database's checked-in entity contract without shared docs freezing a concrete accessor.
- [ ] Runtime keyed state is Registry/Cache/distributed/typed operation state rather than consumer-owned mutable maps.
- [ ] Canonical tool collection inheritance is not rejected merely for exposing supported Java collection behavior.
- [ ] Cross-storage authority, ordering, recovery, and reconciliation are explicit.
- [ ] Async/lifecycle cleanup is explicit.
- [ ] Requests/results/keys/state are typed and validation precedes mutation.
- [ ] Tests exercise real contracts and meaningful failure/cleanup paths.
- [ ] Exact source files, owning module/runtime, relevant existing classes/tests, and current delegated policy sections were recorded before implementation edits.
- [ ] For each changed production Java type, the class role, exact sections, and Tavall Java tool applicability or inapplicability are recorded before editing.
- [ ] Regular Tavall unit/contract/integration/runtime/quality/E2E checks appropriate to the change pass; architecture-test execution remains suspended until canonical policy re-enables it.
- [ ] Rust changes were checked against [Rust Code Architecture](RUST_CODE_ARCHITECTURE.md) and its `rust/` chapters; no new `*Repository` type, unchecked `unwrap()`/`expect()`/panic on untrusted input, silent error swallowing, unbounded queue/buffer, hardcoded artificial capacity ceiling without operator-policy justification, or god-module was introduced.
