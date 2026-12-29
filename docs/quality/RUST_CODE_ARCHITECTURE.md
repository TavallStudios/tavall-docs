# Tavall Studios Rust Code Architecture

> **Status:** Active  
> **Authority:** Binding Rust specialization of [Tavall Studios Code Architecture](CODE_ARCHITECTURE.md)  
> **Applies to:** Tavall-owned Rust workspaces, crates, binaries, services, CLIs, native clients, build scripts, and Rust-facing automation

This document specializes [CODE_ARCHITECTURE.md](CODE_ARCHITECTURE.md) for idiomatic Rust. It owns Rust ownership, module and crate boundaries, trait contracts, composition, error semantics, capability guards, bounded resource rules, and Rust anti-pattern bans. The root document and its delegated chapters remain binding; this file does not replace them.

Production examples were inspected in `tavall-web/tavall-link-client/` at commit `c50547c531c89fa279d592a298e3408825c74054`. They show current idioms and current migration pressure; citing a file is evidence, not approval of every line in it.

## Purpose

Tavall Rust architecture optimizes for:

- clear crate, module, and runtime ownership;
- small coherent modules with explicit visibility;
- trait boundaries only where behavior is genuinely shared, substitutable, or lifecycle-owned;
- explicit composition and typed dependency passing instead of hidden global state;
- typed errors, honest failure semantics, and observable recovery;
- capability and security guards evaluated outside prompts and at the moment of use;
- bounded memory, bounded queues, bounded readers, and backpressure;
- deterministic tests at the narrowest meaningful boundary;
- reuse of Tavall primitives mapped natively to Rust rather than emulated Java mechanisms.

Decorative traits, container look-alikes, repository wrappers, and global registries are not architecture. A Rust type is not improved by acquiring a `Trait` suffix, an `Arc<Mutex<HashMap<...>>>` somewhere, or a generic "service" wrapper around an existing typed capability.

##### Why: Rust ownership is architecture

Rust makes ownership and mutability explicit in types. When a design hides ownership behind globals, unbounded channels, or untyped bags, the compiler can no longer help, and lifecycle bugs become runtime incidents instead of compile-time errors.

## Required Reading and Delegation

Before changing Rust architecture:

1. Read this file for Rust invariants and topic routing.
2. Read the relevant shared chapters: [Module Separation](code-architecture/MODULE_SEPARATION.md), [Interfaces and Abstractions](code-architecture/INTERFACES_AND_ABSTRACTIONS.md), [Dependency Injection and Orchestration](code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md), [Validation, Fallbacks, and Anti-Patterns](code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md), [Testing and Git](code-architecture/TESTING_AND_GIT.md), and [Third-Party Tool Boundaries](code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md) where applicable.
3. Read the Rust-specific chapters: [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md), [Rust Concurrency and I/O](rust/RUST_CONCURRENCY_AND_IO.md), and [Rust Testing and Lint](rust/RUST_TESTING_AND_LINT.md).
4. Inspect `Cargo.toml`, `Cargo.lock`, feature flags, `build.rs`, workspace members, the owning composition root, and existing behavior tests. Treat dependency edges and features as architecture, not packaging trivia.
5. For each changed or added production Rust module or type, record its ownership role, composition/lifecycle owner, applicable Tavall primitives (and why inapplicable primitives are not used), error contract, capability boundary, and concurrency/I/O behavior before editing.

When a rule concerns an existing Tavall tool or primitive, inspect the canonical specification under [`primitives/`](primitives/README.md) and the owning implementation before changing guidance. Rust implementations must preserve the primitive contract even when the syntax differs.

The organization-wide Java architecture-test suspension does not authorize ignoring written architecture rules. Rust lint rules listed in [Rust Testing and Lint](rust/RUST_TESTING_AND_LINT.md) are proposals until accepted and implemented in the Tavall Lint rule pack.

### Required Rust Topic Routing

| Topic being changed | Required document |
| --- | --- |
| Workspace/crate ownership, module layout, visibility, features, binary vs library, `build.rs`, god-modules | This document, plus [Module Separation](code-architecture/MODULE_SEPARATION.md) and [Module Types](MODULE_TYPES.md) where module classification is involved |
| Traits, object safety, generics vs trait objects, decorative traits, forwarding wrappers | This document and [Interfaces and Abstractions](code-architecture/INTERFACES_AND_ABSTRACTIONS.md) |
| Composition root, dependency passing, closures, global statics, `OnceLock`, lifecycle disposal | This document, [Dependency Injection and Orchestration](code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md), and [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) |
| Error enums, `Result`/`Option`, unwrap/expect/panic policy, fallback, recovery, validation ordering | This document and [Validation, Fallbacks, and Anti-Patterns](code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md) |
| Capability/security guards, path containment, secrets, audit, subprocess policy | This document and [Rust Concurrency and I/O](rust/RUST_CONCURRENCY_AND_IO.md) |
| Bounded readers, buffers, queues, capacity limits, backpressure, memory ownership | This document and [Rust Concurrency and I/O](rust/RUST_CONCURRENCY_AND_IO.md) |
| Tokio task lifecycle, cancellation, `Drop`, locks, child processes, stderr draining, transport tiering | [Rust Concurrency and I/O](rust/RUST_CONCURRENCY_AND_IO.md) |
| Mapping of every Tavall primitive (DI, lifecycle, registry, cache, storage/DB, CLI, logging, EventBus, config) | [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) and the owning [primitive specification](primitives/README.md) |
| Unit/integration test layout, in-memory pipes and fakes, `cargo test`, `cargo clippy`, Rust Tavall Lint rules | [Rust Testing and Lint](rust/RUST_TESTING_AND_LINT.md) and [Testing and Git](code-architecture/TESTING_AND_GIT.md) |
| Lint rule-pack schema, fingerprints, baselines, and enforcement lifecycle | [Tavall Lint — TECHNICAL](TAVALL_LINT_TECHNICAL.md) and [Tavall Lint — DESIGN](TAVALL_LINT_DESIGN.md) |
| Third-party crates, native libraries, vendor binaries, and wrappers | [Third-Party Tool Boundaries](code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md) and this document |
| CLI commands, exit codes, output contracts, and adapters | [CLI Framework](code-architecture/CLI_FRAMEWORK.md), [CLI Architecture](CLI_ARCHITECTURE.md), and [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) |
| Module ownership, NEEL terms, and deployment identity | [NEEL and Service Ownership](NEEL_AND_SERVICE_OWNERSHIP.md), [Module Types](MODULE_TYPES.md), and [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) |

