# Rust Concurrency and I/O

> **Status:** Active  
> **Authority:** Binding Rust specialization of [Rust Code Architecture](../RUST_CODE_ARCHITECTURE.md) and [Code Architecture](../CODE_ARCHITECTURE.md) for Tokio/async lifecycle, task cancellation, drop safety, bounded readers, child processes, transport backpressure, and locking  
> **Applies to:** Tavall-owned Rust crates and binaries using Tokio, async I/O, sockets, streams, child processes, filesystem I/O, and shared-state concurrency

This chapter owns the executable rules for concurrency and I/O in Rust. It is intentionally stricter than "make it compile under Tokio": every task, socket, child process, buffer, channel, lock, and blocking call has an owner, a bound, and a failure/cleanup path.

Production evidence was inspected in `tavall-web/tavall-link-client/` at commit `c50547c531c89fa279d592a298e3408825c74054`. Cited paths show real patterns and real failure modes in current production code; they are evidence, not a claim that every inspected site already satisfies this chapter.

## Runtime Ownership and Thread Model

- Create the Tokio runtime once at the process entry (`#[tokio::main]` or an explicit `Runtime::new` in the composition root). Domain modules must not create private multi-thread runtimes, worker pools, or per-feature executors to obtain concurrency.
- Async tasks belong to an owning runtime generation. The owner keeps the shutdown signal (`watch`, `CancellationToken`, `oneshot`) and the handles needed to drain, abort, or await tasks.
- Use `tokio::task::spawn_blocking` for blocking syscalls, synchronous filesystem scans, CPU-heavy image encoding, platform discovery, and blocking locks that cannot be made async. `spawn_blocking` work cannot be cancelled once running: bound its input size and duration, or isolate risky work in a subprocess.
- Direct `std::thread::spawn` is allowed only for an explicitly named, owned blocking adapter that cannot run on Tokio workers: watchdog heartbeat, platform tray/UI loop, desktop pointer watcher, or a blocking third-party callback. Name the thread, give it a `Weak` reference or stop channel, and document why it exists. Example evidence: `watchdog::watch`, `resident::replace_frozen_connection`, `computer::Engine::start_watchers`.
- Never call `tokio::runtime::Handle::block_on` from an async worker, and never call `blocking_lock()` on a Tokio mutex from an async context. Use an async method or move the blocking boundary out to `spawn_blocking`.
- Prefer message passing and single-owner state (`mpsc` command/response, `Actor`-style owner task) over shared mutable state. Shared `Arc<Mutex<T>>` is for short, well-defined critical sections.

##### Why: one runtime keeps scheduling and shutdown coherent

Private runtimes and unowned threads bypass Tokio's cooperative scheduling, metrics, and shutdown. A single owned runtime makes cancellation, blocking boundaries, and backpressure reviewable.

## Task Lifecycle, Cancellation, and Drop Safety

### Rules for spawned tasks

