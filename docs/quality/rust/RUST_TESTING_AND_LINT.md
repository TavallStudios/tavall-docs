# Rust Testing and Lint

> **Status:** Active  
> **Authority:** Binding Rust specialization of [Testing and Git](../code-architecture/TESTING_AND_GIT.md), [Rust Code Architecture](../RUST_CODE_ARCHITECTURE.md), and the Tavall Lint rule-pack contract in [Tavall Lint — TECHNICAL](../TAVALL_LINT_TECHNICAL.md)  
> **Applies to:** Tavall-owned Rust crates, workspaces, binaries, test suites, and Rust rule proposals for the Tavall Lint rule pack

This chapter owns Rust test layout, deterministic fakes/in-memory pipes, Rust verification commands (`cargo test`, `cargo clippy`, `cargo fmt`), and proposed Rust rules for `tavall-lint-rules.json`. Shared testing policy remains with [Testing and Git](../code-architecture/TESTING_AND_GIT.md); the lint engine lifecycle and authority-pinning contract remain with [Tavall Lint — TECHNICAL](../TAVALL_LINT_TECHNICAL.md) and [Tavall Lint — DESIGN](../TAVALL_LINT_DESIGN.md).

No claim in this chapter means a Rust lint engine is already implemented. All Rust rule records below are **proposed** and start in `shadow` lifecycle so they can be loaded, inspected, and shadow-run without blocking until adapters exist, the rule pack validates, and an approved baseline is established.

## Scope and Authority

- The shared `Testing and Git` chapter owns real-behavior-first testing, test-removal policy, infrastructure tests, full-flow tests, and Git discipline. This chapter maps those expectations to Rust tooling, module layout, and deterministic fakes.
- [Rust Code Architecture](../RUST_CODE_ARCHITECTURE.md) owns the behavioral bans that tests and lint rules enforce. Rule records below point to the owning section in `RUST_CODE_ARCHITECTURE.md`, `RUST_CONCURRENCY_AND_IO.md`, or `RUST_PRIMITIVES_MAPPING.md`; this chapter does not silently redefine those sections.
- `tavall-lint-rules.json` owns stable rule IDs, lifecycle, severity, exceptions, and authority pins. This chapter supplies proposed records ready to merge into that pack plus the adapter/engine names they require.
- Deterministic analyzers come before AI review. A test must fail when production behavior regresses; an advisory review or heuristic rule must not claim to prove type safety, memory bounds, or runtime liveness that only a test or compiler check can prove.

Production test evidence was inspected in `tavall-web/tavall-link-client/src/` at commit `c50547c531c89fa279d592a298e3408825c74054`. That crate has extensive colocated `#[cfg(test)]` tests (including feature-gated test modules and submodule test files) and external `e2e/`/`packaging/` verification scripts. The inspected inputs did not contain a checked-in `rust-toolchain.toml`, `[workspace.lints]` configuration, or a `tests/` integration directory; the gates and layouts below state what must be adopted for new Rust work, not a claim that CI already enforces them.

## Test Layout

### Unit tests

- Put behavior tests in the module they exercise: `#[cfg(test)] mod tests { use super::*; ... }` at the bottom of `src/<domain>/<role>.rs`. Tests compile only under test builds and have access to private invariants without reflection.
- When a module's tests become large or need shared fixtures, move them to a feature-adjacent test submodule without moving production ownership: `src/transport/models/tests.rs`, `src/environment/installs/tests.rs`, `src/transport/private/tests.rs`, `src/transport/private/endpoint_tests.rs`, `src/transport/private/recovery_tests.rs`.
- Test helper modules/fakes live behind `#[cfg(test)]` (for example `computer::fake`) or `pub(crate) mod fake` gated by `#[cfg(test)]` at its parent. Do not ship test fakes in the default production build unless a documented feature intentionally provides a fake provider for external consumers.
- Test module names describe the unit under test; do not dump tests for unrelated domains into one `tests.rs` file. A pure helper gets tests beside its owner or through the owning public behavior; avoid testing private helpers only to inflate coverage.

### Integration tests

- Public crate API and cross-module flows belong in `tests/<capability>_test.rs` (for example `tests/tunnel_frames_test.rs`, `tests/settings_config_test.rs`) and use only the crate's public surface. Add `src/lib.rs` (or a workspace library crate) when the binary currently hides reusable production behavior in `main.rs`.
- Integration tests that need real OS sockets bind loopback `127.0.0.1:0` or use Unix socket pairs; tests that just exercise byte framing use `tokio::io::duplex` inside unit/integration tests instead of opening ports.
- Feature-gated behavior needs tests that prove both sides of the feature boundary:
  - `private-session` enabled: handshake, allowed-browser list, revocation/recheck, oversized handshake message, busy-handshake refusal;
  - `private-session` disabled (guest build): no private-session offering, no allowed-browser file writes, clear refusal (`guest_build` test module in `transport/mod.rs` is the model);
  - `computer-use` enabled/disabled and `tray` platform variants: compile and test the stub/platform paths or explicitly report them as untested on that host.
- External end-to-end harnesses under `e2e/` and packaging checks under `packaging/` are supplementary OS/browser/display evidence. They do not replace unit or integration tests for protocol parsing, permissions, safety latches, or config, and they must fail closed/record exact environment requirements.

### Test files and CI surfaces

- Do not commit test-only binaries to the default runtime unless they are gated and documented as test tooling. Prefer a test helper compiled as a separate `[[bin]]` behind `required-features = ["test-helper"]` or an integration-test fixture when real process supervision is under test.
- Keep snapshot/golden fixtures explicit and small (`transport/golden.rs` is an example of golden protocol evidence); do not add opaque binary blobs when a small typed fixture proves the contract.

## Test Naming and Determinism

- Name tests as behavior statements in `snake_case`: `priority_preserves_stream_order_and_replay_is_cumulative`, `a_stream_nobody_reads_does_not_hold_up_the_others`, `a_session_that_speaks_something_else_ends`, `a_damaged_file_lets_nobody_in_and_is_never_overwritten`, `revoked_launch_guard_refuses_before_process_creation`, `only_a_revoked_key_is_replaced`, `a_reload_is_not_a_close_and_a_silent_page_is`.
- Avoid `test_` prefixes and vague names (`test_ok`, `works`, `handles_error`). One test proves one behavior or one tightly related contract; the name should explain what broke when CI turns red.
- Every behavior test asserts an observable result or verifies a required side effect/call. A test that only executes code, only constructs an object, or only checks compilation is not behavior coverage.
- Isolate filesystem and process state: create a unique temp directory per test (`std::env::temp_dir().join(format!("tavall-…-{}", random_hex(6)))`), clean it up, and point config/settings/file roots there. Never read or write the developer's real `~/.config/tavall-link` in a test.
- Process-wide environment variables are shared by parallel tests. Serialize tests that mutate them behind a `static Mutex<()>` guard (for example `memory_plane::ENV_LOCK`) and restore the old value on drop; prefer passing paths/deps explicitly over mutating `std::env` where the production API allows it.
- Avoid fixed sleeps for readiness/synchronization. Use channels, `Notify`, oneshots, or bounded polling with a deadline/`tokio::time::timeout`. When polling is unavoidable (external process/file), use a deadline generous enough for slow CI runners and exit as soon as the condition holds; do not race with a fixed 20 ms sleep (`settings_sync` test comments record Windows CI needing a longer wait).
- Wrap potentially hanging async operations in `tokio::time::timeout` so a regression fails the test instead of hanging the suite.
- Inject time and platform facts: pass `SystemTime`/`Instant` or step counts to pure state machines (`Recovery::due`, `window_gone`, `page_fresh`, `after_close`); use debug-only test pacing variables only when the release path ignores them (`TAVALL_LINK_TEST_RECOVERY_STEPS` is debug-gated in inspected code).
- Bind `127.0.0.1:0` for loopback tests and recover the assigned port from the listener. Use TLS/private-session test certificates generated in memory; never commit private keys or connect to external Tavall hosts in unit tests.
- Do not depend on test execution order. Each test prepares its own world; class/module-level setup is limited to immutable fixtures and temp roots that tests do not mutate across cases.

