# Tavall Primitives in Rust

> **Status:** Active  
> **Authority:** Language-specific mapping of [Tavall Primitive Specifications](../primitives/README.md) to idiomatic Rust, as a delegated chapter of [Rust Code Architecture](../RUST_CODE_ARCHITECTURE.md)  
> **Applies to:** Tavall-owned Rust workspaces, crates, binaries, services, CLIs, native clients, and adapters

The [primitive specifications](../primitives/README.md) own **what** each primitive guarantees: invariants, lifecycle scope, and banned anti-patterns, independent of language. This document owns **how** those contracts map to native Rust: types, ownership, traits, channels, files, and crates. It does not rewrite a primitive contract or invent a Rust-only exception.

Rust has no Tavall DI container, classloader, JVM-thread registry, or Java annotation discovery. The cross-language rule in the [primitive index](../primitives/README.md) requires mapping the invariant to the closest native mechanism rather than emulating Java syntax. The mappings below are that native mechanism for Rust.

## Primitive Mapping Matrix

| Primitive | Rust ownership pattern | Banned Rust anti-pattern |
| --- | --- | --- |
| [Composition / DI](../primitives/COMPOSITION_AND_DI.md) | Composition root builds concrete adapters and passes `Arc<dyn Trait>` handles, typed config, and live policy closures explicitly | Container look-alike (`Box<dyn Any>`, `TypeId` map, string keys), static service locator, handler constructing managed collaborators |
| [Reloadable lifecycle](../primitives/RELOADABLE_LIFECYCLE.md) | Process or runtime generation owns its graph, tasks, and resources; validated replacement snapshot swaps only after readiness; process handover for binary replacement | Pretending to unload Rust code, sharing mutable globals across generations, switching before readiness, leaking old tasks/processes |
| [Registry](../primitives/REGISTRY.md) | Owner struct with private typed `BTreeMap`/`HashMap`, typed key/value, first-wins registration, snapshot reads, explicit clear on teardown | `static Mutex<HashMap<...>>`, competing maps, exposed backing map, using registry as DI or as TTL cache |
| [Cache](../primitives/CACHE.md) | Bounded cache owner with explicit key versioning, monotonic TTL, invalidation owner, hit/miss counters; cache miss falls back to authority | Unbounded `HashMap` cache, static cache surviving unload, cache as durable truth, no invalidation path |
| [Storage / database](../primitives/STORAGE_AND_DB.md) | Durable database module owns pool/transactions/named queries; files use canonical containment, atomic temp+rename, digests/seals, owner-only permissions, lock + quarantine | `*Repository` layer, ad-hoc JSON as durable multi-owner truth, non-atomic writes, path traversal/symlink escape, `Cache`/`Registry` as durable |
| [CLI](../primitives/CLI.md) | Typed argument parser at entry adapter, domain-owned subcommand adapter, typed capability call, stable exit codes and output; same-process callers call APIs directly | Business logic in parser, spawning own binary and parsing stdout, printing secrets, panic/backtrace as error contract |
| [Logging](../primitives/LOGGING.md) | One shared logging entry point configured at composition root; log once where outcome is decided; typed fields, redaction, rate limits; audit is separate durable storage | `println!`/`dbg!` as operational logging, wrapper loggers per type, double logging, secrets/PII, logs as audit or durability |
| [EventBus](../primitives/EVENT_BUS.md) | Typed event definitions/enums, owner-scoped subscriptions, bounded broadcast or bounded per-subscriber `mpsc`, explicit sync/async dispatch, lag/error handling | Static global bus, untyped topics, ownerless subscriptions, unbounded broadcast/queues, ignored `Lagged`, shared mutable payloads |
| [Config](../primitives/CONFIG.md) | JSON-only load once at composition root into immutable validated structs; allowlisted env overrides only at bootstrap; atomic validated replacement on reload | YAML config, scattered `env::var` in handlers, mutable global config, `Value` bags in domain, embedded secrets, silent default fallback |

## Composition and Dependency Injection

**Contract translation.** One composition root owns construction, wiring, lifecycle, and replacement for one runtime generation. Consumers receive typed contracts and never construct the managed graph or act as a service locator.

Rust idiom:

```rust
pub struct RuntimeDeps {
    pub settings: Arc<LinkSettings>,
    pub harnesses: Arc<dyn HarnessFactory>,
    pub grants: Arc<dyn Fn() -> Grants + Send + Sync>,
    pub launch_guard: LaunchGuard,
}

pub fn compose(config: LinkConfig) -> Result<Arc<RuntimeDeps>, ConfigError> {
    let settings = Arc::new(LinkSettings::from_validated(config.settings)?);
    let harnesses = Arc::new(harness::Factory::new(settings.clone()));
    let grants = Arc::new(move || settings.grants_snapshot());
    Ok(Arc::new(RuntimeDeps { settings, harnesses, grants, launch_guard: LaunchGuard::default() }))
}

pub struct PromptDispatch {
    deps: Arc<RuntimeDeps>,
}

impl PromptDispatch {
    pub async fn dispatch(&self, request: PromptSend) -> Outcome {
        let gates = Gates::from_live(&self.deps);
        // delegate to typed capabilities; no collaborator construction here
        dispatch_prompt(request, &gates, self.deps.harnesses.clone()).await
    }
}
```