### Conflict Rule

This specialization must not silently contradict [CODE_ARCHITECTURE.md](CODE_ARCHITECTURE.md). Where Java mechanisms do not exist in Rust, this document maps the invariant to the native Rust mechanism instead of copying the Java syntax. If Java-specific syntax and a Rust-native invariant appear to conflict, follow the root invariant and record the mapping here or in [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md).

## Ownership and Module/Crate Boundaries

### Crate and module ownership

- A **crate** is a Cargo compilation, dependency, feature, and release boundary. Create a new crate only when independent dependency edges, reuse, feature selection, test ownership, or release cadence require it.
- A **module** owns one domain or role inside a crate. Name modules by domain and purpose (`harness/stdio.rs`, `transport/credit.rs`, `computer/permissions.rs`, `environment/uploads.rs`), not by generic buckets.
- A binary crate is an **adapter and composition root**, not a second place to implement domain behavior. `src/main.rs` or `src/bin/<name>.rs` parses input, composes the runtime, delegates to typed modules, and maps results to exit codes.
- Put reusable production logic behind a library root (`src/lib.rs`) when another crate, an integration test, or a second binary must consume it. Do not require callers to launch your binary and parse its standard output.
- A Cargo workspace is justified by real shared dependency/version policy or multiple independently owned crates. A workspace is not automatically a runtime, service, or deployment boundary.
- Keep platform-specific code inside the module that owns the platform (`#[cfg(target_os = "windows")]`, `#[cfg(unix)]`, platform submodules). Domain consumers depend on a typed adapter or trait, never on raw OS handles leaking across module boundaries.
- `build.rs` is build mechanics only. It must be deterministic, must not fetch from the network, read secrets, call external services, perform runtime work, or hide domain behavior. Limit it to declared build outputs such as generated constants or embedded assets.

### Layout and visibility

- Prefer `pub(crate)` and private items. `pub` is an external API promise and needs a consumer, a documented contract, and test coverage.
- Avoid `pub use` walls and glob re-exports that make module ownership invisible. Re-export only the stable crate API, not internal types merely for convenience.
- Organize a domain module so `mod.rs` owns the contract and shared types, while child modules own distinct mechanics. In `tavall-link-client`, `harness/mod.rs` owns the `Harness`, `Chat`, and `Happening` contracts; `harness/stdio.rs` owns line-delimited child JSON-RPC; `codex.rs`, `claude.rs`, `acp.rs`, and `engine.rs` own per-provider protocol adapters.
- Keep feature flags aligned with ownership. A Cargo feature may compile out a capability boundary (`private-session`, `tray`, `computer-use`), but it must not create a second competing implementation of the same behavior. Security-relevant features must fail closed when omitted: guest builds must not offer a capability they cannot enforce.
- Commit `Cargo.lock` for binaries, services, and deployable clients. Pin or bound dependency identities through the owning repository and treat third-party crates/native libraries under [Third-Party Tool Boundaries](code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md).

### God modules

- Target cohesive production modules of roughly 300 to 400 non-test lines. A production file crossing **800 non-test lines**, excluding `#[cfg(test)]` blocks and generated code, is a god-module finding and must split by responsibility or carry an explicit migration record and stop growing.
- `main.rs`, `mod.rs`, and `lib.rs` are routing/composition seams. They must not absorb protocol parsing, persistence, capability policy, UI rendering, and process supervision beside their wiring role. A `main.rs` containing domain implementations beyond entry wiring is migration pressure, not a layout pattern to copy.
- Split by reason to change, not by line count: framing codec vs flow control (`transport/wire.rs` vs `transport/credit.rs`), safety latch vs tool catalog vs audit (`computer/safety.rs`, `computer/tools.rs`, `computer/audit.rs`), file policy vs HTTP transport (`environment/files.rs` vs `environment/serve.rs`).
- Do not create a second module for the same concern merely to move code out of a large file. Ownership and public contracts must move with the code.