## Deterministic In-Memory Pipes and Fakes

- Prefer `tokio::io::duplex(capacity)` for byte-stream protocols, framing, HTTP/WebSocket-over-duplex, tunnel flows, and timeout/cancellation tests. The bounded duplex buffer also exercises backpressure: a writer blocks or errors exactly like a full socket buffer.
- Write protocol engines against `AsyncRead + AsyncWrite + Unpin + Send` generics or explicit stream traits so tests can inject duplex ends: `mux::Session::over`, `mux::answer`, `environment::serve::serve<S>`, `transport::private::endpoint::Endpoint::serve<IO, T, F, Fut>`. Do not hardwire `TcpStream` when a generic stream would make the protocol deterministically testable.
- Test real loopback sockets only when the socket/HTTP/TLS library behavior is the subject: TLS handshake/ALPN, WebSocket upgrade, HTTP/1 request parsing, redirect/proxy behavior, or TCP connect/backoff. Keep them on `127.0.0.1:0` and close them in guards.
- Fake traits and injected closures instead of external tools:
  - `computer::fake::FakeDesktop` records screen/input/window calls and returns typed `DesktopError`;
  - test `Harness`/`Handle` and `FakeReport` record prompts, answers, subscriptions, and launches, and emit typed outcomes/errors;
  - `Environment::new(home, find, grants)` accepts injected `find` and `grants` closures so tests can enable/revoke capabilities and assert live rechecks without touching global settings;
  - `LaunchGuard::new(|| false)` proves a revoked harness refuses before process creation.
- Fake child processes and stdio peers:
  - for JSON-RPC/protocol parsing, feed lines through an in-memory duplex or directly into the reader/parser rather than spawning a real CLI;
  - to test process supervision itself, compile a tiny deterministic helper binary or use a test-only mode of the current executable that writes controlled stdout/stderr (including > pipe-buffer stderr), ignores or honors termination for a bounded time, and exits with a chosen code; assert drain, cap, timeout, kill, and wait/reap behavior;
  - never invoke third-party CLIs (`ffmpeg`, `git`, browser binaries, agent harnesses) in unit tests. If an OS/browser integration must be verified, put it in the environment-gated e2e layer and report its prerequisites.
- Fake implementations must not mock the subject under test. Test production parsers, permission intersections, state machines, bounded readers, and shutdown logic directly; fake only the clock, OS, network peer, subprocess, or storage root.
- Inject failure paths: make a fake return `Err`, fill a bounded channel/duplex to prove backpressure, drop a client mid-request to prove cleanup, revoke a grant mid-stream to prove the watch/stop path, and assert the pending waiter/stream/child/temp file is gone afterward.

### Expected cleanup assertions

- Pending request maps are empty after timeout/error (for example `Peer::waiting`, `computer::own::browser().waiting`).
- Owned tasks ended/aborted and child processes were reaped; no temp files or partial uploads remain; temporary directories are removed.
- Stream maps drop entries and cancel permits release (`session.streams` empty after close; `active_streams` decremented; semaphore permit released after handshake refusal).
- Revocation/emergency stop takes effect within the documented bound and refuses new work with a typed code.

## Cargo Verification Gates

The following commands are the proposed required verification set for Rust changes. Adopt them through the owning Rust repository/CI wrapper (`tavall-ci`, crate packaging scripts) and pin the toolchain via `rust-toolchain.toml`; do not treat them as already wired in inspected `tavall-link-client`.

```sh
# L0: compile-check all targets/features with locked dependencies.
cargo check --workspace --all-targets --all-features --locked

# L1: formatting and static analysis.
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings

# L2: behavior tests on default and feature-reduced builds.
cargo test --workspace --locked
cargo test --workspace --no-default-features --locked
# Feature combinations required by the crate's capability matrix, for example:
cargo test --workspace --no-default-features --features private-session --locked
cargo test --workspace --no-default-features --features computer-use --locked

# L3: package/release or OS/browser e2e evidence as applicable (owning scripts only).
```

### Clippy and compiler policy

Adopt a workspace lint baseline (`[workspace.lints.rust]` / `[workspace.lints.clippy]` in `Cargo.toml`, inherited by member crates) with at least:

| Lint / setting | Policy |
| --- | --- |
| `unsafe_code = "forbid"` (workspace) | Allow only inside a platform/FFI module with a scoped `#[allow(unsafe_code)]` and `// SAFETY:` proof; no `static mut` |
| `clippy::unwrap_used`, `clippy::expect_used` (restriction) | Deny in production; tests/tooling may allow at the test module with a reason. Prefer typed `?`/`map_err`/`ok_or_else` |
| `clippy::panic`, `clippy::todo`, `clippy::unimplemented` | Deny in production; tests may allow for assertion helpers if needed |
| `clippy::dbg_macro`, `clippy::print_stdout`, `clippy::print_stderr` | Deny in library/domain modules; entry/CLI boundary may allow for deliberate user output |
| `clippy::await_holding_lock`, `clippy::await_holding_refcell_ref` | Deny; no lock guard across `.await` |
| `clippy::mem_forget`, `clippy::large_enum_variant` | Review/deny by default; no resource leak via `mem::forget` |
| `unused_must_use` | Deny; never ignore a `Result`/`JoinHandle`/permit accidentally |
| `clippy::redundant_clone` (optional nursery) | Review; avoid cloning large payloads on hot paths |

- `#[allow(clippy::...)]` or `#[allow(rust_lint...)]` must be scoped to the smallest item and include a reason comment. Blanket crate-level allows require review.
- Clippy does not prove semantic rules such as bounded line reading, stderr draining, capability re-checks, or frame isolation. Those require the AST/structural adapter and targeted tests below.
- `cargo test --doc` runs doc tests when present; examples in docs that are illustrative and not compiled should be marked `ignore`/`no_run` rather than silently broken.

### Verification ladder and reporting

| Rung | Evidence | What it proves |
| --- | --- | --- |
| L0 | `cargo check --all-targets --all-features --locked` | Code and feature combinations type-check with locked dependencies |
| L1 | `cargo fmt --check`, `cargo clippy -D warnings`, `tavall-lint --mode shadow` Rust rules | Style, obvious panic/lock hazards, structural bans from the rule pack (as implemented) |
| L2 | `cargo test` default + feature matrix | Protocol, permission, lifecycle, cancellation, cleanup, and failure behavior on real code with deterministic boundaries |
| L3 | packaging build, loopback/TLS tests, `e2e/` OS/browser scripts | Process packaging, platform adapters, real socket/TLS/HTTP behavior, display/browser integration where required |

Report exactly which commands ran, feature sets, OS/toolchain details, and any skipped L2/L3 rung with its blocker. Do not claim a test ran if the command was not executed; do not claim a platform/display path is verified from an in-memory fake alone.