**Ownership boundaries.**

- The composition root (binary entry or explicit `Runtime::compose`) constructs concrete adapters (`Arc<dyn Desktop>`, `Arc<dyn Harness>`, `Arc<dyn Tray>`) and owns their shutdown handles.
- Constructor/field injection from the composition root is the approved Rust translation of DI. Direct construction of shared collaborators inside a handler is still prohibited; concrete value objects, requests, results, and errors remain freely constructible by their value owners.
- Inject live policy as closures or handles (`grants`, `find`, `LaunchGuard`). The consumer calls them at operation time; it does not snapshot them at startup as permanent authorization.
- Keep handlers stateless across requests. Long-lived mutable state belongs to `Environment`, `Engine`, `Runtime`, `Safety`, a registry, or a cache with one owner.
- Tests compose through the same production wiring (`compose` or the real owner constructor) and substitute only external boundaries with fakes.

**Banned anti-patterns.**

- Building a DI container look-alike with `HashMap<TypeId, Box<dyn Any>>`, string keys, or `OnceLock` service lookup.
- Static/global locators, hidden dependency graphs, or mutable global service fields that change dependency identity at runtime.
- A handler constructing `Arc<Mutex<...>>` collaborators inline or keeping a second instance cache.
- Injecting a whole `AppContext` bag when a narrow contract is enough; more than four or five explicit collaborators triggers split/bundle review.
- Requiring hidden ambient configuration reads inside domain methods instead of receiving typed values.

