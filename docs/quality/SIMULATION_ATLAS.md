# Tavall Simulation Atlas Standard

**Owner:** Tavall Engineering / AI Factory Operations
**Effective:** 2026-12-07
**Visual Atlas Artifact:** `docs/quality/TAVALL_SIMULATION_ATLAS.html`
**Machine Registry:** `docs/quality/simulation-atlas-registry.json`
**Lint Rule ID:** `simulation.atlas-registry-contract`

## Purpose

Every Tavall simulation harness that models revenue, GPU or compute capacity, per-user consumption, load balancing, storage lifecycle, or platform economics must be registered in the org-wide **Tavall Simulation Atlas** so operators, dashboards, and autonomous CI/CD can audit what every simulator proves, what assumptions it holds, and where its exact code authority lives.

## Canonical Requirements

1. **Single Org-Wide Simulation Atlas Registry:** All authoritative simulation harnesses across Tavall repositories are indexed in `docs/quality/simulation-atlas-registry.json` and rendered into the self-contained visual HTML document `docs/quality/TAVALL_SIMULATION_ATLAS.html` (attached to Notion per the HTML Documentation and Unified Atlas Policy).
2. **Exact Source Authority:** Every simulation entry in `simulation-atlas-registry.json` must declare:
   - `id`: stable lowercase kebab-case identifier;
   - `name`: human-readable simulation title;
   - `repository`: owning GitHub repository (`TavallStudios/<repo>`);
   - `entryPath`: exact repository-relative path to the simulation engine;
   - `testPath`: exact repository-relative path to the automated verification suite;
   - `domain`: one of `inference-economics`, `elastic-load-balancing`, `chat-hosting-storage`, `commerce-settlement`, `cloud-delivery`, `security-transport`;
   - `tracksPerUserConsumption`: boolean indicating whether the simulator tracks single-user multi-stream / multi-request true run cost;
   - `reasoningBudgetDefaultTokens`: default context-aware reasoning/thinking token budget when the simulator models LLM/agentic turns (must be `>= 4096` for code/agentic workloads, or `0` for non-LLM infrastructure simulators);
   - `supportsProfitableSpeedForcing`: boolean indicating whether the simulator models forcing higher `tok/s` vs extra replica provisioning when a user's workload does not saturate selected speed;
   - `zeroCashSafe`: boolean confirming the simulation executes CPU-only without spending paid external GPU/cloud funds;
   - `authorityDoc`: canonical authority document path.
3. **Zero-Cash Local Reproducibility:** Every registered simulation must run deterministically on CPU with `$0` external hardware spend (`zeroCashSafe: true`). Paid hardware benchmarks are separate verified receipts, never hidden inside CI simulations.
4. **Per-User True Run Cost & Profitable Speed Forcing:** Inference and AI Chat simulators must expose single-user per-workload consumption (`streams`, `requests`, `true_run_cost_usd`, `net_margin_pct`), raised default reasoning budgets (`>= 4096` for coding/agentic work), and forced profitable `tok/s` floor evaluation so live tuning in the system or dashboard acts on real run economics.
5. **Deterministic Lint Enforcement:** Tavall Lint rule `simulation.atlas-registry-contract` validates `docs/quality/simulation-atlas-registry.json`, verifies required fields and invariants, checks that `docs/quality/TAVALL_SIMULATION_ATLAS.html` renders every registered simulation ID, and ensures the authority document `docs/quality/SIMULATION_ATLAS.md` stays pinned to its exact SHA-256 revision.
