# Direct-to-Live Self-Deploy E2E

> **Status:** Active audit contract  
> **Authority:** [CI_CD.md](CI_CD.md), [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) §11–§12, [GIT_WORKFLOW.md](GIT_WORKFLOW.md)  
> **Surface:** `https://ai.tavall.org` and the public Tavall Web surface modules

## 1. Test account

- The **default test account** is the owner Account (`881a7e95-0d45-4dcb-96de-738c071196a0`) with its connected machines, read-only.
- Credential reference: `/srv/dev-storage/application-data/tavall-ai/owner-test-account/credential.env` (mode `0600`, never printed).
- Do not create ephemeral test accounts. Use the SYSTEM verification account only as a recorded fallback when the owner account is unavailable.
- Authed browser contexts are never traced and never persist storage state. A post-run secret scan of every artifact must report zero hits.
- The owner test session is an **operator-created developer elevation**, not a public Account sign-in. It is created by inserting a short-lived `tavall_account_web_session` row with a random bearer token hash, a clear `device_label`, and a 7-day expiry. It requires production host and database operator access; no web endpoint creates arbitrary sessions. It must never be exposed in a transcript, screenshot, command line, or log, and it is revoked by deleting the row and credential file. Treat it as privileged developer access outside the normal Account MFA flow.

## 2. Three-tier loop

1. **Leaf frontend swap.** Change one leaf module (or hosted asset) through the canonical release path and verify the live asset changes without a backend restart.
2. **Mid-stream backend swap.** Change a backend runtime while a chat stream is active; verify shadow-load, atomic generation cutover, cursor/stream resume, and clean generation `N` release across consecutive reloads.
3. **Anti-brick fault injection.** Push a deliberately broken startup/render artifact; verify the probe catches it, the previous generation keeps serving, and the rollback is reported.

Every iteration runs k6 load concurrently with the deploy/reload and captures desktop/mobile screenshots plus continuous WebM video. Inspect every photo and video before scoring.

## 3. Required telemetry

One typed record per candidate/generation, correlated by `repository + sourceSha + artifactDigest + generation`:

`commit` → `runner_start` → `gradle_done` → `merged` → `manifest_broadcast` → `node_staged` → `node_swapped` → `health_verified`

Target p95 budgets for leaf modules: CI verify ≤ 30s, merge/promote ≤ 10s, mesh distribution ≤ 5s, live cutover ≤ 3s, total ≤ 50s.

## 4. Current verified path and gaps (2026-12-23)

- **Verified:** checked-in `tavall-web/scripts/deploy/roll-module.sh` on the active production slot stages a changed surface module beside the running generation, swaps the route table atomically, drains, and closes the previous generation without restarting the backend. A changed `tavall-web-surface-cloud` artifact cut over live in ~1s; k6 against `cloud.tavall.org` reported 0 failed requests and p95 ~170ms. A deliberately broken module was refused in ~1s and the previous generation kept serving with 0 k6 failures.
- **Missing:** the hosted `tavall-web-ai-chat` client is not a `tavall-web` surface module; it is served by `ChatHostedWebHandler` from a pinned dist directory and a hosted swap still needs `roll-slot.sh --hosted` plus a backend restart.
- **Missing:** no 5–10s post-swap module health probe and no sub-second `N-1` pointer-flip auto-revert in the Web surface host. A failed start is refused before commit (anti-brick), which is not the same as health-gated auto-revert.
- **Bug:** `GET https://ai.tavall.org/health` returns 200 anonymously but 404 with a signed-in Account cookie because the Chat root handler intercepts the path before `HealthController`.
- **Bug:** the hosted client emits a CSP console error for `https://static.cloudflareinsights.com/beacon.min.js/...` on live pages.
- **UIX:** owner-account live replay shows `local-inference` popover scroll timeouts, model-picker check drift, mobile header/composer truncation, a 4xx fetch on home, and an initial stale/blank frame before the current hosted client renders.

## 5. Measured run (2026-12-23)

- Live surface-module swap (`tavall-web-surface-cloud` on the active production slot): artifact staged and route table swapped in ~2s; Playwright observed the visible text change at `18:14:43.346Z`; zero console/page errors; before/after screenshots and WebM recorded.
- k6 while swapping `cloud.tavall.org`: 892 requests, 0 failed, p95 171.14ms, p99 464.45ms.
- k6 during broken-artifact fault injection: 695 requests, 0 failed; the broken artifact was refused in ~1s and generation N-1 stayed live.
- k6 against `ai.tavall.org`: 184 requests, 0 failed, p95 156.68ms, p99 254.88ms (public `/health` without cookie; signed-in `/health` still returns 404).
- Owner-account live replay (`ai.tavall.org`, desktop/mobile/wide): 27 page states, 0 overflow, 0 overlap, 3 console errors, 3 HTTP 4xx, 18 screenshots, 3 WebM videos; UIX deductions: mobile header/composer truncation, local-inference popover timeout, model-picker check drift, CSP beacon console error, 404 `/api/orchestration/shell`, and an initial stale/blank frame in video.
