# Tavall AI Prompt-Cache Maintenance

## Purpose

Keep warm prompt caches alive across T3 sessions only when a native refresh
is provably cheaper than rebuilding the prefix on the next real turn. No
second scheduler, no inference-only monitor, no refresh sessions, no
interrupted agents.

## Ownership

- Gate: `agents/tavall-orchestrator/tools/prompt-cache/prompt_cache.py`
  (canonical installed plugin; schema `tavall.prompt-cache/1`).
- Monitor: `monitor.py` in the same directory, run every minute by the
  host timer `tavall-prompt-cache-monitor`. It reads the T3 state database
  read-only and the T3 usage-model-rates document. It performs no model
  inference and no network calls beyond an optional webhook wake-up.
- Execution: the T3 scheduled task "Prompt-cache maintenance (10m)" steers
  idle Failed or ongoing threads only, after confirming the thread is not
  settled. The Tavall policy hook surfaces `REFRESH_WITH_WORK` at prompt
  submit.
- State: `~/.local/state/tavall/prompt-cache/` (`latest.json` summary,
  `decisions.ndjson` spool appended only on decision-signature change).
- Sibling gates: budget pacing (#198) supplies subscription-pressure
  verdicts; worker monitoring (#199) owns check-in bounds. This gate owns
  cache economics only.

## Scope (owner 2026-12-21)

- Only **Failed** or **ongoing** (active-run: `preparing`, `queued`,
  `starting`, `running`, `waiting`) threads are observed.
- Settled threads (`settledOverride="settled"` or `settledAt` set) are
  skipped entirely. Steering a settled thread un-settles and brings it back,
  so maintenance never touches them.
- Completed, idle, interrupted, cancelled and rolled-back threads are not
  eligible (`SKIP_NOT_ELIGIBLE`).

## Provider semantics (encoded; prices always discovered)

- Anthropic: `cache_control` ephemeral tiers — 5-minute default, 1-hour
  extended. Every read refreshes the timer without a new write premium.
  Writes bill 1.25x (5m) / 2x (1h) input; reads bill 0.1x. Exact expiry is
  used whenever the harness reports it (T3 `promptCacheExpiresAt`).
- OpenAI: automatic prefix caching at 1024+ tokens. In-memory retention of
  minutes (up to 1h) without extended retention; up to 24h on
  extended-retention models; GPT-5.6+ credits at least 30 minutes, reads
  0.1x, explicit writes 1.25x (30m) / 2.5x (12h).
- Gemini: implicit caching is provider-managed (4096+ token prefixes on
  current models, no TTL control, no storage fee, 90-95% read discount).
  Explicit `cachedContents` caches carry a TTL and storage billing per
  token-hour for the whole TTL; extension therefore almost never beats a
  harness turn and is API-only (no T3 thread action).
- Other providers: discovered from the rate table alone. A model with a
  cache-read price below its input price gets generic turn-refresh
  economics; missing rates or TTL degrade to `NO_CACHE`.

## Decision contract

- `REFRESH_WITH_WORK`: meaningful pending reasoning/verification/planning
  exists and expected saving beats refresh cost by the safety factor.
- `REFRESH_CHEAPEST`: minimal native warm turn on the owning idle thread
  (a cache read refreshes the TTL on every provider above).
- `REFRESH_EXTEND_TTL`: Gemini explicit cache extension passes the gate;
  executed via API only, never by a harness turn.
- `LET_EXPIRE`: rebuild is cheaper, reuse is unlikely, storage exceeds
  savings, the cache is warm or already expired, or evidence is cold.
- `NO_CACHE`: unsupported provider, unknown rates, unknown TTL, or prefix
  below the provider minimum.
- `SKIP_RUNNING`: thread is active or ongoing. Maintenance never interrupts.
- `SKIP_SETTLED`: thread is settled. Maintenance never touches or brings
  back a settled thread.
- `SKIP_NOT_ELIGIBLE`: thread is not Failed or ongoing (completed, idle,
  interrupted, cancelled or rolled back).
- `SKIP_SUBSCRIPTION_PRESSURE`: budget pacing forbids spending the window
  (subscription/quota auth only).

Expected saving = P(reuse within one TTL) x prefix tokens x
(input price - cache-read price). Refresh cost for a warm turn = prefix x
cache-read price + estimated output. Refresh requires expected saving at
least the safety factor (default 2x) times refresh cost, plus a minimum
net saving. Reuse probability derives from local turn cadence and pending
work only — the monitor performs no inference.

## Lint rules for agents (enforced)

- Never look at, warm, steer or bring back a settled thread; settled threads
  stay settled (`SKIP_SETTLED`).
- Only Failed or ongoing (active-run) threads are eligible; completed, idle,
  interrupted, cancelled and rolled-back threads are `SKIP_NOT_ELIGIBLE`.
- Never interrupt a running thread to warm a cache.
- Never create a session/thread to refresh a cache; refreshes happen on
  the owning thread only.
- Refresh only on a fresh gate decision in `latest.json`; never invent
  warm turns, never poll for expiry.
- Prefer meaningful pending work over a minimal warm turn.
- Under subscription window pressure, stop maintenance entirely; the
  pacing gate outranks cache savings.
- Unknown rates/TTL or tiny prefixes mean `LET_EXPIRE`/`NO_CACHE`, not a
  guess.

Enforcement: `.tavallci/test_prompt_contract.py`
(`PromptCacheContractTest`), prompt-cache unit tests in
`.tavallci/validate.py`, and the canonical summary in `INSTRUCTIONS.md`
("Canonical provider-aware prompt-cache maintenance").

## Savings measurement

The spool records per-decision expected net saving priced from the same
rate document T3 uses for usage telemetry. Net realized saving for a
thread = (cache-read tokens on subsequent turns x price delta) minus
refresh-turn cost, both observable in T3 turn `tokenUsage`
(`cachedInputTokens`) after the fact. The scheduled executor reports the
gate estimate per actioned thread; stale estimates are corrected by the
next monitor run, never silently carried forward.