### Vague module and role names

- Banned new module/directory names: `util`, `utils`, `common`, `misc`, `helpers`, `manager`. Banned new role suffixes for application behavior: `Manager`, `Helper`, `Util`, `Utils`, `Common`.
- Use a real role: `Handler`, `Reader`, `Writer`, `Router`, `Resolver`, `Registry`, `Cache`, `Orchestrator`, `Runtime`, `Policy`, `Authority`, `Guard`, `Codec`, `Adapter`, `Provider`.
- `*Store` is not a loophole for a renamed repository. Use `Store` only when the type genuinely owns keyed storage with a distinct contract (for example a cryptographic keystore); otherwise name the capability that actually exists.

##### Why: ownership before syntax

A Rust module is a privacy and dependency boundary. Clear module names and small files let reviewers see who owns a mutation, which items are public, and where a new dependency edge is being introduced.

### Prohibited Repository and Evasion Names

**New Tavall-owned production Rust types whose name ends in `Repository` are prohibited.** This applies to structs, enums, traits, type aliases, and modules that model an application persistence layer.

Rejected names include `PlayerRepository`, `AccountRepository`, `PostgresAccountRepository`, `RepositoryImpl`, `RepositoryAdapter`, `RepositoryStore`, `RepositoryHandle`, and `DataRepository`.

Do not evade the prohibition with a rename that preserves a generic CRUD wrapper around a database client or files. Ordinary durable state belongs to the database module or the Tavall Database entity contract; file-backed owner state belongs to a typed record owner with atomic publication, locking, containment, and recovery.

Name persistence-adjacent behavior for what it actually does:

- `HistoryReader`, `AuditWriter`, `SnapshotPublisher`, `ImportHandler`, `ExportWriter`, `GrantLedger`, `AllowedBrowserList`, `SessionFile`, `RecoveryClock`;
- existing cryptographic custody modules (`keystore.rs`, `keys/`) keep their domain names; they are not a template for a data repository;
- database adapters expose domain operations from a persistence module and keep pool/transaction types private to that module.

Third-party, framework-owned, or externally defined types may retain `Repository` when unavoidable at an integration boundary, inside the owning wrapper only.

##### Why: Repository hides ownership

`Repository` repeatedly becomes a generic wrapper that preserves obsolete mechanics and hides whether the state is durable truth, disposable cache, or keyed runtime identity. The ban forces Rust code to name the real capability and the real authority.

## Traits and Meaningful Behavioral Contracts

A trait is valuable when it defines a behavioral boundary that has semantic consumers, substitution needs, lifecycle ownership, or test seams. A trait is not a decoration added to every struct.

### When a trait is justified

| Role in Rust | Trait expectation |
| --- | --- |
| Provider/protocol adapter (`Harness`, `Chat`, `Desktop`, `Tray`, transport, clock, random source) | Trait boundary at the consumer-facing contract; concrete adapter owns vendor/OS mechanics |
| Runtime capability with multiple implementations or test fakes | Trait or explicit closure/generic boundary when substitution is real |
| Lifecycle owner (`Runtime`, `Environment`, `Engine`) | Trait only if independently replaced, mocked at a boundary, or consumed across a crate boundary; otherwise concrete owner |
| Pure data/values (`Settings`, `Grants`, `PromptSend`, `Outcome`, `AuditEntry`, error enums, config) | No trait; immutable typed values and methods |
| Builder/parser/serializer/formatter | Trait optional; add only for a real shared behavioral contract or pluggable format |
| Registry/Cache/storage primitives | Follow [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) and the primitive contract; do not invent ornamental wrapper traits |

- Prefer `Arc<dyn Trait + Send + Sync>` at runtime-polymorphic boundaries that are shared across tasks or stored in runtime state (`Arc<dyn Harness>`, `Arc<dyn Chat>`, `Arc<dyn Desktop>`). Use generics (`impl AsyncRead + AsyncWrite + Unpin + Send`) where static dispatch avoids allocation or enables in-memory test streams.
- For object-safe async traits, use a boxed future alias such as `type Reply<T> = BoxFuture<'static, Result<T, String>>;` or an explicit typed error. If a trait must be object-safe and `Send + Sync`, document that in the trait declaration and test it with an `Arc<dyn Trait>` use site.
- Keep trait methods narrow, typed, and behavior-oriented. Use `Result<T, TypedError>` for new library contracts, not `Result<T, String>` except at user/CLI/wire boundaries.
- Trait methods must be cancellation-safe when called from a cancellable task: dropping the future must not leave partial owned state or leaked registrations. They must not panic for expected failures and must not perform hidden blocking work on an async executor thread.
- Implementations must honor the contract's error semantics. A fake and the production adapter return the same typed outcome categories so tests prove the real boundary.

### Decorative traits and forwarding wrappers

Do not create:

- empty marker traits without a behavioral contract; a type-state or sealed marker trait needs an explicit architectural reason and documentation;
- `FooTrait` / `IFoo` wrappers whose only purpose is mirroring a concrete struct with one implementation and one consumer;
- forwarding structs/traits that restate an existing capability API without adding policy, translation, ownership, or lifecycle;
- traits that expose raw mutable maps, database pools, loggers, or storage clients instead of the domain operation;
- an abstraction layer merely to avoid calling `tavall-*`-style typed capability APIs or existing Rust modules directly.