## Proposed Rust Lint Rules

Every rule below is a **proposal** for `tavall-lint-rules.json`:

- `policyStatus: "proposed"`, `lifecycle: "shadow"` until the adapter is implemented and shadow evaluation is reviewed.
- `severity` describes the intended severity once accepted; `REVIEW` means contextual review required, not an automatic block.
- `categories` reference existing linked inventory categories (reciprocal links must be added to the inventory entries when merging). Inventory mapping does not itself mean binding enforcement.
- `engine` follows the existing one-rule-per-engine dispatch model in `lint_shadow.evaluate` (an engine function receives only the repository snapshot, not the rule id). Each proposal therefore reserves a unique engine key, normally `<rule-id-with-dots-as-hyphens>` (for example `rust-no-repository-types`). Implement each checker in `scripts/ci/tavall_lint/rules_rust.py` and register it in `lint_shadow.py` `SNAPSHOT_ENGINES` (thereby `SUPPORTED`) before merging the rule into the pack: unimplemented engines are rejected for `shadow`/`binding-ready` lifecycle by `load_pack`.
- Proposed checker families map to the existing adapters as follows: deterministic structural checks use the canonical wrapped `ast-grep` Rust grammar via `tavall-ast-grep` (`rust-no-repository-types`, `rust-no-unchecked-unwrap`, `rust-no-silent-error-swallow`, `rust-no-unbounded-channel`, `rust-no-shell-command-interpolation`, `rust-launch-capability-guard`, `rust-no-hardcoded-capacity-ceiling`, `rust-no-vague-module-or-role-name`, `rust-no-static-service-locator`, `rust-no-static-mutable-state`, `rust-no-detached-untracked-task`, `rust-no-secret-in-logs-or-errors`, `rust-config-json-typed`, `rust-unsafe-requires-safety-comment`); focused analyzers cover bounded readers (`rust-bounded-reader-required`, `rust-frame-cap-before-allocation`) and production file length (`rust-no-god-module`); Clippy projection covers `rust-no-blocking-in-async`; contextual review checks (`rust-typed-error-contract`, `rust-oversized-frame-isolates-stream`, `rust-no-decorative-trait`, `rust-log-once-at-boundary`, `rust-test-in-memory-boundary`) emit findings for reviewer/agent disposition rather than an automatic rewrite. No checker is claimed implemented by this documentation task.