- Every long-lived task has an owner and a stop path. Track its `JoinHandle` in an owner field or `JoinSet`, or give the owner a `watch`/`oneshot` cancellation signal and await the handle during shutdown.
- Detached process-lifetime tasks are allowed only when the owner is the process/runtime itself and shutdown is explicit or process exit is the intended lifetime boundary. A per-request or per-event task with a discarded handle and no cancellation is prohibited; see [Detached and untracked tasks](#detached-and-untracked-tasks).
- On owner close/drop, stop accepting new work, signal cancellation, abort or join child tasks, drop/close channels so senders observe closure, and await/join what must finish. `JoinSet` aborts remaining tasks on drop, but explicit draining produces clearer logs and cleanup.
- `abort()` is cooperative for async tasks: it cancels at an await point and does not undo already-performed side effects, and it cannot stop a `spawn_blocking` thread. Cleanup that must run after a `select!` branch (closing a socket, committing a partial claim, removing a map entry) belongs after the `select!`, not only in the cancelled future.
- Cancellation-safe futures: a future dropped mid-await must not leave half-registered waiters, orphaned permits, or leaked state. If a request is inserted into a wait map before sending, use a scope guard or timeout path that removes it on every exit (`stdio::Peer::ask`, `computer::own::ask`; note these currently use explicit remove calls and should be kept cancellation-safe).
- Timeouts belong at operation boundaries: connect, handshake, request/response, child readiness, and shutdown. Use `tokio::time::timeout` or `select!` with a `sleep`/deadline. Do not use unbounded waits on external peers.
- Retry/backoff loops are cancel-aware and capped: exponential backoff with a maximum (`MAX_BACKOFF`), jitter when many peers could retry together, and an idempotency decision owned by the operation. Do not hide a retry loop inside a read/write helper.
- Use `tokio::sync::oneshot` for one reply, bounded `mpsc` for queues, `watch` for latest-value/state/stop signals, and `Notify` for wakeups. Do not use `UnboundedSender` on untrusted, per-item, or slow-consumer paths.

### Drop safety

- `Drop` must not panic, block, spawn, acquire a blocking lock, or perform async I/O. It may signal cancellation (`let _ = stop.send(...)`), abort handles, close a sender, remove itself from an owner with non-blocking cleanup, and release memory.
- Put graceful flushing, draining, and child reaping in an explicit async `shutdown()`/`close()`/`retire()` method called by the owner. `Drop` is a last-resort backstop, not the primary lifecycle contract.
- `kill_on_drop(true)` on a Tokio child is a backstop, not a substitute for explicit `kill().await` + `wait().await`. Reap every child on timeout, cancellation, error, and normal shutdown; otherwise zombies and orphan process trees accumulate.
- For OS-level `std::process::Child`, always `wait()` after kill/finish. A watcher task or owning struct may own the child, but ownership must be explicit (see `computer/browser.rs` watcher).
- Panicking while holding a mutex poisons it. Treat poison as a typed error for security- or authority-critical state (for example certificate state), or recover with `unwrap_or_else(|p| p.into_inner())` only when the guarded invariant is still valid. Never `.lock().unwrap()`.
- Do not leak resources with `Box::leak`, `mem::forget`, or `ManuallyDrop` to avoid a lifetime/lifecycle problem. `Arc` cycles (owner holds task holding owner) must be broken with `Weak` or explicit shutdown.

### Detached and untracked tasks

**Rule.** A task spawned for request-, stream-, session-, or connection-scoped work must be tracked or cancellable by its owner. The following are prohibited:

```rust
// BAD: no owner holds the handle, no stop signal, no bounded failure surface.
tokio::spawn(async move {
    process_frame(frame).await;
});

// BAD: thread outlives the state it borrows by cloning an Arc cycle.
std::thread::spawn(move || loop { poll_owner(&owner); });
```

Acceptable shapes:

```rust
// Owned by a JoinSet/field; cancellation is explicit and shutdown awaits/aborts.
struct Link {
    streams: HashMap<i32, Stream>,
    writer: Option<JoinHandle<()>>,
    expiry: Option<JoinHandle<()>>,
}

struct Stream {
    task: JoinHandle<()>,
}

impl Drop for Link {
    fn drop(&mut self) {
        if let Some(writer) = self.writer.take() { writer.abort(); }
        for (_, stream) in self.streams.drain() { stream.task.abort(); }
    }
}

// Weak owner + stop watch: the background loop exits when the owner is gone.
let environment = Arc::downgrade(self);
runtime.spawn(async move {
    loop {
        tick.tick().await;
        let Some(environment) = environment.upgrade() else { break };
        environment.cleanup_uploads();
    }
});
```

- If a task genuinely lives for the process lifetime (accept loop, tunnel writer), register it with the runtime owner and document its stop condition. An `// Task owner: <owner/signal>` comment is required for intentional untracked spawns; lack of a better owner is not a justification.
- Do not use `tokio::spawn` inside a tight frame loop to get concurrency; apply backpressure or a bounded `JoinSet` instead.

##### Why: an untracked task is an unowned resource

If no handle or signal reaches a task, shutdown cannot wait for it, errors cannot be observed, and its sockets/child processes can outlive the generation that created them. Tracking the owner converts hidden background work into deterministic lifecycle behavior.

### Blocking work on async workers

**Rule.** Never perform blocking filesystem, network, process, sleep, or lock waits on a Tokio worker thread from an `async fn` or spawned async task.

```rust
// BAD: blocks a runtime worker; can stall every task on that worker.
fn read_config(path: &Path) -> Result<Config, ConfigError> {
    let bytes = std::fs::read_to_string(path)?; // inside async use site
    // ...
}

// BAD: guard held across an await point (compiles with std::sync::Mutex, deadlocks other tasks).
let mut state = self.state.lock().unwrap();
notify_peer().await;

// GOOD: small sync critical section, guard dropped before await.
let snapshot = { self.state.lock().unwrap_or_else(|p| p.into_inner()).snapshot() };
notify_peer().await?;

// GOOD: blocking scan/encode off the runtime, with typed join failure.
let encoded = tokio::task::spawn_blocking(move || encode::encode(&frame, format, quality, max_dimension))
    .await
    .map_err(|join| EncodeError::TaskFailed(join))??;
```

- Use `tokio::fs`, `tokio::net`, `tokio::process`, and `tokio::time` in async paths. Use `spawn_blocking` for synchronous APIs, CPU-bound work, and blocking platform calls (`Desktop`, image encode, discovery probes, git/file scans where no async equivalent exists).
- Never call `std::thread::sleep` in an async path; use `tokio::time::sleep`. Never call a synchronous `Command::output()/status()/wait()` from an async worker; use `tokio::process::Command` and await it.
- `std::sync::Mutex` guards must not cross `.await`. If a guard genuinely must span an await (rare; prefer channels/owned state), use `tokio::sync::Mutex` and never hold it across unrelated I/O or callbacks beyond the invariant it protects.
- `await_holding_lock` / lock-across-await is also a Clippy-detectable pattern where applicable; see [Rust Testing and Lint](RUST_TESTING_AND_LINT.md).

##### Why: Tokio workers are a shared finite resource

A blocking call occupies a runtime worker for its entire duration. Under load, a few blocked workers delay timers, heartbeats, cancellation, and unrelated streams, producing timeouts that look like network faults.

## Bounded Line and Frame Readers

Every byte read from a peer, child process, browser, file, or user is untrusted until its length and shape are validated. A reader must have a hard bound that is enforced **during** reading and **before** allocation, not after the data is already in memory.

### Unbounded line reads

**Rule.** Do not use unbounded `read_to_end`, `read_to_string`, `read_line`, `read_until`, or `BufReader::lines()` on untrusted streams without a cap enforced while reading.

```rust
// BAD: read_until grows until '\n' or EOF, then checks length. A peer that never sends '\n'
// can allocate unbounded memory before the cap is observed. Returning from the loop also kills
// the shared reader for every stream behind this peer.
let mut line = Vec::new();
loop {
    line.clear();
    match reader.read_until(b'\n', &mut line).await {
        Ok(0) | Err(_) => return,
        Ok(_) if line.len() > MAX_LINE => return,
        Ok(_) => handle(&line),
    }
}
```

Use one of these bounded shapes:

- a custom `read_line_limited(reader, max)` built on `fill_buf`/`consume` that stops and returns `Err(FrameError::TooLong)` once the accumulated bytes exceed `max`, leaving the rest of that frame to be discarded without allocating;
- a length-prefixed frame path: read the fixed header with `read_exact`, validate kind/stream/length against `MAX_FRAME` **before** `vec![0; length]`, then read exactly that bounded payload (good evidence: `mux.rs::read`, `transport/private/endpoint.rs::receive`, `transport/wire.rs::decode`);
- `tokio::io::AsyncReadExt::take(limit + 1)` for whole-body reads where exceeding the limit is detected and returned as `PayloadTooLarge` rather than silently truncated.

```rust
// GOOD: bounded line reader sketch. Never allocates more than `limit` bytes for one line.
async fn read_line_limited<R: AsyncBufRead + Unpin>(reader: &mut R, limit: usize) -> Result<Vec<u8>, FrameError> {
    let mut line = Vec::new();
    loop {
        let available = reader.fill_buf().await.map_err(FrameError::Io)?;
        if available.is_empty() {
            if line.is_empty() { return Err(FrameError::Closed); }
            return Ok(line);
        }
        let (take, done) = match available.iter().position(|b| *b == b'\n') {
            Some(index) => (index + 1, true),
            None => (available.len(), false),
        };
        if line.len() + take > limit {
            // Discard or hand off the rest of this frame at the transport owner;
            // never grow the buffer to find the delimiter.
            return Err(FrameError::TooLong { limit });
        }
        line.extend_from_slice(&available[..take]);
        reader.consume(take);
        if done { return Ok(line); }
    }
}
```

- `MAX_LINE`/`MAX_HEADER_BYTES`/`MAX_BODY_BYTES` must be enforced as data is consumed. A check placed after `read_until`/`read_line` is a post-allocation check and does not bound memory.
- Apply the same rule to HTTP headers (`environment/serve.rs::request`, `door.rs::read_head`, `computer/mcp.rs::read_request`): stop reading when the accumulated header exceeds the maximum and reject with a typed status. A single header line must be bounded while it is read, not after `read_until(b'\n')` returns.
- Whole-body helpers (`read_to_end`, `read_to_string`, `serde_json::from_reader`) require a `take(MAX)`/`Limited`/`Content-Length`-validated stream first. Check `Content-Length` before `vec![0; len]`; reject chunked/unknown-length bodies unless a bounded streaming parser handles them.
- Truncation must be explicit: return a `truncated: true` result or an error. Never silently return partial required data as if complete.

Production evidence and failure mode: `harness/stdio.rs::lines` uses `read_until(b'\n', &mut line)` with `MAX_LINE = 64 MiB` checked only after the line is read; `computer/mcp.rs::read_request` uses `read_until(b'\n', &mut line)` and checks the aggregate header size after each line, so one very long header line can allocate past `MAX_HEADER_BYTES` before rejection. Both should move the bound into the chunked line read. Length-prefixed readers in `mux.rs`, `private/endpoint.rs`, and `computer/mcp.rs` correctly validate the length header before allocation.

### Header length validation before allocation

**Rule.** Any length read from a stream or file header must be validated against a maximum (and checked arithmetic for header + payload) before allocating a buffer or reserving capacity.

```rust
// GOOD: reject before allocating.
let mut length = [0u8; 4];
reader.read_exact(&mut length).await.map_err(FrameError::Io)?;
let length = u32::from_be_bytes(length) as usize;
if length > MAX_MESSAGE {
    return Err(FrameError::TooLong { limit: MAX_MESSAGE });
}
let mut body = vec![0u8; length];
reader.read_exact(&mut body).await.map_err(FrameError::Io)?;
```

- Guard against integer overflow and truncation (`u32 as usize` is safe on 64-bit, but validate `header_len.checked_add(payload_len)` on 32-bit and when summing).
- Decompression is an allocation sink: pass the expected maximum output size to the decompressor (`zstd::bulk::decompress(bytes, MAX_PAYLOAD)`) and reject output larger than the frame cap; never decompress into an unbounded `Vec`.
- For file reads, check metadata length or read through `file.take(MAX_READ)` before content validation; do not allocate from an untrusted size field without checking it against the same cap.

### Oversized frame isolation

**Rule.** An oversized frame from one peer or stream must not terminate unrelated healthy peers sharing the same reader, multiplexer, connection pool, or child-process supervisor.

- Length-prefixed multiplexed protocols must isolate framing errors to the offending stream/peer where the protocol permits: discard the bounded remainder of that frame, fail that stream with a typed error/close code, update accounting/audit, and keep routing unrelated streams. Close the whole transport only when framing is desynchronized and cannot be recovered safely, or the offending peer is the sole peer on that connection by protocol design.
- For a dedicated child process or single-peer connection, terminating that peer's reader is acceptable when the protocol cannot resynchronize, but it must be deliberate, typed, logged/audited, and covered by a test. It must not be an accidental side effect of `return` inside a shared `read_until` loop.
- Provide an explicit discard path for the rest of an oversized frame without allocating it (read/drop in fixed chunks up to a second safety bound, then close the offender if it never ends).
- Test with a peer that sends a valid frame followed by an oversized or newline-less frame, while another stream/peer continues exchanging valid messages. Assert the healthy stream still completes and the offending stream is refused with a typed outcome (`mux.rs` tests demonstrate per-stream isolation for slow streams; the same expectation applies to malformed/oversized frames).

##### Why: one bad frame must not take down the multiplexed session

Shared readers amortize resources across many independent streams. If a single oversized length or line can abort the shared reader, a single misbehaving peer or corrupted frame becomes a denial of service for every independent stream.

## Child Process Supervision and Stderr Draining

### Mandatory stderr draining

**Rule.** When a child process is spawned with piped stdout and/or piped stderr, every piped stream must be drained concurrently until EOF (or deliberately redirected to `Stdio::null()`/`Stdio::inherit()` with a documented reason).

```rust
// BAD: stderr is piped but nobody reads it. Once the OS pipe buffer fills (~64 KiB), the child
// blocks writing stderr while the parent waits for stdout/exit: classic pipe deadlock.
let mut child = Command::new(program)
    .stdout(Stdio::piped())
    .stderr(Stdio::piped())
    .spawn()?;
let status = child.wait().await?;
```

```rust
// GOOD: drain both streams concurrently; cap what is retained, keep draining past the cap.
let mut child = Command::new(program)
    .stdout(Stdio::piped())
    .stderr(Stdio::piped())
    .kill_on_drop(true)
    .spawn()?;
let stdout = child.stdout.take().ok_or(Error::NoStdout)?;
let stderr = child.stderr.take().ok_or(Error::NoStderr)?;
let out_task = tokio::spawn(drain_capped(stdout, MAX_STDOUT));
let err_task = tokio::spawn(drain_capped(stderr, MAX_STDERR));
let status = child.wait().await?;
let out = out_task.await???;
let err = err_task.await???; // always joined even if only stdout is parsed
```

- A `Stdio::piped()` stream with no reader is a deadlock. `Stdio::null()` avoids the deadlock but discards diagnostics and must be a deliberate, documented tradeoff in the owning wrapper (for example `harness/stdio.rs::spawn` currently nulls stderr; keep it explicit rather than accidental).
- Drain concurrently from the start, not after `wait()`; waiting first deadlocks as soon as a pipe buffer fills. `Command::output()` drains both internally; use it only when you need the whole output and the output size is bounded/trusted.
- Cap retained stderr/stdout (prefix or ring buffer) while continuing to drain and discard beyond the cap so the child never blocks. `tailnet/bootstrap.rs::run_on` bounds stdout to 16 MiB and retains only a bounded prefix of stderr while the channel loop keeps consuming; `harness/codex.rs::probe` drains stdout and stderr on separate threads for a short bounded probe, but its `stderr` string should be capped too.
- Bound capture memory for both streams; do not push unbounded lines from a child into an unbounded channel. Use a bounded channel or in-task ring buffer. Cap line length in the child-reader (same bounded line rule as network input).
- Never interpolate raw child stderr/stdout into logs or errors without trimming/redacting to a short single line. Report exit status plus at most a bounded, cleaned snippet.
- On cancellation/timeout/error: close stdin, send kill, await `wait()` with a bounded timeout, then abort/reap the reader tasks. A child that ignores termination escalates to `start_kill`/`kill` and is reaped; never leave it running unowned.

### Shell-free argument construction

**Rule.** Launch programs directly with an argument vector; never pass untrusted or constructed text through a shell/interpreter.

- Use `Command::new(program).args([...])` or `launch::quiet_command(program)`. Never use `sh -c`, `bash -c`, `cmd /C`, or PowerShell string interpolation with variable data. Windows URL/file opening uses `rundll32.exe url.dll,FileProtocolHandler <value>` as one argv entry; when PowerShell is the fallback, `powershell_literal` escapes single quotes for a fixed template and the value is validated first.
- Validate and allowlist inputs before launch: URLs must be plain `http(s)` with length and control-character limits (`launch::is_launchable_url`); file paths must exist, be regular files where required, and contain no control characters; tailnet hosts/users must match strict character/length rules (`tailnet/bootstrap.rs`). Reject option-looking values and values containing quotes/control/shell metacharacters.
- Resolve the program path from discovery or typed config, not by interpolating untrusted input into a PATH lookup. Use `startable()` for Windows extension resolution and fixed known programs (`rundll32.exe`, `open`, `xdg-open`, `gio`) as documented.
- Environment is explicit: pass only the typed env entries the child needs; do not inherit secret-bearing ambient environment wholesale or rely on user-global config for required settings. Keep provider configuration deterministic in code (Tavall AI rule for Codex/MCP servers).
- Launch through an owning wrapper module (`launch.rs`, `harness/stdio.rs`, `tailnet/bootstrap.rs`, `computer/browser.rs`); ordinary domain and transport code never builds raw `Command` argument lists for third-party tools. Apply [Third-Party Tool Boundaries](../code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md) to external binaries and native libraries.

### Live launch capability guards

**Rule.** Capability and safety authorization is checked immediately before a subprocess starts or is reused, not only when a session or settings object was created.

```rust
// harness/stdio.rs::spawn - check after resolving/constructing the command and immediately before spawn.
let path = super::startable(program);
let mut command = Command::from(crate::launch::quiet_command(&path.to_string_lossy()));
command.args(args).kill_on_drop(true);
command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
guard.check()?; // reads live grant/stop state; fails closed
let mut child = command.spawn().map_err(|error| format!("could not start {}: {error}", path.display()))?;
```

- A guard check performed earlier in the request is a TOCTOU gap. Check after program selection and command construction, immediately before `spawn()`; recheck before reusing an already-running harness/browser process (`LaunchGuard::check` contract in `harness/mod.rs`).
- The guard reads live local authority: capability grants (`AgentHarnesses`, `ComputerUse`, `LocalInference`), emergency stop/takeover latch, and any device-level allowlist. It must not trust a remote message or cached session capability alone.
- Guard failure returns a typed refusal before creating the process; never spawn then kill to enforce permission. Record a bounded/rate-limited refusal event where the operation is auditable.
- For automation browsers and computer-use actions, apply the same ordering before launching the browser, before each input action, and before opening an input-driving session; emergency stop closes automation browsers and halts streams.
- Test the refusal path with a guard that always denies and assert no process starts (`harness/stdio.rs` test `revoked_launch_guard_refuses_before_process_creation` is the model).

##### Why: pipe and launch bugs hang or escape the process boundary

A full stderr pipe deadlocks a healthy child; a stale capability check launches a tool after the user revoked access. Draining every pipe and checking live guards at spawn eliminate both classes of production failure.

## Transport Tiering and Backpressure

Transport code must declare its tier, framing, identity, capability checks, bounds, and failure semantics. Do not let a high-level stream API hide whether bytes cross loopback HTTP, a tunnel WebSocket, a TLS private session, or a multiplexed tailnet SSH channel.

### Tier responsibilities

| Tier | Identity/capability boundary | Framing and bounds | Failure/backpressure semantics |
| --- | --- | --- | --- |
| Loopback HTTP/model channel (`transport/models.rs`) | Local loopback only; discovered runtimes only; no arbitrary forwarding/redirects/credentials; live inference grant | Hyper `max_buf_size(16 KiB)`; request body `Limited` to `MAX_REQUEST`; allowlisted methods/paths; re-probe runtime before forwarding | Typed status (`400/404/413/503/502`); revoked grant ends in-flight streams via watch; never auto-follow redirects |
| Tunnel v2 (`transport/mod.rs`, `wire.rs`, `credit.rs`) | Authenticated, PQ-verified device key; per-connection capability filtering on OPEN | `MAX_PAYLOAD` 8,000-byte frame payload; sequence validation; replay window bounded; per-stream inbound `mpsc::channel(credit::MAX)`; credit window dynamic | Sequence gap/invalid frame rejects; queue full/IPC overflow triggers link close/reconnect; unacked frames replay bounded; each stream has credit and task; slow stream isolated |
| Private session (`transport/private/endpoint.rs`) | Channel 5 private TLS 1.3 + ALPN; pinned device/browser proof; live `may_stay` recheck; per-session permissions | `MAX_MESSAGE` 16 KiB handshake; `MAX_HANDSHAKES` semaphore; 10 s handshake limit; 1 s goodbye; stream copy is bidirectional | Refusal codes typed; recheck loop ends session within bound on revoke/off/list change; handshake slots released immediately after start |
| Tailnet multiplexer (`mux.rs`) | Owner-only Unix socket / SSH session; per-stream credit | 9-byte header; `MAX_FRAME` 1 MiB validated before allocation; per-stream `ON_THE_WAY` bytes; bounded `mpsc::channel(256)` frames; `BUFFER` 256 KiB | One unread stream can't stall others (`MORE` credit per stream); non-protocol input ends the session; frames desync ends session cleanly |
| Loopback panel/extension/local MCP (`ui.rs`, `computer/own.rs`, `computer/mcp.rs`, `door.rs`) | Loopback bind, Host/Origin/token checks, secret file for extension, request cap | Request/header/body caps defined (`MAX_REQUEST`, `MAX_HEADER_BYTES`, `MAX_BODY_BYTES`); line-reader gaps noted above apply | Reject malformed/oversized requests with typed status; close connection; never leak internal details in 404/error |

### Backpressure rules

- Bound every queue between a producer and consumer. When full, choose one explicit policy: **await** (propagate backpressure), **try_send and refuse/drop with a typed signal** (real-time streams/telemetry), or **close the stream/peer** (protocol overflow). Record the policy in code and tests.
- Per-stream credit/flow control: a slow or non-reading stream must not consume unbounded memory or block unrelated streams. `mux.rs` gives each stream its own `may_send` semaphore and only grants more credit when the consumer writes bytes; `transport/credit.rs::Window` starts bounded, grows only on demand and only up to `MAX`, and releases permits through `grant()`.
- Priority is explicit and bounded: control (`CREDIT`, ack/close), terminal, chat/computer-use, bulk data. Priority must not starve control frames, and a high-priority stream must not bypass its credit window. `transport/wire.rs` ranks frames and enforces a max pending count (`Wire.count == 8192` currently closes/overflows the link rather than growing).
- Replay/ack/retransmit windows are bounded. If the replay buffer is full, refuse/close and resynchronize (`resume` token / fresh session) rather than silently dropping unacknowledged required data.
- A slow consumer on a bounded channel should either be disconnected with a typed overflow or receive a truthful `dropped`/`lagged` count. Never report successful delivery for dropped frames.
- Backpressure decisions belong at the transport/stream boundary, not in domain handlers. Domain code returns typed results; the adapter chooses queueing/shedding.

##### Why: tiers have different trust and failure models

Loopback, tunnel, private TLS, and tailnet mux each have distinct identities, frame limits, and peers. Making the tier and its bounds explicit prevents accidental capability widening, head-of-line blocking, and unbounded buffering at the wrong layer.

## Locking and Zero-Deadlock Rules

### Choosing a lock

| Need | Use | Constraints |
| --- | --- | --- |
| Short synchronous shared mutation, no `.await` inside | `std::sync::Mutex<T>` (or `parking_lot::Mutex`) | Guard never crosses `.await`, I/O, blocking call, spawn, or unknown callback; poison handled explicitly |
| Shared state whose guard must survive `.await` | `tokio::sync::Mutex<T>` | Never `.blocking_lock()` on async worker; critical section minimal; prefer channel/actor ownership |
| Read-mostly immutable snapshot | `Arc<T>` with immutable data; `arc-swap`/atomic handle swap for replacement | Never mutate in place after publishing; snapshot before await |
| Cancellation / latest-value signal | `tokio::sync::watch` | Bounded latest-value semantics; handle `changed()`/`borrow()` correctly |
| Flags/counters with independent fields | `AtomicBool`/`AtomicU64` with documented ordering | No multi-field invariant spread over atomics; use a lock/message owner for invariants |
| Single-owner state | `&mut self`, command channel, actor task | Preferred over shared locks |
| Cross-process state | OS file lock (`File::try_lock`/`lock`) + RAII guard | Bounded wait, documented lock file, unlock on Drop; never hold across child re-entry |

### Zero-deadlock rules

1. **Never hold a lock across `.await`.** A `std::sync::MutexGuard` held across an await compiles and can deadlock every task sharing that mutex; Clippy's `await_holding_lock` is not guaranteed for every pattern. Clone/extract what you need, drop the guard, then await.
2. **Never call blocking I/O, `Command::*`, `spawn`, `join`/`await` on a task, or unknown external callbacks while holding a lock.** Collect the action, drop the guard, then perform it. Lock guards in `Drop` are prohibited unless `try_lock` and non-blocking cleanup only.
3. **Use one lock at a time when possible.** When multiple locks must be held, define and document a single acquisition order per owner and never acquire in reverse. Every path that nests locks must follow the same order.
4. **Do not await a task while holding a lock that the task needs.** If the task can call back into the owner, release first or use a message/join outside the guard.
5. **Never wait indefinitely for a lock in a shutdown/drop path.** `Drop` must not lock a mutex that a cancelled task might hold; use `try_lock`, channels, or abort-without-lock cleanup.
6. **Never `.lock().unwrap()` or `.read().unwrap()`/`.write().unwrap()` in shared/runtime/async code.** Poisoning is a real state; recover with `unwrap_or_else(|p| p.into_inner())` only when valid, or return a typed error (`cert.rs::Certificates::current` returns `"certificate store poisoned"`). Do not use `blocking_lock()` on async workers.
7. **Avoid calling `Drop` on a guard-owning object while holding a lock it may acquire.** Move objects out of the critical section (`Option::take`, `HashMap::remove`, clone `Arc`) and drop them after releasing the guard.
8. **Cross-process file locks have the same discipline:** acquire with a bounded wait or fail with typed `Busy`; never hold the file lock while blocking on user input, network I/O, or spawning a process that may acquire the same lock; unlock via an RAII guard on every exit path.
9. **Audit lock order when adding a lock to a struct with multiple mutexes.** `computer::Engine` (sessions, per-session `last_seen`/`streams`, `input_lease`) and `Environment` (state, uploads, open rooms) must use one documented order; never lock `sessions` while holding a session map or vice versa without a recorded order. Prefer cloning `Arc<Session>` under the map lock, dropping the map guard, then locking the session.
10. **Use `try_lock` only for optional/non-blocking paths, never to silently skip a required mutation.** If a required lock is busy, propagate backpressure/refusal, don't continue without updating state.

```rust
// BAD: panic on poison, lock held across await, nested lock with unknown order.
let mut sessions = self.sessions.lock().unwrap();
let session = sessions.get(&id).unwrap();
let mut last = session.last_seen.lock().unwrap();
notify_remote(session.id.clone()).await;

// GOOD: lock map -> clone Arc -> drop -> lock session briefly -> drop -> await outside locks.
let session = {
    let sessions = self.sessions.lock().unwrap_or_else(|p| p.into_inner());
    sessions.get(&id).cloned()
};
let Some(session) = session else { return None };
{
    let mut last = session.last_seen.lock().unwrap_or_else(|p| p.into_inner());
    *last = Instant::now();
}
notify_remote(session.id.clone()).await;
```

##### Why: lock discipline is a liveness property

Most Tokio "hangs" are not slow I/O; they are a task waiting on a lock held by a task waiting on it, or a runtime worker blocked by a sync mutex. Short, ordered, await-free critical sections preserve liveness and make poisoning/cleanup predictable.

## Current Inspected Limits and Policy Review

The following values were observed in `tavall-link-client` at commit `c50547c531c89fa279d592a298e3408825c74054`. They are documented so reviewers can classify each as a protocol/security constant or operator-policy capacity, and migrate the latter into validated configuration with explicit rationale.

| Area | Inspected constant/value | Classification and review note |
| --- | --- | --- |
| Tunnel frame payload | `MAX_PAYLOAD = 8000`; header 5/13 bytes; `Wire.count == 8192`; `Wire.replay` cap 2048; `credit::INITIAL = 128`, `credit::MAX = 2048` | Framing/window bounds are protocol/flow-control invariants; operator-facing stream capacity should be reviewed as policy |
| Tailnet mux | `MAX_FRAME = 1 MiB`, `PIECE = 32 KiB`, `BUFFER = 256 KiB`, `ON_THE_WAY = 1 MiB`, frame channel 256 | Protocol framing and flow-control bounds; document and keep consistent across peers |
| Private session | `MAX_MESSAGE = 16 KiB`, `MAX_HANDSHAKES = 8`, handshake 10 s, `GOODBYE = 1 s`, `MAX_BROWSERS = 64`, `MAX_REQUESTS = 8` | Handshake/message caps are protocol/security bounds; browser/request concurrency is operator-policy capacity and should be config-backed |
| Computer-use | `max_sessions = 4`, `max_global_streams = 2`, fps/duration/bytes/dimension limits in `StreamLimits` | Explicit policy object exists for streams; session count and handshake/stream ceilings still need operator-policy justification/config or docs |
| Child process/SSH | `MAX_OUTPUT = 16 MiB`, `MAX_STDERR = 64 KiB`, `MAX_INPUT = 128 MiB`, `MAX_COMMAND = 8 KiB`, `MAX_AGENT_IDENTITIES = 32`, 15 s connect, 300 s run | Output/stderr caps are memory bounds; timeouts and identity count are policy and should be documented per operator |
| Line/HTTP/JSON | `harness/stdio.rs` `MAX_LINE = 64 MiB` (post-read check), `BufReader` 64 KiB; `MAX_HEAD = 64 KiB`; `MAX_HEADER_BYTES = 16 KiB`; `MAX_BODY_BYTES = 2 MiB`; `MAX_REQUEST` 16 KiB / 256 KiB / 512 KiB | Header/body caps are protocol/security bounds; `MAX_LINE` must be lowered/reviewed and enforced while reading; each value needs an owner comment |
| Uploads | `MAX_BYTES = 50 MiB`, `MAX_UPLOADS = 16`, `MAX_RETAINED_BYTES = 200 MiB`, 10 min/60 min lifetimes | Retention/capacity policy; validate against disk budget and expose operator policy or documented product limit |
| Locks | `.lock().unwrap()` sites in `transport/credit.rs`, `transport/mod.rs`, `mux.rs`, `computer/mod.rs`, `transport/private/endpoint.rs`, and others | Migration debt; replace with explicit poison handling and await-free critical sections per this chapter |
| Unbounded queues | `main.rs` `StreamMap` with `mpsc::unbounded_channel`; `harness/stdio.rs` outbound/incoming unbounded; `computer/own.rs`; `harness/acp.rs` rooms/updates; `environment/mod.rs` happenings; `desktop.rs` | Migration debt; convert untrusted/slow-consumer paths to bounded channels with explicit overflow/close policy and tests |

## Review Checklist

- [ ] Runtime created once at entry; no private runtimes/executors; owned blocking threads named, justified, and stoppable.
- [ ] Every spawned task has a tracked handle/owner or explicit stop signal; no fire-and-forget per-request tasks.
- [ ] Cancellation is cooperative and tested; cleanup runs after `select!`; timeout paths remove pending waiters.
- [ ] `Drop` does not panic/block/lock; async shutdown flushes, drains, kills, waits, and reaps.
- [ ] Every child with piped stdout/stderr drains all pipes concurrently; retained stderr/stdout is capped and cleaned; exit status is checked.
- [ ] Child processes use argv, never a shell; programs/URLs/paths/args/env are validated; no secrets in argv/env/logs.
- [ ] Live capability/emergency-stop launch guard runs immediately before spawn and reuse; denial is tested with no process created.
- [ ] Every line/frame reader bounds bytes while reading and validates lengths before allocation; decompression is bounded.
- [ ] Oversized/malformed frame on one stream cannot terminate unrelated streams/peers; isolation is tested.
- [ ] No unbounded channels/buffers/maps on network, per-item, or slow-consumer paths; overflow/drop policy is explicit and observable.
- [ ] Transport tiers document identity, framing, limits, priority, and backpressure; slow streams don't stall others.
- [ ] No lock guard crosses `.await`; no blocking/I/O/await/unknown callback under lock; one documented lock order; no `.lock().unwrap()`.
- [ ] Capacity constants are classified as protocol/security invariant or operator policy; policy ceilings are config-backed/validated with rationale.
- [ ] All `unsafe` blocks have an adjacent `// SAFETY:` proof and stay in platform/FFI boundaries.
- [ ] Tests cover bounded-reader overflow, frame isolation, pipe draining (stdout + stderr), cancellation/drop cleanup, and lock/serialization outcomes.

## DOC TODO:

- [ ] Replace `read_until` + post-read size checks in `harness/stdio.rs` and `computer/mcp.rs` with bounded incremental line readers and add overflow/isolation tests.
- [ ] Migrate `.lock().unwrap()` sites and `mpsc::unbounded_channel` queues in `tavall-link-client` to the patterns in this chapter; track each as migration debt with tests.
- [ ] Convert operator-policy capacity constants (`max_sessions`, `MAX_HANDSHAKES`, `MAX_BROWSERS`, `MAX_REQUESTS`, stream/connection ceilings) into a validated typed policy with documented defaults, or record the security rationale where a fixed bound is intentional.
- [ ] Add a shared bounded-reader utility and stderr-draining helper (with unit tests) so modules do not each hand-roll subtly different line/frame limits.
- [ ] Promote the concurrency/I/O Rust lint proposals in [Rust Testing and Lint](RUST_TESTING_AND_LINT.md) from shadow to binding-ready after adapters and baseline validation land.
- [ ] Reconcile this chapter with the Rust locking audit of `computer::Engine` and `Environment` (document lock order per owner).
- [ ] Link canonical production examples once fixes land on `tavall-web` main; keep the inspected commit as historical evidence only.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/rust/RUST_CONCURRENCY_AND_IO.md` | 2026-12-29 6:30 AM PST | Rust concurrency/IO chapter integrated against `tavall-link-client` `c50547c531c89fa279d592a298e3408825c74054`. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-29 | Shared quality policy is GitHub-owned in this pass; no Notion twin requested. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-29 6:30 AM PST | GitHub | `CREATED` | `TavallStudios/tavall-docs/docs/quality/rust/RUST_CONCURRENCY_AND_IO.md` | — | Rust architecture design task; production evidence inspected in `tavall-web/tavall-link-client/src`. | Defines Tokio task lifecycle, cancellation, drop safety, bounded readers, stderr draining, launch guards, transport backpressure, and locking rules. |

</details>