A single implementation can still justify a trait when it protects a cross-module behavioral contract, a platform boundary, a test/substitution seam, or a lifecycle owner. Give that reason in the module documentation.

##### Why: contracts carry meaning

A trait should tell a reader what behavior is substitutable and which assumptions consumers may make. A trait copied from a struct signature adds compile time and indirection without creating a boundary.

## Explicit Composition and Dependency Passing

### Composition root

- Each process has one composition root at the executable entry (`main.rs`, `src/bin/<name>.rs`, or an explicit `Runtime::compose` invoked there). It loads and validates configuration, constructs concrete adapters, wires `Arc` handles and policy closures, and starts the owning runtime.
- Rust uses explicit composition rather than a DI container. Constructor/field injection from the composition root is the native translation of the DI primitive; a container look-alike is prohibited.
- Consumers receive typed collaborators directly through constructor parameters, function parameters, or a narrow typed dependency bundle. Do not pass `Box<dyn Any>`, `TypeId` maps, string keys, or raw dependency maps.
- A single graph belongs to one runtime generation. Module reload, worker generation, or `Environment` replacement builds its own graph and disposes it; it must not reach into a process-global graph from a previous generation.
- Request handlers and operation consumers remain stateless. Mutable per-request data lives in locals; cross-request state lives in an explicitly owned `Environment`, `Engine`, `Runtime`, `Safety`, registry, or cache.
- Runtime policy that can change while the process is alive (grants, emergency stop, capability switches, settings revision) is injected as a typed live policy (`Box<dyn Fn() -> Grants + Send + Sync>`, `Watch`, `LaunchGuard`) and evaluated at operation time. Do not cache a startup snapshot as authorization for a later action.

### Dependency passing rules

- Prefer the narrowest contract: pass `Arc<dyn Harness>` or a specific typed handle rather than an entire application context. If a constructor or function needs more than four or five collaborators, treat it as a design-review signal: split responsibilities, pass a focused domain bundle, or make sequencing explicit in an orchestrator.
- A dependency bundle is valid when several consumers share one durable domain boundary (for example a borrowed `DispatchDeps` holding a clock, session store, port, and CLI adapter). Do not create a generic `Services`, `Context`, or `Deps` bag used by one function.
- Cloning an `Arc<T>` shares ownership of a handle; it does not transfer lifecycle ownership. The owner still holds the shutdown/cancellation handle and is responsible for draining, aborting, awaiting, and releasing the resource.
- Construction-only helpers (`from`, `new`, `parse`, `builder`) return typed values or typed errors. They must not read ambient environment variables, touch global state, spawn tasks, open capabilities, or resolve runtime collaborators.

### Global state and hidden composition

- `static mut` is prohibited.
- `static`/`OnceLock`/`LazyLock`/`OnceCell` must not own a service locator, dependency graph, trait-object registry, mutable keyed store, or shadow cache. A global `Mutex<HashMap<...>>` is a hidden registry with no lifecycle owner.
- Narrow process-wide facts are allowed with an explicit owner: OS single-instance locks, immutable build/executable identity, one-time TLS provider installation, or process-level status/UI state whose owner is documented and whose tests isolate it. Prefer a struct field or explicit `Arc` passed from the composition root whenever a runtime generation exists.
- No hidden dependency discovery through process environment reads inside domain handlers. Read allowlisted environment overrides only in the composition root/bootstrap/config loader.
- Do not leak process-wide test or runtime state through `OnceLock` when dependency injection can pass the value explicitly. If a process singleton is unavoidable, document its owner, lifetime, reset/isolation strategy, and why generation scoping is not applicable.

##### Why: explicit edges are testable edges

Passing dependencies explicitly lets the compiler verify availability, lets a test substitute an in-memory boundary, and lets a reload generation dispose its own graph. Global statics hide the edge, survive unload, and make parallel tests fight over process state.

## Typed Errors and Honest Failure/Recovery Semantics

### Typed error contracts

- Expected outcomes and rejections are typed: `Result<T, E>` where `E` is a domain error enum (`Outcome`, `Blocked`, `Refusal`, `FileError`, `KeyError`, `Probe`, `AttemptError`). Implement `Display` and `std::error::Error` where the error crosses a generic boundary; manual implementations are fine, and `thiserror` is optional rather than mandatory.
- `Option<T>` represents absence, not failure. Do not collapse a parse, I/O, security, or protocol failure into `None` to avoid handling it.
- `Result<T, String>` is acceptable at a CLI/user/protocol translation boundary where the message is the product output, or in legacy modules being migrated. New library and cross-module contracts expose a typed error that callers can match and map to status, exit code, retry decision, or close code.
- Infrastructure failures propagate to the boundary that owns the outcome. A boundary maps errors to status codes, exit codes, retry decisions, or user-safe messages; it must not turn a failed required write, denied permission, or malformed untrusted frame into apparent success.
- Partial failure and compensation are explicit. If one step succeeds and a later required step fails, document what is durable, what is rolled back, what is retried, and what the caller observes.

### Unchecked unwrap, expect, and panic