| Rule ID | Severity | Engine | Authority section | Detects |
| --- | --- | --- | --- | --- |
| `rust.no-repository-types` | ERROR | `rust-no-repository-types` | [Prohibited Repository and Evasion Names](../RUST_CODE_ARCHITECTURE.md#prohibited-repository-and-evasion-names) | New structs/enums/traits/modules named `*Repository` or repository rename evasions |
| `rust.no-unchecked-unwrap` | ERROR | `rust-no-unchecked-unwrap` | [Unchecked unwrap, expect, and panic](../RUST_CODE_ARCHITECTURE.md#unchecked-unwrap-expect-and-panic) | Production `.unwrap()`/`.expect()`/`panic!`/`todo!`/`unimplemented!`/unproved `unreachable!` |
| `rust.no-silent-error-swallow` | ERROR | `rust-no-silent-error-swallow` | [Silent error swallowing](../RUST_CODE_ARCHITECTURE.md#silent-error-swallowing) | `let _ = fallible`, `.ok()` statement, empty `Err(_)` arm, logged-then-swallowed failures |
| `rust.typed-error-contract` | REVIEW | `rust-typed-error-contract` | [Typed error contracts](../RUST_CODE_ARCHITECTURE.md#typed-error-contracts) | New public/library functions returning `Result<T, String>` instead of a typed error |
| `rust.no-unbounded-channel` | ERROR | `rust-no-unbounded-channel` | [Unbounded queues and buffers](../RUST_CODE_ARCHITECTURE.md#unbounded-queues-and-buffers) | `mpsc::unbounded_channel`, `UnboundedSender` on runtime paths, unbounded `std::sync::mpsc::channel` queues |
| `rust.bounded-reader-required` | ERROR | `rust-bounded-reader-required` | [Unbounded line reads](RUST_CONCURRENCY_AND_IO.md#unbounded-line-reads) | Unbounded `read_to_end`/`read_to_string`/`read_until`/`lines()` on untrusted streams without a cap |
| `rust.frame-cap-before-allocation` | ERROR | `rust-frame-cap-before-allocation` | [Header length validation before allocation](RUST_CONCURRENCY_AND_IO.md#header-length-validation-before-allocation) | Header-derived `vec![0; length]`/`with_capacity` without a prior max/checked bound |
| `rust.oversized-frame-isolates-stream` | REVIEW | `rust-oversized-frame-isolates-stream` | [Oversized frame isolation](RUST_CONCURRENCY_AND_IO.md#oversized-frame-isolation) | Shared/multiplexed reader aborting all streams or allocating an oversized frame instead of isolating the offender |
| `rust.stderr-drained-or-explicit-null` | ERROR | `rust-stderr-drained-or-explicit-null` | [Mandatory stderr draining](RUST_CONCURRENCY_AND_IO.md#mandatory-stderr-draining) | `stderr(Stdio::piped())` without concurrent drain, or unbounded stderr retention |
| `rust.no-shell-command-interpolation` | CRITICAL | `rust-no-shell-command-interpolation` | [Shell-free argument construction](RUST_CONCURRENCY_AND_IO.md#shell-free-argument-construction) | Shell/interpreter command strings (`sh -c`, `cmd /C`, PowerShell interpolation) and untrusted program/args |
| `rust.launch-capability-guard` | ERROR | `rust-launch-capability-guard` | [Live launch capability guards](RUST_CONCURRENCY_AND_IO.md#live-launch-capability-guards) | Capability-gated spawn/reuse without a live `LaunchGuard::check()`/grants check immediately before spawn |
| `rust.no-hardcoded-capacity-ceiling` | ERROR | `rust-no-hardcoded-capacity-ceiling` | [Capacity ceilings are operator policy](../RUST_CODE_ARCHITECTURE.md#capacity-ceilings-are-operator-policy) | Magic connection/concurrency/session ceilings without typed policy/config or documented security rationale |
| `rust.no-god-module` | ERROR | `rust-no-god-module` | [God modules](../RUST_CODE_ARCHITECTURE.md#god-modules) | Production `.rs` file over 800 non-test lines (excluding `#[cfg(test)]`) |
| `rust.no-vague-module-or-role-name` | ERROR | `rust-no-vague-module-or-role-name` | [Vague module and role names](../RUST_CODE_ARCHITECTURE.md#vague-module-and-role-names) | New `util`/`common`/`misc`/`helpers`/`manager` modules and `Manager`/`Helper`/`Util` type names |
| `rust.no-static-service-locator` | ERROR | `rust-no-static-service-locator` | [Global state and hidden composition](../RUST_CODE_ARCHITECTURE.md#global-state-and-hidden-composition) | `static`/`OnceLock`/`LazyLock` dependency containers, trait-object registries, or service lookup |
| `rust.no-static-mutable-state` | ERROR | `rust-no-static-mutable-state` | [Global state and hidden composition](../RUST_CODE_ARCHITECTURE.md#global-state-and-hidden-composition) | `static mut`, mutable static `Mutex`/`RwLock` maps outside an explicit process-owner allowlist |
| `rust.no-blocking-in-async` | ERROR | `rust-no-blocking-in-async` | [Blocking work on async workers](RUST_CONCURRENCY_AND_IO.md#blocking-work-on-async-workers) | `std::thread::sleep`, blocking `std::fs`/`net`/`process`/`Command::output` in async paths, lock guards across `.await`, `blocking_lock()` |
| `rust.no-detached-untracked-task` | WARNING | `rust-no-detached-untracked-task` | [Detached and untracked tasks](RUST_CONCURRENCY_AND_IO.md#detached-and-untracked-tasks) | `tokio::spawn(...);` / `thread::spawn(...);` handles dropped without owner/tracking or task-owner comment |
| `rust.no-decorative-trait` | REVIEW | `rust-no-decorative-trait` | [Decorative traits and forwarding wrappers](../RUST_CODE_ARCHITECTURE.md#decorative-traits-and-forwarding-wrappers) | Empty marker traits without justification, single-use wrapper traits, raw-container-exposing traits |
| `rust.log-once-at-boundary` | REVIEW | `rust-log-once-at-boundary` | [Logging](RUST_PRIMITIVES_MAPPING.md#logging) | Same failure logged at multiple layers / logged immediately before returning the same error |
| `rust.no-secret-in-logs-or-errors` | CRITICAL | `rust-no-secret-in-logs-or-errors` | [Secrets, logs, and errors](../RUST_CODE_ARCHITECTURE.md#secrets-logs-and-errors) | Interpolating token/password/secret/authorization/pairing code/typed text into logs, errors, or status |
| `rust.config-json-typed` | ERROR | `rust-config-json-typed` | [Config](RUST_PRIMITIVES_MAPPING.md#config) | YAML/`serde_yaml` config, `env::var` in domain modules, `serde_json::Value` domain config, fail-open required fields |
| `rust.unsafe-requires-safety-comment` | ERROR | `rust-unsafe-requires-safety-comment` | [Unsafe code and FFI](../RUST_CODE_ARCHITECTURE.md#unsafe-code-and-ffi) | `unsafe` without an adjacent `// SAFETY:` proof or outside a platform/FFI boundary; `static mut` |
| `rust.test-in-memory-boundary` | WARNING | `rust-test-in-memory-boundary` | [Test boundaries and fakes](../RUST_CODE_ARCHITECTURE.md#test-boundaries-and-fakes) | Protocol/framing tests using real external processes/network when in-memory duplex/fakes would prove the contract |

### Inline exceptions and baseline discipline

- Mechanical allow comments are narrow and line-scoped: `// rust-lint:allow-unwrap: <reason>`, `// rust-lint:allow-unbounded: <reason>`, `// rust-lint:allow-capacity: <policy owner + config key>`, `// rust-lint:allow-spawn-guard: <reason>`, `// rust-lint:allow-static: <process-owner reason>`. A reason is mandatory; an expired or stale allow is debt and must be reviewed.
- Review-level rules (`REVIEW`) do not block automatically. They produce a contextual finding that a reviewer or agent must resolve, waive with a reason, or convert to a deterministic rule/test once the pattern is proven.
- Baseline only approved legacy debt by rule/scope/fingerprint with owner, issue reference, reason, and review-by date; no blanket file ignores and no silent suppression. Fixing debt makes the baseline entry stale and must remove it.

## Rule Pack Integration and Pinning

The fenced JSON block below is an array of complete rule records for merging into the top-level `rules` array of `docs/quality/tavall-lint-rules.json`. It is not a standalone pack replacement.

To integrate:

1. Merge every rule object into `rules` without changing its `id`; verify IDs remain unique and match the pack's stable-ID grammar.
2. Add each new rule ID to the `rules` array of every linked `inventory.categories[category - 1]` entry. The pack validator requires reciprocal links; categories are inventory mappings, not new independent rules.
3. Keep `policyStatus: "proposed"` and `lifecycle: "shadow"`. `lint_shadow.load_pack` requires every `shadow`/`binding-ready` rule's engine to be in `SUPPORTED`, so merge a rule only together with its checker registration in `scripts/ci/tavall_lint/rules_rust.py` and `lint_shadow.py` (`SNAPSHOT_ENGINES`); a `binding-ready` rule additionally requires `policyStatus: "approved"` and proven shadow evidence. Do not fill `SUPPORTED` with placeholder engines that return no findings.
4. Re-pin `authority.revision` to the 40-hex commit that lands these docs and rules in `tavall-docs`. `authority.path`, `section`, `startLine`, `endLine`, `documentSha256`, and `sectionSha256` were computed against the integrated files in this change; after any content edit, recompute them with the same section-hash logic used by `lint_shadow.source_problem`.
5. Run `python3 scripts/ci/lint_shadow.py check --mode shadow` (or the owning `tavall-lint` wrapper) to confirm the pack and inventory validate, and `tavall-lint rules --category <n>` / `explain <rule-id>` to verify discovery projections.
6. When an adapter lands, implement its checker and fixtures, register the engine in `lint_shadow.py` `SNAPSHOT_ENGINES`/`SUPPORTED`, prove positive and negative cases plus false-positive review, shadow-run on representative Rust repositories, and only then promote a rule with an approved policy change.

### Authority pinning helper

After integrating and committing, run this from the `tavall-docs` repository root with the landing commit SHA as the argument. It recomputes line ranges, section hashes, document hashes, and the revision for every proposed `rust.*` rule and prints the updated authority objects. Apply them with the repository's normal JSON merge/edit flow so the existing `tavall-lint-rules.json` formatting is not rewritten wholesale.

```python
#!/usr/bin/env python3
"""Print re-pinned authority objects for proposed Rust rules after landing in tavall-docs."""
import hashlib, json, sys
from pathlib import Path

ROOT = Path.cwd()
RULES = ROOT / "docs/quality/tavall-lint-rules.json"
revision = sys.argv[1]
if len(revision) != 40 or any(c not in "0123456789abcdef" for c in revision):
    raise SystemExit("usage: repin_rust_rules.py <40-hex landing commit>")

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def section_range(lines: list[bytes], heading: str) -> tuple[int, int]:
    for i, line in enumerate(lines):
        text = line.decode("utf-8").rstrip("\r\n")
        if text.lstrip("#").strip() == heading and text.lstrip().startswith("#"):
            level = len(text) - len(text.lstrip("#"))
            end = len(lines)
            for j in range(i + 1, len(lines)):
                other = lines[j].decode("utf-8").rstrip("\r\n")
                if other.lstrip().startswith("#"):
                    other_level = len(other) - len(other.lstrip("#"))
                    if other_level <= level:
                        end = j
                        break
            return i + 1, end
    raise SystemExit(f"section not found: {heading}")

pack = json.loads(RULES.read_text(encoding="utf-8"))
pins = {}
for rule in pack["rules"]:
    if not rule["id"].startswith("rust.") or rule.get("policyStatus") != "proposed":
        continue
    auth = rule["authority"]
    raw = (ROOT / auth["path"]).read_bytes()
    lines = raw.splitlines(keepends=True)
    start, end = section_range(lines, auth["section"])
    pins[rule["id"]] = {
        "path": auth["path"], "section": auth["section"],
        "startLine": start, "endLine": end, "revision": revision,
        "documentSha256": sha(raw),
        "sectionSha256": sha(b"".join(lines[start - 1:end])),
    }
print(json.dumps(pins, indent=2))
```

## Proposed Rule Pack JSON

The following records are generated against the current integrated doc content. `authority.revision` is the observed `tavall-docs` base commit `44b85f7703e08c58a71ea9342e1a1024f0660efd`; replace it with the landing commit using the helper above. All non-revision authority fields match the files in this change.

<!-- RULES_JSON_START -->
```json
[
  {
    "id": "rust.no-repository-types",
    "title": "Rust production types avoid prohibited *Repository names and repository rename evasions",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-repository-types",
    "scope": "Tavall-owned Rust production source (`src/**`, excluding tests, fixtures, generated output, and third-party/vendor trees)",
    "exceptions": "Externally owned or framework types at an integration boundary when unavoidable inside the owning wrapper; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      110,
      154
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Prohibited Repository and Evasion Names",
      "startLine": 104,
      "endLine": 123,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "6129a282b4660f6a2231e8eec1519ae978a68237250be401a812aba8d9172a45"
    },
    "remediation": "Rename the type/module to the capability it actually owns (Reader, Writer, Handler, Policy, Authority, List, Ledger) and remove repository CRUD wrappers; move durable behavior to the database module or typed file-record owner.",
    "evidence": "Proposed Rust specialization; deterministic ast-grep adapter pending implementation (shadow)."
  },
  {
    "id": "rust.no-unchecked-unwrap",
    "title": "Rust production code avoids unchecked unwrap, expect, panic, todo, and unproved unreachable",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-unchecked-unwrap",
    "scope": "Tavall-owned Rust production source excluding `#[cfg(test)]` modules, tests, fixtures, and generated code",
    "exceptions": "Locally proven invariants with an adjacent `// rust-lint:allow-unwrap: <reason>` comment (fixed-size digest conversion, compile-time literal bounds); `unwrap_or_else(|p| p.into_inner())` poison recovery is not matched by the pattern; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      107,
      110
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Unchecked unwrap, expect, and panic",
      "startLine": 201,
      "endLine": 209,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "cceaf84b6c4271bad8e670ff8dc628c403ba972a90f89ed7e52f6ea2ed6b2128"
    },
    "remediation": "Return a typed Result, use `?`, `ok_or_else`, `let ... else`, checked bounds/try_into, and typed poison errors; reserve panic only for impossible programmer invariants with an adjacent proof comment.",
    "evidence": "Proposed Rust specialization; ast-grep patterns plus Clippy unwrap_used/expect_used/panic/todo/unimplemented baseline pending implementation (shadow)."
  },
  {
    "id": "rust.no-silent-error-swallow",
    "title": "Rust production code does not silently discard fallible security, protocol, durable, or user-visible failures",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-silent-error-swallow",
    "scope": "Tavall-owned Rust production source excluding tests and fixtures",
    "exceptions": "Explicit best-effort cleanup or secondary notification with an adjacent `// Best-effort: <reason>` comment; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      107,
      191
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Silent error swallowing",
      "startLine": 210,
      "endLine": 217,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "d5c0c6997cf3fb37649e93a84d65a31e670aa66e36585ac4350a40ae7a4d437c"
    },
    "remediation": "Propagate a typed error, model an explicit degraded result with owner/reason, or log once at the boundary that decides the outcome; never replace failure with Ok(())/empty/None on required paths.",
    "evidence": "Proposed Rust specialization; ast-grep patterns for `let _ =` fallible expressions, statement `.ok()`, empty Err arms, and duplicate log-then-return pending implementation (shadow)."
  },
  {
    "id": "rust.typed-error-contract",
    "title": "New Rust library contracts expose typed errors instead of Result<T, String> or Option-shaped failures",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "REVIEW",
    "engine": "rust-typed-error-contract",
    "scope": "Public and cross-module Rust library functions and trait methods in production source",
    "exceptions": "CLI/user/protocol translation boundaries where the string is the product output, legacy modules with a migration reason comment, and test/tooling code.",
    "categories": [
      107,
      134
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Typed error contracts",
      "startLine": 193,
      "endLine": 200,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "5afffeaf16aa01831b975243a899ed4258dc5a0354297b5a05b8423dfc3a8c9c"
    },
    "remediation": "Define a domain error enum with Display/Error; map infrastructure errors at the owning boundary and keep `Result<_, String>` only where a human/CLI/protocol message is the contract.",
    "evidence": "Contextual review rule; no deterministic adapter claimed (shadow)."
  },
  {
    "id": "rust.no-unbounded-channel",
    "title": "Rust runtime, network, and per-item paths avoid unbounded queues and unbounded channel APIs",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-unbounded-channel",
    "scope": "Tavall-owned Rust production source excluding tests, fixtures, and explicitly bounded process-lifetime signal sites",
    "exceptions": "Finite control/signal primitives (`oneshot`, `watch`, `Notify`) are not matched; an intentional unbounded queue requires an adjacent `// rust-lint:allow-unbounded: <reason>` and reviewer approval with a bounded producer proof; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      142,
      193
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Unbounded queues and buffers",
      "startLine": 278,
      "endLine": 285,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "30d24f983dfbf1cc029eef92d1f232ef0103782c8506971d0e1546a77fb40b02"
    },
    "remediation": "Use bounded `mpsc::channel(capacity)` with explicit await/backpressure, typed try_send refusal, or stream close policy; track capacity as typed policy when operator-controlled.",
    "evidence": "Proposed Rust specialization; ast-grep patterns for `mpsc::unbounded_channel`, `UnboundedSender`, and std `mpsc::channel` queue fields pending implementation (shadow)."
  },
  {
    "id": "rust.bounded-reader-required",
    "title": "Rust line and stream readers enforce a hard bound while reading before allocating on untrusted input",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-bounded-reader-required",
    "scope": "Tavall-owned Rust production source handling HTTP, WebSocket, JSON-RPC, tunnel, child-process, socket, browser, or foreign-file streams",
    "exceptions": "Small local config/trusted files with an explicit `take(MAX)`/metadata check and adjacent `// Bounded by: <reason>` comment; test fixtures; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      134,
      193
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Unbounded line reads",
      "startLine": 137,
      "endLine": 194,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "259eaedf11dfdf85dc93c9aa7d55f37107078ffbfbacf0df1fc5fe3fac93ec35"
    },
    "remediation": "Use a chunked bounded line reader (fill_buf/consume), read_exact with a validated length header, `take(limit+1)`, or `Limited::new`; reject overflow with a typed FrameError/HTTP status without allocating the oversized payload.",
    "evidence": "Proposed Rust specialization; focused bounded-reader analyzer pending implementation (shadow)."
  },
  {
    "id": "rust.frame-cap-before-allocation",
    "title": "Rust length-prefixed frames validate header lengths against a maximum before allocating or decompressing",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-frame-cap-before-allocation",
    "scope": "Tavall-owned Rust production source parsing length-prefixed frames, HTTP Content-Length bodies, uploads, or compressed payloads",
    "exceptions": "Trusted fixed-size buffers whose length is compile-time/constant and bounded by construction; test fixtures; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      134,
      193
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Header length validation before allocation",
      "startLine": 195,
      "endLine": 214,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "6fd2c4e7d06c3c01996cdd99831964cd5a386d088af8497f99971df765415e94"
    },
    "remediation": "Read a fixed header, validate kind/length/checked header+payload bounds before `vec![0; length]` or `with_capacity`, and cap decompression output to the frame maximum.",
    "evidence": "Proposed Rust specialization; focused analyzer pending implementation (shadow)."
  },
  {
    "id": "rust.oversized-frame-isolates-stream",
    "title": "Oversized or malformed frames isolate the offending stream/peer instead of killing unrelated healthy streams",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "REVIEW",
    "engine": "rust-oversized-frame-isolates-stream",
    "scope": "Rust multiplexers, shared readers, connection pools, and child-process supervisors handling multiple independent streams",
    "exceptions": "Single-peer protocols that cannot resynchronize may close that peer after typed refusal with a logged/audited reason; the exception must be documented and tested.",
    "categories": [
      134,
      193
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Oversized frame isolation",
      "startLine": 215,
      "endLine": 227,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "6ea8b122fded14fd354048e84b3bf0edd42bebc82420dff170cc3927c04b69ff"
    },
    "remediation": "Discard the bounded remainder of the offending frame without allocating it, fail only that stream/peer with a typed error/close code, and add a regression test proving another stream still completes over the same reader/multiplexer.",
    "evidence": "Contextual review rule; deterministic frame-isolation tests required; no deterministic adapter claimed (shadow)."
  },
  {
    "id": "rust.stderr-drained-or-explicit-null",
    "title": "Rust child processes drain piped stderr concurrently or explicitly redirect it to null/inherit",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-stderr-drained-or-explicit-null",
    "scope": "Tavall-owned Rust production source spawning child processes with `std::process::Command` or `tokio::process::Command`",
    "exceptions": "Explicit `Stdio::null()` or foreground `Stdio::inherit()` with a documented reason; tests/tooling scoped helpers; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      134,
      193
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Mandatory stderr draining",
      "startLine": 230,
      "endLine": 266,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "6c00de364f0ca89c5b54b25f405dcc28db31510324a83df7fa9718e2b82d017a"
    },
    "remediation": "Spawn concurrent drain tasks/threads for every piped stdout/stderr stream, retain only a bounded prefix/ring, keep draining after the cap, and kill+wait/reap on cancellation/timeout.",
    "evidence": "Proposed Rust specialization; ast-grep spawn/stdio pattern analysis pending implementation (shadow)."
  },
  {
    "id": "rust.no-shell-command-interpolation",
    "title": "Rust process launches use argv arrays without shell/interpreter interpolation and validate untrusted values",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "CRITICAL",
    "engine": "rust-no-shell-command-interpolation",
    "scope": "Tavall-owned Rust production source invoking child processes, opening URLs/files, or launching provider/browser binaries",
    "exceptions": "Fixed PowerShell literal templates created through the reviewed `powershell_literal` helper with pre-validated values and no variable interpolation inside the script body; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      112,
      134
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Shell-free argument construction",
      "startLine": 267,
      "endLine": 276,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "e275cf23682d16e1dd442ca09e81612c439f5f3ce38daa76ada939593afa3ddc"
    },
    "remediation": "Use `Command::new(program).args([...])`, `launch::quiet_command`, and typed allowlists for URLs/paths/programs; reject `sh -c`/`cmd /C`/interpolated PowerShell; pass explicit env and no secrets in argv.",
    "evidence": "Proposed Rust specialization; ast-grep shell-invocation and interpolated-command patterns pending implementation (shadow)."
  },
  {
    "id": "rust.launch-capability-guard",
    "title": "Capability-gated Rust child process spawns and reuses check the live launch guard immediately before launch",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-launch-capability-guard",
    "scope": "Tavall-owned Rust production source spawning or reusing agent harness, browser, or tool processes gated by capability grants or emergency stop",
    "exceptions": "Test/tooling/bootstrap-only launches with an adjacent `// rust-lint:allow-spawn-guard: <reason>`; non-gated fixed OS helpers such as opening an already-authorized URL are out of scope with a reason comment.",
    "categories": [
      110,
      134
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Live launch capability guards",
      "startLine": 277,
      "endLine": 300,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "28facd449dd056fcab5ec2ed7c87a5e927d31b7c3b06789dee45fa188a526b6b"
    },
    "remediation": "Call `LaunchGuard::check()`/read live grants after constructing the command and immediately before `spawn()` or harness reuse; fail closed with a typed refusal and test that no process starts when denied.",
    "evidence": "Proposed Rust specialization; ast-grep call-order analysis pending implementation (shadow)."
  },
  {
    "id": "rust.no-hardcoded-capacity-ceiling",
    "title": "Rust connection, concurrency, and session ceilings use typed operator policy or a documented protocol/security invariant",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-hardcoded-capacity-ceiling",
    "scope": "Tavall-owned Rust production source defining connection/concurrency/session/browser/stream ceilings or queue capacities",
    "exceptions": "Protocol frame/header constants with an adjacent spec/security comment; bounded temporary anti-DoS limits with a named rationale and linked DOC TODO/issue; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      102,
      193
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Capacity ceilings are operator policy",
      "startLine": 286,
      "endLine": 300,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "f15a73387eb4042ed0ea1daaa778363d5967129071e4a6e4971760ece261a513"
    },
    "remediation": "Move operational capacity into a validated typed policy/config with documented defaults and typed refusal behavior; add `// Capacity policy: <owner/config key>` or `// Protocol limit: <reason>` adjacent to intentional constants.",
    "evidence": "Proposed Rust specialization; ast-grep constant/literal capacity analysis pending implementation (shadow)."
  },
  {
    "id": "rust.no-god-module",
    "title": "Rust production source files stay cohesive and do not exceed 800 non-test lines",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-god-module",
    "scope": "Tavall-owned Rust production `.rs` files under `src/**` and workspace crates; excludes lines inside `#[cfg(test)]` modules and generated files",
    "exceptions": "Generated files and explicitly baselined migration debt; `main.rs`/`mod.rs`/`lib.rs` wiring over the target should split domain implementations; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      107,
      110
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "God modules",
      "startLine": 87,
      "endLine": 93,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "e981cd32e0c0be898c7ae1f66f71f365f184c5cd343536473b62c49a31518014"
    },
    "remediation": "Split by reason to change into cohesive modules with clear ownership; move domain behavior out of entry/router files into typed modules and tests; do not add forwarding wrappers merely to reduce line count.",
    "evidence": "Proposed Rust specialization; file-size analyzer excluding cfg(test) pending implementation (shadow)."
  },
  {
    "id": "rust.no-vague-module-or-role-name",
    "title": "Rust modules and production types avoid generic util/common/misc/helper/manager naming buckets",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-vague-module-or-role-name",
    "scope": "Tavall-owned Rust production source file/module names and struct/trait/enum declarations",
    "exceptions": "Externally owned/framework types whose name cannot change at an integration boundary; existing migration debt baselined; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      109,
      152,
      154
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Vague module and role names",
      "startLine": 94,
      "endLine": 103,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "23e494a64f8ef82b0d230f058e36038505d079aca43be6d21929e3f40e5ad764"
    },
    "remediation": "Name the domain role (Handler, Reader, Writer, Router, Registry, Cache, Policy, Authority, Guard, Codec, Adapter, Provider) and move unrelated methods to their real owners.",
    "evidence": "Proposed Rust specialization; ast-grep path/declaration naming analysis pending implementation (shadow)."
  },
  {
    "id": "rust.no-static-service-locator",
    "title": "Rust production code avoids static or OnceLock service locators, dependency containers, and hidden trait-object registries",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-static-service-locator",
    "scope": "Tavall-owned Rust production source declaring `static`, `OnceLock`, `LazyLock`, or `OnceCell` values that hold dependency graphs, trait objects, or lookup containers",
    "exceptions": "Immutable process facts (build identity, executable path, installation site) and explicitly documented process infrastructure with an adjacent `// Process-wide owner: <reason>` comment; test-isolated singletons may use tests/allow; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      100,
      101,
      152
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Global state and hidden composition",
      "startLine": 179,
      "endLine": 190,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "fd34b299d35b6b479d868ea7c782a32fd6c96dcd38d362c177d408dadd0045ee"
    },
    "remediation": "Construct collaborators in the composition root and pass explicit typed handles/closures; move generation state into the owning runtime struct and inject fakes/clocks instead of global lookup.",
    "evidence": "Proposed Rust specialization; ast-grep static/OnceLock dependency-shape analysis pending implementation (shadow)."
  },
  {
    "id": "rust.no-static-mutable-state",
    "title": "Rust production code avoids static mut and mutable static maps outside an explicit process-owner allowlist",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-static-mutable-state",
    "scope": "Tavall-owned Rust production source declaring `static mut` or `static`/`OnceLock`/`LazyLock` holding mutable collections, mutexes, or config state",
    "exceptions": "`static mut` is prohibited without exception; narrow process-wide infrastructure (instance lock, UI/status cache, atomic heartbeat counters) with an adjacent `// Process-wide owner: <reason>` and test isolation; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      102,
      142,
      190
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Global state and hidden composition",
      "startLine": 179,
      "endLine": 190,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "fd34b299d35b6b479d868ea7c782a32fd6c96dcd38d362c177d408dadd0045ee"
    },
    "remediation": "Move mutable state into the owning runtime/registry/cache struct, clear it on unload, pass `Arc` handles explicitly, and use atomics only for independent flags/counters with documented ordering.",
    "evidence": "Proposed Rust specialization; ast-grep static mutable-state patterns pending implementation (shadow)."
  },
  {
    "id": "rust.no-blocking-in-async",
    "title": "Rust async code avoids blocking filesystem, network, process, sleep, and lock calls on Tokio workers",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-no-blocking-in-async",
    "scope": "Tavall-owned Rust production async functions, spawned tasks, and Tokio worker code",
    "exceptions": "Explicit `spawn_blocking` closures, documented platform/thread adapters outside async workers, and tests/tooling; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      102,
      193
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Blocking work on async workers",
      "startLine": 99,
      "endLine": 132,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "e32eb8761627d09342e27f196d275d67148ff0329ee29be9c41508f15c971234"
    },
    "remediation": "Use `tokio::fs`/`tokio::net`/`tokio::process`/`tokio::time`, `spawn_blocking` with typed join handling, release sync locks before `.await`, and use `tokio::sync::Mutex` only when a guard must cross an await.",
    "evidence": "Proposed Rust specialization; Clippy `await_holding_lock` plus ast-grep blocking-call patterns pending implementation (shadow)."
  },
  {
    "id": "rust.no-detached-untracked-task",
    "title": "Rust spawned tasks are owned/tracked or have an explicit stop signal and task-owner rationale",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "WARNING",
    "engine": "rust-no-detached-untracked-task",
    "scope": "Tavall-owned Rust production source calling `tokio::spawn` or `std::thread::spawn` and discarding the handle",
    "exceptions": "Process-lifetime accept/runtime loops registered with the runtime owner and documented with `// Task owner: <owner/signal>`; test-only helpers; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      193,
      194
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_CONCURRENCY_AND_IO.md",
      "section": "Detached and untracked tasks",
      "startLine": 46,
      "endLine": 98,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "4a3239f83a541f77392008b1c7a142bc2e590dd9db3db71c22b1837fa2dbf0e6",
      "sectionSha256": "48759119774c7f4927b3b8eca1aceea3119769cc7564354895e09617c3b12a7f"
    },
    "remediation": "Store the JoinHandle/AbortHandle in the owning struct or a JoinSet, signal cancellation on shutdown, and await/abort/reap; prefer Weak-owner cleanup loops for background maintenance.",
    "evidence": "Proposed Rust specialization; ast-grep spawn-result-discard patterns pending implementation (shadow)."
  },
  {
    "id": "rust.no-decorative-trait",
    "title": "Rust traits represent meaningful behavioral contracts rather than empty markers or single-use forwarding wrappers",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "REVIEW",
    "engine": "rust-no-decorative-trait",
    "scope": "Tavall-owned Rust production trait declarations and their implementations",
    "exceptions": "Sealed/type-state marker traits with a documented architectural reason, auto traits (`Send`/`Sync`), and external trait implementations at integration boundaries.",
    "categories": [
      109,
      134
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Decorative traits and forwarding wrappers",
      "startLine": 145,
      "endLine": 160,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "26914e434ecc189822497a3f5cf97e12023bd55b4dfe5b045a9d9ef0a6173cc0"
    },
    "remediation": "Use the concrete type when no boundary exists; otherwise define narrow behavioral methods with typed inputs/results and a real substitution/lifecycle consumer; delete forwarding wrapper traits.",
    "evidence": "Contextual review rule; no deterministic adapter claimed (shadow)."
  },
  {
    "id": "rust.log-once-at-boundary",
    "title": "Rust failures are logged once at the decision boundary with fixed context and no secret leakage",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "REVIEW",
    "engine": "rust-log-once-at-boundary",
    "scope": "Tavall-owned Rust production logging calls and error boundaries",
    "exceptions": "Operational trace/debug diagnostics explicitly scoped to development or observability with correlation fields; CLI user output at the entry adapter.",
    "categories": [
      107,
      191
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_PRIMITIVES_MAPPING.md",
      "section": "Logging",
      "startLine": 380,
      "endLine": 419,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "d132be01347e0295955f9ce216d499bed61d70f2afe7b7ca733a802aff744cda",
      "sectionSha256": "5294a5d032e32d3da9bc8e9d97bf66a507f1397806ae2415d3401e22e8af77ff"
    },
    "remediation": "Return typed errors from lower layers and log once where the outcome, fallback, retry, or refusal is decided; clean/truncate/redact untrusted error text and avoid duplicate log-then-return patterns.",
    "evidence": "Contextual review rule; ast-grep duplicate-log heuristic plus review; no blocking adapter claimed (shadow)."
  },
  {
    "id": "rust.no-secret-in-logs-or-errors",
    "title": "Rust logs, error messages, status files, and audit records never expose secrets, tokens, or typed private data",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "CRITICAL",
    "engine": "rust-no-secret-in-logs-or-errors",
    "scope": "Tavall-owned Rust production formatting, logging, error, audit, and status paths",
    "exceptions": "Explicit redacted summaries that preserve length/masked values without secret content; test fixtures containing fake tokens; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      90,
      191,
      208
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Secrets, logs, and errors",
      "startLine": 260,
      "endLine": 265,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "5377612ec1602f88c46eb18db3a0cf241f77504253720affb9605f68d76af0e8"
    },
    "remediation": "Remove secret-bearing interpolations, redact secret-named fields, strip URL queries/fragments, bound/truncate untrusted strings, and zeroize secret material; keep full sensitive values out of logs/errors/status.",
    "evidence": "Proposed Rust specialization; ast-grep secret-interpolation patterns pending implementation (shadow); generic secret rules remain authoritative where they apply."
  },
  {
    "id": "rust.config-json-typed",
    "title": "Rust runtime configuration is JSON-only, typed, validated at the composition root, and free of ambient env reads in domain code",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-config-json-typed",
    "scope": "Tavall-owned Rust production config loading, settings structs, and domain modules reading process environment",
    "exceptions": "Cargo/tooling manifests and build-time env reads in `build.rs` are not runtime config; allowlisted bootstrap/platform env reads with adjacent owner comment; non-Rust repositories return NOT_APPLICABLE.",
    "categories": [
      102,
      134
    ],
    "authority": {
      "path": "docs/quality/rust/RUST_PRIMITIVES_MAPPING.md",
      "section": "Config",
      "startLine": 488,
      "endLine": 492,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "d132be01347e0295955f9ce216d499bed61d70f2afe7b7ca733a802aff744cda",
      "sectionSha256": "65f1a498d09e142c8c97e9ac7ec6b6833cf7b4a4102ec5a7f645f789be57deca"
    },
    "remediation": "Parse JSON with serde into typed structs/enums, validate required/ranged fields with field-specific errors, load once at the composition root, pass immutable values, and use explicit allowlisted overrides only at bootstrap.",
    "evidence": "Proposed Rust specialization; ast-grep YAML/env/Value-config patterns pending implementation (shadow)."
  },
  {
    "id": "rust.unsafe-requires-safety-comment",
    "title": "Rust unsafe blocks stay inside platform/FFI boundaries and carry an adjacent SAFETY proof; static mut is prohibited",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "ERROR",
    "engine": "rust-unsafe-requires-safety-comment",
    "scope": "Tavall-owned Rust production source containing `unsafe` blocks, `unsafe fn`, or `static mut`",
    "exceptions": "Reviewed platform/FFI/native-binding modules may use `unsafe` with an immediate `// SAFETY:` proof; test-only unsafe is excluded when unnecessary.",
    "categories": [
      102,
      134
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Unsafe code and FFI",
      "startLine": 266,
      "endLine": 275,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "a998ab87ec50be4e5a62cd9c48365d7f1f93c20c9604ba3364888a1b30b03c53"
    },
    "remediation": "Remove unsafe where safe abstractions exist; isolate unavoidable FFI in a safe wrapper with validated inputs and a `// SAFETY:` comment directly above each unsafe block; never use `static mut`.",
    "evidence": "Proposed Rust specialization; ast-grep unsafe/static-mut patterns pending implementation (shadow)."
  },
  {
    "id": "rust.test-in-memory-boundary",
    "title": "Rust protocol and framing tests use deterministic in-memory pipes and fakes rather than real external processes or network",
    "owner": "Tavall Architecture",
    "policyStatus": "proposed",
    "lifecycle": "shadow",
    "severity": "WARNING",
    "engine": "rust-test-in-memory-boundary",
    "scope": "Rust test modules under `src/**` and `tests/**` exercising protocol, framing, transport, or subprocess supervision logic",
    "exceptions": "Tests whose subject is real socket/TLS/HTTP library behavior, OS adapters, packaging, or environment-gated e2e flows; the real boundary must be documented in the test.",
    "categories": [
      113
    ],
    "authority": {
      "path": "docs/quality/RUST_CODE_ARCHITECTURE.md",
      "section": "Test boundaries and fakes",
      "startLine": 330,
      "endLine": 340,
      "revision": "44b85f7703e08c58a71ea9342e1a1024f0660efd",
      "documentSha256": "1c876b759a68c3f4cb75a8721528c867ab697077f1cc2cde5a69a6f888fc5282",
      "sectionSha256": "95bb7dc290b2f08d397c99b5aeb7bb2eee2898e3407763ca6174758d59e496e0"
    },
    "remediation": "Inject `tokio::io::duplex` or an `AsyncRead + AsyncWrite` generic stream and typed fakes for external boundaries; reserve loopback sockets/test helper processes for the boundary actually being verified.",
    "evidence": "Contextual review rule; no deterministic adapter claimed (shadow)."
  }
]
```
<!-- RULES_JSON_END -->

## Review Checklist

- [ ] Production behavior tests live beside their module; public API flows have `tests/` integration coverage when a library surface exists.
- [ ] Feature-gated code is compiled and tested with the feature enabled and disabled (guest/full variants).
- [ ] Test names describe behavior; every behavior test observes a result, side effect, or cleanup requirement.
- [ ] Tests isolate temp directories/config/process state; environment mutations are serialized; no real home directory or fixed ports are used.
- [ ] No fixed sleeps for synchronization; operations use bounded waits/timeouts; clocks and platform facts are injected where practical.
- [ ] Protocol/transport/framing tests use in-memory duplex pipes and typed fakes; real loopback/external processes only when that boundary is the subject.
- [ ] Fake external boundaries record calls, return typed failures, and assert cleanup (waiters, tasks, children, streams, temp files).
- [ ] No third-party CLI or real agent harness is invoked in a unit test; e2e checks are environment-gated and reported separately.
- [ ] The Rust change ran L0/L1/L2 commands appropriate to it, with feature matrix, and the report names exact commands and skips.
- [ ] Clippy/compiler lint policy is workspace-configured; suppressions are scoped and reasoned.
- [ ] Proposed Rust lint rules were applied/considered; new mechanical suppressions carry a reason and debt is tracked.
- [ ] Rule-pack merges keep IDs unique, update reciprocal inventory category links, keep proposed rules shadow until adapted, and re-pin authority revision/digests after landing.

## DOC TODO:

- [ ] Add `rust-toolchain.toml`, workspace lint configuration, and CI wiring for `cargo fmt --check`, `cargo clippy -D warnings`, and the feature-matrix `cargo test` commands in `tavall-rs`/Tavall Rust repositories as they are adopted.
- [ ] Create `tests/` integration coverage and a library root for reusable `tavall-link-client` behavior currently inside `main.rs`; keep colocated unit tests for private mechanics.
- [ ] Implement the proposed Rust lint checkers (see the engine column; `scripts/ci/tavall_lint/rules_rust.py`), positive/negative fixtures, and `lint_shadow.py` engine registration; shadow-run before any `binding-ready` promotion.
- [ ] Merge the proposed rule records into `tavall-lint-rules.json`, add reciprocal inventory category links, and refresh authority pins at the landing commit.
- [ ] Add a test helper binary/fixture for deterministic stderr-overflow, timeout, kill, and wait/reap supervision tests; keep it out of default production artifacts.
- [ ] Audit existing `tavall-link-client` tests for real-time/fixed-sleep/timing dependencies and replace with channel/barrier or injected-clock synchronization where flaky potential exists.
- [ ] Add `tests/integration` feature-matrix CI evidence for guest builds (`--no-default-features`) and combined feature sets once CI wiring exists.
- [ ] Reconcile rule severity/categories with the first shadow report and the linked inventory before activating any blocking rule.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/rust/RUST_TESTING_AND_LINT.md` | 2026-12-29 6:30 AM PST | Rust testing/lint chapter and proposed rule pack integrated; `tavall-link-client` tests inspected at `c50547c531c89fa279d592a298e3408825c74054`. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-29 | Shared quality policy is GitHub-owned in this pass; no Notion twin requested. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-29 6:30 AM PST | GitHub | `CREATED` | `TavallStudios/tavall-docs/docs/quality/rust/RUST_TESTING_AND_LINT.md` | — | Rust architecture design task; rule-pack schema read from `docs/quality/tavall-lint-rules.json` and `scripts/ci/lint_shadow.py` at `44b85f7703e08c58a71ea9342e1a1024f0660efd`. | Defines Rust test layout, deterministic in-memory pipes/fakes, cargo verification gates, and proposed Rust Tavall Lint rules. |

</details>