Production evidence: `harness::start_allowed` constructs the protocol adapter and injects a live `LaunchGuard`; `Environment::new` receives `find` and `grants` closures; `dispatch::DispatchDeps` carries borrowed collaborators for one dispatch operation. See [Rust Code Architecture § Explicit Composition](../RUST_CODE_ARCHITECTURE.md#explicit-composition-and-dependency-passing).

##### Why: explicit constructor wiring is idiomatic Rust DI

The root invariant is that one owner builds and disposes the graph. Rust already expresses that with modules, constructors, and `Arc`; a container layer would hide ownership and duplicate the compiler's dependency checks.

## Reloadable Lifecycle

**Contract translation.** Load, activate, replace, roll back, and retire occur through an owning lifecycle boundary with exact generation identity, readiness before traffic switch, and deterministic teardown.

**Rust reality.** Rust code cannot safely hot-unload compiled types or modules. Map the primitive as follows:

- **Runtime generation:** a process, a worker process, or an explicitly owned in-process runtime object (`Runtime`, `Environment`, `Engine`). Each owns its own graph, tasks, channels, sockets, child processes, and files.
- **Binary or module replacement:** requires a new process generation. Hand over through the OS single-instance lock and explicit stop/handover command (`instance::arrival`, `AppCommand::Handover`, `spawn_detached`) instead of pretending to swap compiled code in place.
- **Configuration/capability reload:** build a new validated immutable value or runtime object, verify readiness, publish it through one atomic owner (`Arc`/`watch`/`RwLock` swap), then retire the old generation. In-flight work either drains, is cancelled through the old generation's stop signal, or finishes against the snapshot it started with; document which.
- **Worker/guest generation:** per-person guest processes are started after lock acquisition, bind an owner-only socket, remove it on exit, and end when idle or when replaced by a newer program socket (`chats-<release>.sock`).

```rust
pub struct Generation {
    pub digest: String,
    pub settings: Arc<LinkSettings>,
    stop: watch::Sender<bool>,
    tasks: JoinSet<()>,
}

impl Generation {
    pub fn start(candidate: ValidatedGeneration) -> Result<Arc<Self>, StartError> {
        // Validate digest/config, build the scoped graph, bind resources, and prove readiness
        // before returning the handle. `build_generation_graph` owns construction of stop/tasks.
        let generation = build_generation_graph(&candidate)?;
        Ok(Arc::new(generation))
    }

    pub async fn retire(self: Arc<Self>) {
        let _ = self.stop.send(true);
        self.tasks.abort_all();
        while self.tasks.join_next().await.is_some() {}
    }
}

/// Publish only after the replacement reports readiness; retire the old generation afterward.
pub async fn replace(owner: &GenerationOwner, candidate: ValidatedGeneration) -> Result<(), StartError> {
    let next = Generation::start(candidate)?;
    let previous = owner.swap(next); // atomic owner-owned swap
    previous.retire().await;
    Ok(())
}
```

**Ownership boundaries.**

- The host/runtime owner holds the active generation and the recorded last known good identity/digest. Consumers receive a generation-scoped `Arc` handle or watch receiver; they never hold a global whose lifetime exceeds the generation.
- Every generation has a stop signal and tracked tasks. Retire drains or aborts work, closes listeners/sockets/child processes, removes subscriptions/files owned by the generation, and releases handles.
- Readiness is proven before switching traffic: bind, authenticate/config validate, answer a health probe, or complete a handshake with the exact artifact identity.

**Banned anti-patterns.**

- Claiming a Rust module can hot-reload compiled code in place; leaking old generations with `Box::leak` to simulate replacement.
- Process-global mutable singletons, static caches, or `OnceLock` registries shared across generations.
- Switching the active handle before the replacement is ready, or leaving a failed generation partially active.
- Retaining references to a retired generation's tasks, subscriptions, sockets, or child processes.
- Restarting the whole host for an ordinary settings reload that could be validated and swapped, or refusing rollback state with no recorded LKG identity.
- A reload that mutates the existing config value in place before validation.

Production evidence: `settings` saves immutable snapshots; effective settings are shared behind an explicit owner and settings-sync revisions; `instance` owns single-instance locks and handover; `guest` owns per-person socket and idle lifecycle; `transport::Link` aborts writer, expiry, and stream tasks on close/drop. See [Rust Concurrency and I/O § Task Lifecycle](../rust/RUST_CONCURRENCY_AND_IO.md#task-lifecycle-cancellation-and-drop-safety).

##### Why: generation ownership maps to Rust without a classloader

The invariant is clean isolation and deterministic disposal, not JVM classloading. A process or owned runtime generation gives Rust the same isolation without unsafe code replacement.

## Registry

**Contract translation.** One owner per runtime keyed identity for one generation, with typed keys and values, first-wins registration by default, snapshot reads, explicit replacement, and unload cleanup.

```rust
pub struct SessionId(String);

pub struct SessionRegistry {
    by_id: HashMap<SessionId, Arc<Session>>,
}

impl SessionRegistry {
    /// First registration wins; duplicate identity is a typed refusal, not a silent overwrite.
    pub fn register(&mut self, id: SessionId, session: Arc<Session>) -> Result<(), RegistryError> {
        if self.by_id.contains_key(&id) {
            return Err(RegistryError::AlreadyRegistered(id));
        }
        self.by_id.insert(id, session);
        Ok(())
    }

    pub fn get(&self, id: &SessionId) -> Option<Arc<Session>> {
        self.by_id.get(id).cloned()
    }

    pub fn snapshot(&self) -> Vec<Arc<Session>> {
        self.by_id.values().cloned().collect()
    }

    pub fn clear(&mut self) {
        self.by_id.clear();
    }
}
```

**Ownership boundaries.**

- The owning runtime generation creates, fills, exposes through domain methods, and clears the registry before releasing it. If the owner is shared across tasks, protect the whole registry behind one lock or, preferably, an actor/message owner and keep the backing map private.
- Keys and values are typed (`SessionId`, `RoomId`, `ProviderId`, typed enums/newtypes). Values are commonly `Arc<T>` so snapshot reads hand out cheap ownership without leaking a live map guard.
- `insert` returning a replaced value is easy to ignore; expose an intentional domain operation for replacement (`replace_current`, `activate`) and test its duplicate/replacement semantics. Use first-wins registration otherwise.
- Use a registry for **active keyed runtime identity**, not as a DI locator, not as a TTL cache, and not for durable state.

**Banned anti-patterns.**

- Static/global `Mutex<HashMap<...>>` registries or maps that survive runtime unload.
- Competing maps for the same keyed identity in one owner (for example a shadow session map beside the registry).
- Returning `&HashMap` or a live lock guard to consumers, or exposing raw `insert/remove/clear` as general consumer API.
- Silent overwrite of an existing key during registration; null-like sentinel keys or values where explicit absence is required.
- Using a registry as DI (`Registry::get::<dyn Service>()`) or adding TTL/eviction semantics; use a cache instead.
- Clearing a registry while another task can still read or mutate it without ownership/coordination.

Production evidence: `computer::Engine` owns session maps behind domain methods and sweeps idle sessions; `Environment` owns provider/open-chat state under its `State` mutex; `Acp`/`Claude` rooms and `transport::Link` streams are owner-scoped maps with explicit insertion/removal. See [Registry primitive](../primitives/REGISTRY.md).

##### Why: keyed runtime identity needs one lifetime owner

A `HashMap` hides who clears it and when. An owned registry makes generation cleanup and duplicate rules explicit and lets consumers use typed domain operations instead of raw mutation.

## Cache

**Contract translation.** A cache owns disposable, expiring, or stale-able derived state behind an explicit contract. It is never durable authority; the write owner defines keys, TTL, capacity, invalidation, and miss semantics.

```rust
pub struct CacheKey(String);

pub struct CatalogCache {
    entries: Mutex<LruCache<CacheKey, Entry>>,
    capacity: usize,
    ttl: Duration,
    stats: CacheStats,
}

impl CatalogCache {
    pub fn get(&self, key: &CacheKey, now: Instant) -> Option<Arc<Catalog>> {
        let mut cache = self.entries.lock().unwrap_or_else(|p| p.into_inner());
        let entry = cache.get(key)?;
        if now.duration_since(entry.inserted_at) >= self.ttl {
            cache.pop(key);
            self.stats.record_expired();
            return None;
        }
        Some(entry.value.clone())
    }

    pub fn put(&self, key: CacheKey, value: Arc<Catalog>, now: Instant) {
        let mut cache = self.entries.lock().unwrap_or_else(|p| p.into_inner());
        cache.put(key, Entry { value, inserted_at: now });
        if cache.len() > self.capacity {
            cache.pop_lru();
        }
    }

    pub fn invalidate(&self, key: &CacheKey) {
        self.entries.lock().unwrap_or_else(|p| p.into_inner()).pop(key);
    }
}
```

**Ownership boundaries.**

- The service that owns the authoritative write decides when to populate, refresh, and invalidate derived entries. Reads through a cache fall back to the authoritative store and populate only after authority succeeds.
- Keys include domain, type identity, and format/version (`account-profile:v1:<id>`) so old entries cannot be read after a contract change.
- Every entry has a TTL, eviction rule, or explicit invalidation owner. Capacity and TTL are bounds, not optional decorations; expose hit/miss/eviction/expiry counters.
- Use monotonic `Instant` for TTL within a process. A wall-clock time is acceptable only for persisted display/expiry metadata with explicit clock-jump handling.
- Cache failure is a miss or typed error. It never corrupts authoritative state, and a cache entry is never acknowledged as a required durable write.
- Background cleanup tasks hold a `Weak` owner reference or stop signal and exit when the owner drops (`watch_uploads` pattern).

**Banned anti-patterns.**

- Unbounded `HashMap`/`Vec` caches with no capacity, TTL, or eviction.
- Static/global caches that survive module/runtime unload, or caches storing durable business truth.
- Coupling domain signatures to a vendor cache client; keep `moka`/`lru`/Redis types inside the cache adapter module.
- Missing invalidation after writes, stale-as-authoritative reads after failed invalidation, or negative caching without an explicit policy.
- Caching raw secrets, whole unbounded request bodies, or per-request objects without a cap.
- Treating a registry as a cache or a cache as a registry.

Production evidence: `transport::models::Channel` uses a watch/grant lifecycle so a revoked stream ends; `t3port` uses a one-entry time-bounded process memo for port discovery; `transport::credit` bounds in-flight state; `Environment` bounds upload retention and expires entries. Process-wide memos with one small bounded entry are process facts, not reloadable caches; prefer struct-held caches for new work. See [Cache primitive](../primitives/CACHE.md).

##### Why: cache semantics are expiry and recovery semantics

A cache miss must be safe to rebuild. If cache lifetime, invalidation, or capacity is implicit, stale data becomes a second source of truth and memory growth becomes an outage.

## Storage and Database

**Contract translation.** Durable structured truth has one owner with transactions and named operations; immutable bytes have digest-bound, path-contained, atomic publication. Application code never owns connection/transaction mechanics or a `*Repository` layer.

### Structured state

- For a Rust service using PostgreSQL or another database, create a **domain persistence module** (for example `account_db.rs` or `persistence/`) that alone owns the connection pool, transaction type, and query statements. Its public API exposes domain operations (`register_account`, `find_membership`, `apply_grant_revision`) and returns typed domain results/errors.
- Queries are declared functions or typed query macros; no ad-hoc SQL string concatenation from untrusted input. Transactions are opened and committed only inside that module, using the database client's transaction API behind a typed operation.
- Cross-storage mutation order is: validate -> commit authoritative durable write -> invalidate/project cache, Redis, registry, or file mirror -> publish typed result/event. Document any different order with idempotency, retry owner, partial-failure visibility, reconciliation, and rollback.
- Authority-required operations fail closed when the authority is unreachable. Never acknowledge a required durable write because a cache, journal, or projection accepted it.
- `*Repository` names and repository-shaped wrappers (`RepositoryImpl`, `RepositoryAdapter`, `RepositoryStore`) are prohibited. A database module is infrastructure owned by its domain, not a generic CRUD layer.

### File-backed durable state

- Use [Tavall Filesystem](../primitives/STORAGE_AND_DB.md) conventions and atomic primitives where available; at minimum replicate the invariants: path containment, temp-write + atomic rename, fsync where durability requires, owner-only permissions, checksum/seal, lock, and quarantine.
- Canonicalize the target and verify it remains inside an authorized root. Reject `..`, absolute escapes, reserved names, control characters, and symlink escapes. Recheck containment after blocking work when an attacker could swap the path.
- Private files use owner-only creation (`0600` Unix mode, private config directory `0700`), write to a unique temp path in the same directory, then rename. On failure, remove the temp file.
- A durable single-owner record carries schema version, owner identity, monotonic revision or digest, and enough metadata to detect torn or tampered writes. A record failing digest/schema verification is quarantined and reported, never silently dropped or overwritten.
- Cross-process mutations acquire an OS file lock (`File::try_lock`/`lock`) with bounded wait and release on drop. Read-check-replace under that lock is compare-and-set.
- In-memory state is rebuilt from durable records on start; restart resumes instead of starting empty. Completed/abandoned records have a documented retention and cleanup owner.

```rust
pub fn write_private_atomic(path: &Path, bytes: &[u8]) -> Result<(), FileError> {
    let parent = path.parent().ok_or(FileError::Invalid("missing parent".into()))?;
    std::fs::create_dir_all(parent).map_err(FileError::from_io)?;
    let temporary = path.with_extension(format!("tmp-{}", random_hex(4)));
    let mut options = std::fs::OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    let result = (|| -> std::io::Result<()> {
        use std::io::Write;
        let mut file = options.open(&temporary)?;
        file.write_all(bytes)?;
        file.sync_all()?;
        drop(file);
        std::fs::rename(&temporary, path)
    })();
    if result.is_err() {
        let _ = std::fs::remove_file(&temporary); // Best-effort: failed write already reported.
    }
    result.map_err(FileError::from_io)
}
```

**Banned anti-patterns.**

- `*Repository`, `RepositoryImpl`, `RepositoryAdapter`, `RepositoryStore`, or a generic CRUD wrapper around a database client or file directory.
- Ad-hoc JSON files as durable multi-owner truth without schema version, owner, lock, atomic publication, or recovery policy.
- Writing directly to a live file with truncate/write, world-readable secret files, or accepting caller-supplied paths without containment checks.
- Using a cache or registry as durable authority; storing secrets embedded in ordinary config/records instead of secret references.
- Reintroducing retired `tavall-storage` naming; use Tavall Filesystem/Database ownership.
- Unbounded reads of durable/uploaded files before size checks, or silently ignoring corrupt records.

Production evidence: `write_private_file` uses temp+rename with `0600`/`0700`; `transport/private/browsers.rs` seals `allowed-browsers.json`, locks mutations with an OS file lock, keeps damaged lists fail-closed and never overwrites them; `grants.json` uses atomic writes; `keys.json` is owner-only with zeroized key material; `environment/uploads.rs` bounds sizes/retention and uses a `Claim` drop guard to remove partial uploads. See [Storage and Database primitive](../primitives/STORAGE_AND_DB.md).

##### Why: durable authority must be explicit in the type system

A typed persistence owner makes transaction scope, atomicity, containment, and recovery reviewable. A generic repository wrapper hides all four behind `save` and `find`.

## CLI

**Contract translation.** The CLI is an external ingress adapter: parse typed arguments, call a typed capability, render a typed result, map failures to documented exit codes. Domain behavior never lives in the parser and same-process callers never invoke the binary.

```rust
#[derive(Debug, clap::Parser)]
pub struct Cli {
    #[command(subcommand)]
    pub command: Command,
}

#[derive(Debug, clap::Subcommand)]
pub enum Command {
    /// Show connection status as JSON.
    Status,
    /// Manage computer-use permissions and emergency stop.
    Computer(computer::cli::Args),
}

pub fn run(cli: Cli) -> std::process::ExitCode {
    match cli.command {
        Command::Status => status::run_typed().map(|result| render_json(&result)).unwrap_or_else(report_exit),
        Command::Computer(args) => computer::cli::run_typed(args).map_or_else(report_exit, render_exit),
    }
}
```

**Ownership boundaries.**

- The entry adapter owns argument parsing, help text, output formatting, and exit-code mapping. Each domain owns its subcommand module (`computer/cli.rs`, `transport/private/cli.rs`, `ui::run_cli`) and calls its typed capability directly.
- Machine-readable commands return JSON to stdout deliberately and keep logs/diagnostics on stderr or the shared logger. Human commands write readable output; failures go to stderr with a typed exit code.
- Exit codes are stable and documented: success `0`, usage/configuration error, operational failure, refused pairing, or unavailable capability each map deterministically (`2`, `3`, `75` in the inspected client). Never expose a backtrace as the only failure contract.
- Commands never print secrets, tokens, raw config objects, or personal data. Redact and bound error text before display.
- Subcommand adapters do not implement domain rules. If a CLI handler validates a domain invariant, move that rule to the typed capability and call it from both CLI and non-CLI consumers.
- Same-process Rust callers call the typed function or trait method directly. Do not spawn `self` or another Tavall binary and parse stdout to reconstruct typed values.

**Banned anti-patterns.**

- Domain logic inside argument parsing or output rendering; hard-coded domain families in the root CLI dispatcher instead of domain-owned adapters.
- Shelling out to the CLI from Rust code that shares the same process/workspace, or parsing another Tavall CLI's human output as an internal protocol.
- `.unwrap()` on parsed args/env/config, panics for missing flags, or raw stack traces as the error contract.
- Printing tokens, pairing secrets, raw headers, or personal data.
- Writing internal control flow to stdout or mixing logs into machine JSON output.
- A handwritten `main` parser duplicating an existing typed parser; keep one parsing path.

Production evidence: `main.rs` dispatches to domain modules; `parse_args` returns `Result<Args, String>` and maps usage errors to exit `2`; `computer::cli`, `ui::run_cli`, `transport::browsers_cli`, and `dispatch` own their typed behavior; `status` prints JSON. See [CLI primitive](../primitives/CLI.md).

##### Why: the CLI should remain a replaceable surface

A thin typed adapter lets the same capability serve CLI, local HTTP, tunnel RPC, and tests without duplicating rules. Parsing stdout as IPC throws away type safety and multiplies failure modes.

## Logging

**Contract translation.** One shared logging entry point per runtime records operational events at the boundary that decides what a failure means. Logs are not control flow, audit truth, or durability.

```rust
// Configured once at the composition root (tracing/log subscriber).
// Boundary decides the outcome and logs once with fixed context.
fn refuse_pairing(outcome: Outcome) -> i32 {
    let reason = refused_because(&outcome);
    tracing::warn!(operation = "pair", reason, "pairing refused");
    leave(outcome)
}
```

**Ownership boundaries.**

- Configure one shared logging implementation at the composition root. Library modules use the shared facade directly with structured fields; they do not wrap, inject, or construct per-type loggers.
- Log once, at the layer that turns the result into a user outcome, fallback, retry, refusal, or terminal failure. Lower layers return typed errors and do not also log the same failure.
- Severity matches consequence: normal milestones at info, completed steps at success/info, handled degradation at warn, unhandled operational failure at error, process-threatening failure at critical. Map Tavall's `info/success/warn/error/critical/exception` levels onto the chosen facade consistently; document the mapping.
- Messages carry fixed operational context: what failed and what happens next. Include untrusted error text only after cleaning/truncation/redaction (`clean_reason`).
- Never log credentials, tokens, session ids, raw authorization headers, pairing codes, typed private text, URL query strings, or personal data. Redact audit/activity records with explicit allowlists.
- Rate-limit repeated operational lines (refusals, reconnect noise, per-browser activity). Logs inside loops or per-frame paths need sampling/rate control.
- Durable audit is separate: append-only JSONL with owner-only permissions, rotation, sequence numbers, redacted arguments (`computer/audit.rs`). Logs never substitute for audit, billing, or recovery evidence.

**Banned anti-patterns.**

- `println!`/`eprintln!`/`dbg!` as application logging (CLI output and deliberate diagnostics at the entry boundary are separate).
- Wrapper logger classes/structs or logger dependency injection per type.
- Logging the same failure at multiple layers, or logging and swallowing an error after the boundary already decided.
- Logging secrets, raw tokens, personal data, full config objects, or unbounded untrusted text.
- Using logs as the source of truth for audit, billing, or recovery.
- Relying on stack traces/backtraces as the error contract instead of typed failures.
- Logging every frame/event in a tight loop without rate control.

Production evidence: `ui::log_activity` cleans control characters and caps length, rotates the activity log, and records plain operational events; `computer::audit` owns structured append-only audit with sequence, redaction, rotation, and owner-only permissions; private-session refusals are rate-limited by `Journal`. See [Logging primitive](../primitives/LOGGING.md).

##### Why: one decision owner produces one actionable log line

Logging at every layer produces duplicate, contradictory noise and leaks error details across trusting boundaries. Logging at the outcome boundary keeps severity and next action accurate.

## EventBus

**Contract translation.** An EventBus owns typed event definitions, owner-scoped subscriptions, deterministic ordering, explicit sync/async dispatch, error isolation, and bounded delivery within one runtime.

```rust
#[derive(Debug, Clone)]
pub enum AppEvent {
    SettingsChanged { revision: u64, by: String },
    ChatEnded { chat_id: String, ending: Ending },
}

pub struct Subscription {
    owner: OwnerId,
    priority: EventPriority,
    tx: mpsc::Sender<Arc<AppEvent>>, // bounded per subscriber
}

pub struct EventRouter {
    subscribers: Mutex<Vec<Subscription>>,
}

impl EventRouter {
    pub fn subscribe(&self, owner: OwnerId, priority: EventPriority, tx: mpsc::Sender<Arc<AppEvent>>) {
        self.subscribers.lock().unwrap_or_else(|p| p.into_inner()).push(Subscription { owner, priority, tx });
    }

    pub fn unregister_all(&self, owner: &OwnerId) {
        self.subscribers.lock().unwrap_or_else(|p| p.into_inner()).retain(|s| &s.owner != owner);
    }

    pub fn publish(&self, event: Arc<AppEvent>) -> Vec<DispatchFailure> {
        let mut subscribers = self.subscribers.lock().unwrap_or_else(|p| p.into_inner());
        subscribers.sort_by_key(|s| s.priority); // define and test tie-break order
        let mut failures = Vec::new();
        for subscriber in subscribers.iter_mut() {
            if let Err(error) = subscriber.tx.try_send(event.clone()) {
                failures.push(DispatchFailure::from(&subscriber.owner, error));
            }
        }
        failures
    }
}
```

**Ownership boundaries.**

- Events are typed definitions (`AppEvent`, `Happening`, `News`, `Command`) with immutable payloads. Use `Arc<Payload>` or immutable clones when a payload fans out; never mutate shared payload state in handlers.
- Every long-lived subscription has an owner identity (generation, session, chat room, runtime module). Unload/replacement calls `unregister_all(owner)` and drops sender handles so subscriber tasks end. For per-connection subscriptions, drop the receiver or abort the owning task when the connection ends.
- Prefer bounded delivery: bounded `tokio::sync::broadcast` for lossy fan-out or bounded per-subscriber `mpsc` for explicit queued delivery. Handle `RecvError::Lagged(n)` by treating `n` as dropped events: record/count it and resynchronize or close, never assume an incomplete stream is full truth.
- Dispatch mode is explicit. Synchronous in-process callbacks must be short, non-blocking, and not hold locks while calling handlers. Async dispatch goes through bounded channels/tasks with an observable failure surface; no fire-and-forget unbounded fan-out.
- Handler errors are isolated and reported to the dispatch boundary or observer; one failing subscriber must not abort delivery to others or silently corrupt router state.
- Middleware/observers are cross-cutting only (tracing, authorization, correlation). Business rules live in the owning handler/capability.

**Banned anti-patterns.**

- Domain-specific listener maps or ad-hoc notifier types that reimplement the router's owner/unsubscribe semantics.
- Static/global buses shared across runtime generations, or background bus tasks with no owning runtime.
- Subscriptions without an owner that outlive their module/session, or duplicate subscriptions never removed.
- Unbounded async queues, `mpsc::unbounded_channel` fan-out, ignored `broadcast::error::Lagged`, or silent handler error swallowing.
- Mutable shared payload objects mutated by handlers, or using the bus as a durable message queue/audit log.
- Lowercase/untyped string topics where a typed event enum/definition exists; business logic inside middleware.

Production evidence: `Environment.news` is a bounded `broadcast::Sender<News>` (4096) consumed through per-subscriber receivers; `Happening` flows over per-chat channels; `computer::Session` uses a bounded broadcast notification channel (64) for live frames; `Safety` uses a `watch` channel to signal stop generations without losing the latest state. See [EventBus primitive](../primitives/EVENT_BUS.md).

##### Why: typed, owner-scoped events keep fan-out honest

A typed event router with ownership prevents stale subscribers and untyped string topics. Bounded delivery makes lag and backpressure explicit instead of hiding loss in an unbounded queue.

## Config

**Contract translation.** Configuration is JSON-only, loaded once at a composition boundary, validated against an explicit typed schema, exposed as an immutable value, and reloaded only through validated snapshot replacement. Secrets are references, never embedded values.

```rust
#[derive(Debug, Clone, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ServerConfig {
    pub host: String,
    pub port: u16,
    pub request_timeout_ms: u64,
    pub database_password_secret_ref: String,
}

impl ServerConfig {
    pub fn validate(&self) -> Result<(), ConfigError> {
        if self.host.trim().is_empty() {
            return Err(ConfigError::required("host"));
        }
        if !(1..=65535).contains(&self.port) {
            return Err(ConfigError::range("port", "1..=65535"));
        }
        if self.request_timeout_ms == 0 {
            return Err(ConfigError::range("request_timeout_ms", "> 0"));
        }
        if self.database_password_secret_ref.trim().is_empty() {
            return Err(ConfigError::required("database_password_secret_ref"));
        }
        Ok(())
    }
}

pub fn load_server_config(path: &Path) -> Result<Arc<ServerConfig>, ConfigError> {
    let text = std::fs::read_to_string(path).map_err(|e| ConfigError::io(path, e))?;
    let config: ServerConfig = serde_json::from_str(&text).map_err(|e| ConfigError::schema(path, e))?;
    config.validate()?;
    Ok(Arc::new(config))
}
```

**Ownership boundaries.**

- Configuration files use JSON only. Do not add YAML config files, TOML application config, or `serde_yaml` parsing for Tavall application configuration (Cargo/`rust-toolchain` build metadata are tooling manifests, not runtime config).
- Each section has one typed owner struct/enum with required fields, explicit defaults (`#[serde(default)]` only for truly optional/defaulted fields), and validation rules that name the failing field. Prefer `#[serde(deny_unknown_fields)]` for strict sections; where forward compatibility requires tolerant reading, validate critical keys explicitly and preserve unknown extension fields only at documented integration edges.
- Load and validate at the composition root before managed components activate. Pass `Arc<Config>` or typed sub-values to consumers; never pass `serde_json::Value` or dynamic property bags through domain logic.
- Values are immutable after load. Reload parses and validates a complete candidate, then swaps `Arc<Config>` or the owning snapshot atomically; failed validation leaves the old snapshot active and reports why. Never mutate config in place before validation.
- Environment/deployment overrides are explicit, documented, allowlisted, and validated at bootstrap only (for example `TAVALL_LINK_CONFIG_DIR`, `TAVALL_LINK_BROWSER`, debug-only test pacing). Read them in the composition/config/platform adapter, not scattered through handlers.
- Secrets are referenced by name/provider (or loaded from an owner-only secret store); never embed raw tokens, passwords, private keys, or connection strings with credentials in JSON config. Never log a full config object that may contain sensitive references.

**Banned anti-patterns.**

- YAML config files, ad-hoc TOML/INI config, or multiple competing config loaders.
- Scattered `std::env::var` reads inside domain handlers, services, or request paths; reading config files per request.
- Untyped `serde_json::Value` / `HashMap<String, Value>` bags passed through the object graph.
- Mutable global config or partial in-place reload before validation.
- Silent fallback to defaults when a required field is missing or invalid; ignored unknown critical keys.
- Embedding secrets, tokens, private keys, or credentials in config files or logging full config.
- Reloading without lifecycle ownership; two components reading two different snapshots without an explicit revision.

Production evidence: `settings::LinkSettings` is a typed immutable settings value with typed `NetworkProvider`, `OperatingMode`, `Capability`, and validated `FileRoot::parse`; `ComputerConfig::for_device` builds typed policy from the local device ceiling; `harness::Spec` carries typed protocol, args, and env; CLI `--network`/`--mode` parse into typed values and reject unknown names. See [Config primitive](../primitives/CONFIG.md).

##### Why: typed config turns deployment mistakes into startup errors

A validated immutable struct catches missing or malformed fields before any request or subprocess runs, keeps secrets as references, and gives reload one safe atomic swap point.

## Cross-Primitive State Classification

Before naming a collection or owner, classify the state by semantics. Rust's types make the owner visible; they do not choose the semantics.

| State semantics | Rust owner |
| --- | --- |
| Durable application or owner truth | Domain persistence module / database authority, or sealed versioned file record under one owner |
| Disposable, expiring, stale-able fast state | Bounded cache with TTL/eviction and invalidation owner |
| Runtime keyed identity (definitions, providers, sessions, active rooms) | Owner-scoped registry with typed keys/values and snapshot reads |
| In-flight work, retries, pending requests, subscriptions | Task/channel owner: tracked `JoinHandle`/`JoinSet`, bounded `mpsc`, `watch`/`oneshot`, explicit cancellation and cleanup |
| Distributed coordination/projections | Explicit distributed owner behind a typed adapter; never local cache/registry by convenience |
| Immutable snapshot/value | `Arc<T>` over immutable typed structs/enums |
| Bounded method-local transform | Local collection that never escapes the method |

Mutable keyed state owned by an arbitrary struct without a named registry/cache/runtime role is application-owned mutable state and is prohibited by default. Internal private maps inside a legitimate owner (`Environment` state, `SessionRegistry`, `EventRouter`) are implementation details; expose domain operations and return snapshots/`Arc` handles, not live map guards.

## Review Checklist

- [ ] Each of the nine primitives has an explicit owner or an explicit, reasoned non-applicability.
- [ ] Composition root builds and disposes one graph per runtime generation; no global service locator or container look-alike.
- [ ] Registry/cache/state collections have one owner, typed keys/values, bounded lifetime, and unload cleanup.
- [ ] Durable files use containment, atomic publication, owner-only permissions, seals/digests, locks, and quarantine for damage.
- [ ] Database access stays in a domain persistence module; no `*Repository` or CRUD-wrapper evasions.
- [ ] CLI, logging, EventBus, and Config stay within their primitive boundaries; no domain logic in parsers, loggers, middleware, or `Value` bags.
- [ ] Every channel, cache, registry, upload, log, and replay window has an explicit bound and overflow policy.
- [ ] Secrets are referenced, zeroized where held, redacted in logs/errors/audit, and never serialized into config/status.
- [ ] Tests exercise real behavior through production-equivalent composition and in-memory/external-boundary fakes.

## DOC TODO:

- [x] Land [Rust Code Architecture](../RUST_CODE_ARCHITECTURE.md) and the sibling `rust/` chapters with the integration entries; index this mapping from `primitives/README.md` (completed 2026-12-29).
- [ ] Compile-validate the illustrative Rust snippets in the owning crate and replace the lifecycle skeleton with a validated production generation owner once extracted or linked.
- [ ] Add a dedicated Rust database adapter example when a Tavall Rust service owns PostgreSQL durable state; keep the domain-persistence-module boundary and `*Repository` ban.
- [ ] Update the Config section when a canonical Config implementation lands in `tavall-docs` or the owning tool repository.
- [ ] Validate that each Rust example compiles in the owning crate; this chapter is design guidance until examples are compiled by CI.
- [ ] Add the mapping link to each owning primitive specification's Related Documents when accepted.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/rust/RUST_PRIMITIVES_MAPPING.md` | 2026-12-29 6:30 AM PST | Rust mapping integrated against `tavall-docs` main `44b85f7703e08c58a71ea9342e1a1024f0660efd`. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-29 | Shared quality policy is GitHub-owned in this pass; no Notion twin requested. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-29 6:30 AM PST | GitHub | `CREATED` | `TavallStudios/tavall-docs/docs/quality/rust/RUST_PRIMITIVES_MAPPING.md` | — | Rust architecture design task; primitives read from `docs/quality/primitives/` at `44b85f7703e08c58a71ea9342e1a1024f0660efd`. | Maps all nine primitive specifications to idiomatic Rust ownership, patterns, and banned anti-patterns. |

</details>