- Do not call `.unwrap()` or `.expect()` on requests, JSON, wire frames, environment variables, CLI values, files, child-process output, locks, channels, or any value derived from external input.
- Allowed narrow uses are locally proven invariants: converting a fixed-size digest to `[u8; 32]`, indexing a compile-time literal table after bounds are guaranteed by construction, or a `const`-checked provider. Keep the proof adjacent and prefer a typed helper over a scattered `expect`.
- Use `let ... else`, `ok_or_else`, `map_err`, `?`, `match`, `try_into`, and checked/saturating arithmetic at untrusted boundaries. Validate lengths before indexing slices.
- For a poisoned mutex, recover with `unwrap_or_else(|poison| poison.into_inner())` only when the guarded data still satisfies its invariants. For security-critical state (certificate/key state, authority records), return a typed error instead of continuing with potentially corrupted state.
- `panic!`, `todo!`, `unimplemented!`, and `unreachable!` are not input validation. `unreachable!` requires a proof comment describing why the state cannot occur. In release builds where `panic = "abort"` is selected, any panic terminates the process; treat panics as process-level bugs, not recoverable control flow.
- Do not use `catch_unwind` as ordinary error handling. It is limited to FFI/plugin boundaries where a foreign panic must be contained; state the boundary and recovery behavior.

### Silent error swallowing

- Do not discard a fallible result with `let _ = ...`, `.ok()`, `unwrap_or_default()`, or an empty `Err(_)` arm when the failure affects protocol correctness, security, durability, user-visible output, or process lifecycle.
- Best-effort cleanup and secondary signals may discard an error only with an adjacent comment naming why it is safe (`// Best-effort: process is already terminating`, `// Best-effort: failed secondary notification`). Examples include aborting already-cancelled tasks, removing a temporary file after a failed rename, or logging a secondary cleanup failure.
- Never log an error at a lower layer and then return `Ok(())` or an empty value to hide it. Return a typed failure or an explicitly modeled degraded result with an owner and reason.
- `let _ = socket.write(...)` on a protocol path must become a typed failure, a close decision, or a deliberate drop policy. "The write failed, continue as if sent" is not an acceptable protocol state.
- Errors crossing a redaction boundary must be cleaned and bounded before logging or display; raw errors may contain paths, tokens, URLs, or personal data.

### Validation before mutation

A normal multi-step mutation is:

```text
validate typed input and lengths
  -> check capability / permission / safety latch
  -> canonicalize and contain paths
  -> commit through the owning durable authority
  -> update or invalidate caches and registries
  -> publish typed events / results
```

- A different order documents authority, idempotency, commit boundary, partial failure, retry owner, reconciliation, and rollback.
- Validate required fields, enum values, numeric ranges, byte/character limits, path containment, and security gates before side effects. For filesystem operations, canonicalize and recheck containment after blocking work where a symlink swap or rename could occur between check and use.
- A cache, registry, or in-memory state update never substitutes for a failed authoritative write. Do not report success for a durable operation until the authoritative commit (or an explicitly durable journal) has succeeded.

### Recovery and fallback

- Every fallback has an owner, trigger, observable signal, and exit condition. It must not fake success for a required write or a denied capability.
- Retries are bounded, cancel-aware, and idempotent: exponential backoff with a cap (for example `MAX_BACKOFF` in the reconnect loop), explicit retry ownership, and no retry loop that ignores shutdown or spins forever.
- Recovery that gates security uses a monotonic or connection-counted clock, not wall-clock jumps. The inspected private-session recovery clock counts only while connected to Tavall and treats wall time as an ending bound, never a speed-up.
- Persist sufficient status for an external supervisor or user to distinguish connecting, connected, refused, paused, stopped, and failed states. Do not silently reset LKG state or leave a half-active replacement generation.
- File-backed recovery quarantines damaged or unsealed records instead of overwriting them (`List::Changed`, `List::Unreadable`, `Recovery::Damaged`), keeps the previous file aside where appropriate, and requires an explicit local repair action.

##### Why: honest failures are operable

A typed error tells the caller whether to retry, refuse, close one stream, or stop the process. Swallowed errors turn a bounded failure into corruption, a hung peer, or a false success that an operator cannot diagnose.

## Capability, Security, and Trust Guards

