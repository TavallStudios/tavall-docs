# NEEL Multi-Level Dynamic Containers

> **Status:** Active (owner direction 2026-12-23)
> **Authority:** Binding specialization of [NLEW and Service Ownership](NLEW_AND_SERVICE_OWNERSHIP.md) and [Third-Party Tool Boundaries](code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md)
> **Applies to:** NEEL layers, third-party/cleanroom execution, untrusted-input isolation, isolation-tool attachment and dynamic execution placement

## Canonical rule

Tavall NEEL (formerly NLEW; **Nodes, Environments, Executors, Lanes**) is the **Multi-Level Dynamic Containers** architecture. Each layer is capable of hosting a different layer of sandboxed VM, KVM microVM, JVM or process isolation depending on the layer. Workspaces remain the physical materialization location beside worktree locations so remote workspaces stay 1:1 and existing worktree work is unaffected; Workspaces are not a separate NEEL isolation layer.

The old sandbox wording was retired because it created a new sandbox/Executor over and over again for each command. Use Multi-Level Dynamic Containers the right way: one durable NEEL Environment/Executor layer per attached isolation tool is reused across operations, with only the operation id and evidence scoped per invocation. Never create a new NEEL container, Environment or Executor per command, artifact or retry.

## Any isolation tool at each layer

Any third-party isolation tool or Tavall custom/edited isolation tool can attach at any NEEL layer (Node, Environment, Executor, Lane) through the canonical registry owned by `TavallStudios/tavall-security` (`thirdparty/sandboxes.json`). No isolation tool is limited or pre-excluded. Each attached tool declares:

- tool/provider name, kind and upstream source;
- attached layers and priority per layer;
- whether it is Tavall custom/edited or third-party;
- kernel/VM/JVM/process prerequisites;
- isolation boundary and network policy;
- supported execution modes and availability prerequisites.

Attached tools include bubblewrap, Docker, Firecracker, KubeVirt, gVisor, cloud-browser, stagehand and any later custom or third-party isolation tool. The agent choosing execution selects the best NEEL layer composition and the best available isolation tool for each layer. The planner fails closed only when no attached tool is available for the required layer.

## Ownership boundary

- `tavall-nlew` owns reusable NEEL identities, records, policies, relationships and fenced transitions; it owns no runtime or isolation enforcement.
- `tavall-cloud` owns Executors, providers, placement and runtime enforcement.
- `tavall-security` owns the isolation-tool registry, NEEL Multi-Level Dynamic Containers planner, cleanroom verification orchestration and per-layer tool selection.
- `tavall-cleanroom` remains the isolated analysis runtime and signed-verdict authority; it is invoked inside the selected NEEL isolation layer.
- Durable shared Executors remain the default for ordinary agent/CI work, and retired sandbox-era Linux accounts/grants are not reintroduced. Multi-Level Dynamic Containers is a NEEL composition for untrusted/third-party containment, not a revival of retired host sandbox accounts.

## Enforcement

- Lint `neel.dynamic-containers-required` requires NEEL Multi-Level Dynamic Containers plans and attached isolation-tool use for cleanroom/security/third-party execution tooling.
- Lint `neel.isolation-tool-attachments` validates the attached isolation-tool registry and requires at least one attached non-kernel tool.
- The Tavall Cleanroom workflow routes analysis through NEEL isolation-tool selection and records the NEEL plan/provider in verification evidence.
- `tavall-security` provides `sandboxes validate`, `sandboxes list`, `cleanroom verify-ssot --sandbox-provider` and real cleanroom execution inside attached providers such as bubblewrap or Docker.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/NEEL_DYNAMIC_CONTAINERS.md` | 2026-12-23 | PR to `main`. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-23 | Policy document; no 1:1 twin required. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `TavallStudios/tavall-docs/docs/quality/NEEL_DYNAMIC_CONTAINERS.md` | `NLEW_DYNAMIC_SANDBOX.md` | PR to `main`. | Owner direction: NEEL Multi-Level Dynamic Containers; any third-party or Tavall isolation tool at any layer; durable reused layers. |

</details>