- Treat tunnel frames, HTTP requests, JSON-RPC, WebSocket messages, file contents, child-process output, browser/extension messages, and CLI arguments as untrusted until validated.
- Deny by default. Remote peers, prompts, models, and control messages cannot grant capabilities, widen device permissions, or change local security policy. Local capability state is the ceiling; a session receives the intersection of the device ceiling and its request (`PermissionSet::intersect`).
- Recheck live grants at the moment of use. `Environment` reads grants through an injected closure for every request and operation; `LaunchGuard::check()` rechecks immediately before a harness process starts or is reused; `Safety::check_input()` and `check_read()` gate computer-use actions and streams.
- Keep sensitive policy outside model prompts. Authorization, path containment, URL allowlisting, subprocess arguments, and secret handling are local code decisions.
- Canonicalize and contain filesystem paths: reject `..` traversal, symlink escapes, absolute-escape results, reserved names, and control characters. Recheck `can_read_path`/`can_write_path` after blocking reads where the tree could change. Return typed `FileError::Denied`/`Invalid`/`Failed` outcomes rather than falling back to a wider directory.
- Write private files atomically: temp file with owner-only mode, write, rename; create config directories with private permissions. Never write world-readable secrets or token files. Bound file reads before loading content.
- Protect secrets in memory and at boundaries: zeroize key material on drop (`Zeroizing`), use constant-time comparison for bearer tokens and secrets, never serialize raw key bytes into status/RPC responses, never include tokens in errors, logs, URLs, or argv. Audit arguments must be redacted (typed text replaced by length, URL queries/fragments stripped, secret-named keys masked).
- Emergency stop is a latched, persisted local safety control. When stopped, input, streams, and browser actions are refused, running streams end, and typing stops between characters. Only local owner action clears it; remote calls cannot resume.
- High-risk actions (computer input, browser automation, file write, subprocess launch, remote provisioning) produce auditable outcomes with bounded, redacted arguments and rate-limited logs for repeated refusals.
- Supply chain is security architecture: pinned lockfiles, wrapper ownership for third-party crates/native libraries, clean-room/license compliance, no secrets or network in `build.rs`, and feature-gated security boundaries that fail closed.

### Secrets, logs, and errors

- Never interpolate tokens, pairing secrets, passwords, raw authorization headers, private keys, typed browser/computer text, or personal data into logs, error strings, panic messages, metrics labels, or status files.
- Redact or summarize untrusted error bodies before placing them in a user-visible or persisted message (`clean_reason` truncates and removes control characters). Keep the full cause out of logs unless it is safe to expose.
- Security-relevant log lines are rate limited. A repeated refusal must not let an attacker fill the activity log; the private-session journal caps repeats and refusal volume per hour.

### Unsafe code and FFI

- Safe Rust is the default. `unsafe` is confined to platform/FFI/native-binding modules with a documented contract and a `// SAFETY:` comment immediately above every `unsafe` block explaining the invariant.
- Unsafe code must not be introduced to bypass bounds checks, lock rules, lifetime checks, or error handling. Public wrappers around unsafe internals expose a safe typed API and validate all inputs at the boundary.
- `static mut` is prohibited. FFI callbacks must not unwind across the boundary; catch panics at the boundary if foreign code can call back into Rust.

##### Why: local authority prevents remote escalation

A remote peer or model can only exercise capabilities that local code already permitted. Rechecking live at the operation boundary closes the gap between a stale check and the action, while atomic private writes and redaction prevent leaks during failure paths.

## Bounded I/O, Memory, and Capacity

### Unbounded queues and buffers

- No unbounded channel (`mpsc::unbounded_channel`, `UnboundedSender`, std `mpsc::channel()` used as a queue) on a network, protocol, per-item, or user-driven path. Use bounded `mpsc::channel(capacity)` and choose backpressure (`send().await`), rejection (`try_send`), or explicit drop/close policy when full, with an observable signal.
- A broadcast channel is bounded; handle `RecvError::Lagged` explicitly. A slow subscriber must not silently miss events while the system reports normal delivery.
- Do not buffer an entire untrusted stream before validating its size. Read headers with a fixed maximum, validate length fields before allocation, enforce line and frame limits while reading (not after `read_until`/`read_line`), and bound decompression output.
- No unbounded `HashMap`/`Vec` used as a cache or registry. Every cache has capacity and/or TTL plus eviction; every registry has a runtime owner and unload cleanup. Uploads, audit logs, activity logs, replay windows, and pending-request maps all have caps and cleanup.
- Prefer streaming and ownership transfer over cloning large payloads per frame. Use bounded compression only when it reduces size; never decompress without a maximum output bound.

### Capacity ceilings are operator policy

Two different kinds of limits must not be conflated:

- **Protocol or wire constants** are fixed by a documented protocol or safety invariant (header size, frame length, handshake byte cap). State the protocol/spec reason next to the constant.
- **Operational capacity limits** are operator policy: max concurrent sessions, connection ceilings, queue capacities, per-stream credits, concurrent handshakes, active streams, browser/upload counts. They belong to a typed, validated policy/config object (with documented defaults, rationale, failure behavior, and a config key or construction parameter). Hardcoded magic values such as `4`, `8`, `64`, or `2048` in capacity positions are prohibited for new code unless an explicit policy comment identifies the owner and why configuration is not yet available.

- Capacity refusal must be explicit and typed (`busy`, `stream_limit`, `429`, typed close code, backpressure) and must not silently drop required work or hang the caller.
- Existing constants in `tavall-link-client` such as `max_sessions: 4`, `MAX_HANDSHAKES = 8`, `MAX_BROWSERS = 64`, and `streams.len() < 64` are current behavior to audit and migrate into validated policy; they are not precedent for new hardcoded ceilings.
- A temporary anti-DoS bound may be hardcoded only with a named security rationale and a DOC TODO or issue to convert it to operator policy.

##### Why: bounded memory is a safety property

Every unbounded buffer is an outage waiting for a slow consumer or a hostile frame. Bounded queues convert memory exhaustion into an explicit, observable backpressure or refusal decision, and configurable capacity lets operators size the process for their machine without code changes.

## Banned Anti-Patterns

| Anti-pattern | Why it is banned | Required replacement |
| --- | --- | --- |
| New `*Repository` types and rename evasions | Hides real durable authority behind generic CRUD wrappers | Name the real capability; use database module/entity contract or typed file-record owner |
| `.unwrap()`/`.expect()` on input, protocol, network, locks, files, CLI/env, or child output | Turns expected failure or hostile input into a process panic | `Result`, `?`, `ok_or_else`, `let ... else`, checked bounds, typed poison errors |
| `let _ = fallible()`, `.ok()` as statement, empty `Err(_)` arm | Hides failed required work, protocol errors, or revocation checks | Typed error propagation or explicitly commented best-effort cleanup |
| `mpsc::unbounded_channel`, unbounded `read_to_end`/`lines`, unbounded maps | Memory exhaustion and lost backpressure | Bounded channel + overflow policy; capped readers; bounded cache/registry |
| Hardcoded `MAX_SESSIONS`/`MAX_STREAMS`/`Semaphore::new(8)`-style ceilings | Bakes operator policy into code without rationale or flexibility | Typed capacity policy/config with validation and documented defaults |
| God modules/files (over 800 non-test lines, unrelated concerns, `main.rs` domain dump) | Every change touches one file and ownership is invisible | Split by reason to change; thin entry/composition modules |
| `static`/`OnceLock` service locators, global mutable maps, hidden dependency graphs | Erases ownership, breaks generation isolation and deterministic tests | Composition root + explicit typed handles; narrow documented process facts only |
| Decorative traits, forwarding wrappers, `Manager`/`Helper`/`util` buckets | Adds indirection without a behavioral contract or boundary | Concrete type, real capability name, or justified behavioral trait |
| Blocking calls/locks on Tokio workers, lock guard held across `.await`, `std::thread::sleep` | Starves runtime workers and deadlocks the executor | `tokio::fs`/`spawn_blocking`, scoped sync locks, `tokio::sync::Mutex` only across await, `tokio::time` |
| Detached untracked tasks and unowned child processes | Work and pipes outlive their owner; shutdown hangs or leaks | Track `JoinHandle`/`JoinSet`, cancellation token/watch, explicit kill + wait/reap |
| Panics for input validation, slice indexing from wire lengths, `todo!`/`unimplemented!` in production | Crashes shared process on a single bad frame | Validate lengths/enums, return typed refusal/error, `Edge Case` comments only for proved invariants |
| `serde_json::Value` and stringly keys through domain logic | Loses type safety and contract visibility | Parse at boundary into typed structs/enums/newtypes with validation |
| Self-CLI subprocess IPC or parsing own stdout | Serializes, loses types, adds failure modes and latency | Call typed Rust APIs directly; adapter only at process boundary |
| Logging secrets/PII, double-logging a failure, logs as audit or durable record | Leaks credentials, duplicates noise, loses reliable evidence | Log once at outcome boundary; redact; use durable audit/file authority |
| `unsafe` without `// SAFETY:` or `static mut`; blanket `#[allow]` | Unproved memory safety and hidden lint debt | Safe wrappers, `// SAFETY:` proof, scoped reasoned allows |
| `build.rs` network/secrets/side effects, unpinned third-party crates | Supply-chain and build reproducibility risk | Build mechanics only; pinned lockfile; wrapper boundary and SSOT review |

## Testing and Verification

- Test real production behavior at the narrowest meaningful boundary: protocol codecs, bounded readers, frame isolation, permission intersections, safety latches, state machines, and cancellation/cleanup paths.
- Unit tests live beside the module in `#[cfg(test)] mod tests`; public integration behavior lives under `tests/` when the crate exposes a library API. Feature-gated behavior must be compiled and tested in both enabled and disabled configurations.
- Fake only true external boundaries: OS desktop/browser, harness processes, clocks, network peers, or filesystem roots. Do not mock the subject under test. Use in-memory duplex streams (`tokio::io::duplex`) and fake trait implementations that record calls, return typed failures, and assert cleanup.
- Tests are deterministic: temp directories per test, ephemeral loopback ports only when real sockets are under test, no fixed sleeps for synchronization, bounded waits/`tokio::time::timeout`, injected clocks or step counters, and serialized global-environment mutation.
- Report exactly which commands ran and which feature combinations or hardware/OS paths remain untested. `cargo test`, `cargo clippy`, and `tavall-lint` Rust rule expectations are owned by [Rust Testing and Lint](rust/RUST_TESTING_AND_LINT.md).

### Test boundaries and fakes

- A transport, HTTP parser, JSON-RPC peer, or framing state machine is tested over `tokio::io::duplex` or an injected `AsyncRead + AsyncWrite` type, not by spawning a real external service. Use a real loopback socket only when socket/TLS/HTTP library behavior is what the test verifies.
- Subprocess supervision is tested with a deterministic local fake or test helper process, with explicit stderr drain, timeout, kill, and wait/reap assertions. Never call a third-party CLI in a unit test.
- A test that proves cancellation or cleanup must assert the cleanup: pending waiters removed, tasks ended, child reaped, streams closed, temp files gone, and grant revocation observed within a bound.
- Prefer injected policy closures (`LaunchGuard`, `grants`, `find`, clock/time function) over mutating process-global state for tests. When a process singleton is unavoidable, isolate it behind a serialized test guard and document the constraint.

##### Why: tests must prove the boundary that can fail

The bugs that matter in Rust I/O and lifecycle code live at cancellation, overflow, poisoning, and cleanup boundaries. In-memory pipes and typed fakes exercise those paths deterministically without depending on a real desktop, browser, or network.

## Review Checklist

- [ ] Every changed/added Rust module records its owner, role, lifecycle generation, primitives, and concurrency/IO contract before editing.
- [ ] Crate/workspace/module boundaries reflect real ownership; no generic `util`/`common`/`misc`/`manager` bucket or god-module was added.
- [ ] No new production type ends in `Repository` or uses a `RepositoryImpl`/`Adapter`/`Store` evasion.
- [ ] Traits exist only for meaningful behavioral contracts; no empty marker traits, forwarding wrappers, or raw-container traits.
- [ ] Composition root builds the graph; consumers receive explicit typed collaborators; no global service locator, hidden `OnceLock` registry, or ambient env read in domain code.
- [ ] Expected rejections and infrastructure failures are typed `Result`s; `Option` is not used to hide failures; new library contracts avoid `Result<_, String>`.
- [ ] No unchecked `unwrap()`/`expect()` on untrusted, protocol, network, lock, file, env, or child input; panics are not validation.
- [ ] No silent error swallowing on security, durable, protocol, or user-visible paths; any best-effort discard has a reason comment.
- [ ] Validation precedes mutation; capability, permission, safety, and path containment checks run at the operation boundary and are rechecked where TOCTOU risk exists.
- [ ] Live grants, emergency stop, and launch guards are checked outside prompts and immediately before sensitive operations.
- [ ] Secrets are not logged, embedded in errors, serialized in status, or passed through untrusted channels; audit arguments are redacted; private files are atomic and owner-only.
- [ ] Every queue, channel, buffer, cache, registry, upload set, and log has a bound and an explicit overflow/eviction/failure policy.
- [ ] Capacity limits are typed operator policy or documented protocol/security invariants; no new hardcoded artificial connection/concurrency ceilings.
- [ ] Tokio tasks are owned/tracked; cancellation, `Drop`, and shutdown paths abort/await/reap resources.
- [ ] No blocking call or lock guard crosses `.await`; locks have a single order and no await/I/O under lock.
- [ ] Child processes are launched without a shell, with fixed/validated argv and env, stderr drained or explicitly nulled, and killed + waited on cleanup.
- [ ] Bounded line/frame readers enforce the cap while reading and before allocation; an oversized frame cannot kill unrelated streams/peers.
- [ ] Tests cover success, failure/refusal, cancellation, cleanup, and feature-disabled paths with in-memory pipes/fakes where possible.
- [ ] `unsafe` has a `// SAFETY:` proof and stays inside a platform/FFI boundary; `static mut` is absent.
- [ ] Proposed Rust lint rules in [Rust Testing and Lint](rust/RUST_TESTING_AND_LINT.md) were considered; new suppression comments state a reason.

## DOC TODO:

- [x] Land these Rust chapters with the `DOCUMENT_ROUTING.yml` routes and README index entries (completed 2026-12-29).
- [ ] Re-pin proposed Rust rules in `tavall-lint-rules.json` with the integration commit SHA and refreshed section digests; keep them `proposed` + `shadow` until adapters are implemented and shadow-validated.
- [ ] Implement the proposed Rust lint checkers (unique engine keys in the rule pack, checkers under `scripts/ci/tavall_lint/rules_rust.py`, registration in `lint_shadow.py`) and add reciprocal category links in `tavall-lint`.
- [ ] Adopt a pinned `rust-toolchain.toml`, `Cargo.lock` policy, `cargo fmt --check`, and workspace Clippy lint configuration in Tavall Rust repositories and CI.
- [ ] Migrate inspected `tavall-link-client` debt: split `src/main.rs` domain concerns, replace `mpsc::unbounded_channel` paths, remove `.lock().unwrap()` in shared/async paths, bound line readers during read, and convert hardcoded capacity constants to validated operator policy.
- [ ] Add canonical Rust production-example links only after the cited files are validated on `tavall-web` main; do not turn a working branch into canonical reference architecture.
- [ ] Reconcile this specialization with `primitives/CONFIG.md` when a canonical Config implementation lands, and update [Rust Primitives Mapping](rust/RUST_PRIMITIVES_MAPPING.md) in the same change.
- [ ] Review the 800-line god-module threshold and all proposed rule severities against the first shadow run before promoting any rule to `binding-ready`.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/RUST_CODE_ARCHITECTURE.md` | 2026-12-29 6:30 AM PST | Rust architecture specialization integrated against `tavall-docs` main `44b85f7703e08c58a71ea9342e1a1024f0660efd`. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-29 | Shared quality policy is GitHub-owned in this pass; no Notion twin requested. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-29 6:30 AM PST | GitHub | `CREATED` | `TavallStudios/tavall-docs/docs/quality/RUST_CODE_ARCHITECTURE.md` | — | Rust architecture design task; `tavall-link-client` inspected at `c50547c531c89fa279d592a298e3408825c74054`. | Binding Rust specialization of `CODE_ARCHITECTURE.md`; integrated into `docs/quality/` with routing and README indexes. |

</details>
