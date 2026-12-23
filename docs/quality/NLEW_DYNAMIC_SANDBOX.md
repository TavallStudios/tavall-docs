# NLEW Multi-Level Dynamic Sandbox

> **Status:** Active (owner direction 2026-12-23)
> **Authority:** Binding specialization of [NLEW and Service Ownership](NLEW_AND_SERVICE_OWNERSHIP.md) and [Third-Party Tool Boundaries](code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md)
> **Applies to:** third-party/cleanroom execution, untrusted-input isolation, sandbox provider attachment and dynamic execution placement

## Canonical rule

Tavall NLEW is the **Multi-Level Dynamic Sandbox** architecture: Nodes provide placement and capabilities, Lanes carry optional coordination/source/policy, Environments hold the dynamic sandbox ownership/context boundary, Workspaces bound materialization, and Executors run authorized work. Relationships are explicit and typed; they are not an implicit parent-child ladder.

Third-party and cleanroom execution must compose an NLEW sandbox plan and run inside an attached sandbox provider. A raw host execution, an unattached third-party sandbox, or a kernel-only cleanroom requirement is not the default when an attached non-kernel provider is available.

## Reuse, not per-command sandboxes

The old sandbox wording was retired because it created a new sandbox/Executor over and over again for each command. The Multi-Level Dynamic Sandbox must be used the right way: one durable NLEW Environment/Workspace/Executor layer per attached provider is reused across operations, with only the operation id and evidence scoped per invocation. Never create a new NLEW sandbox, Environment or Executor per command, artifact or retry.

## Third-party sandbox attachments

Third-party sandbox providers attach to NLEW through the canonical registry owned by `TavallStudios/tavall-security` (`thirdparty/sandboxes.json`). Every attached provider declares:

- provider name and kind;
- upstream source and third-party classification;
- attached status, priority and whether it requires a kernel;
- isolation boundary and network policy;
- supported execution modes (cleanroom, command, browser, VM);
- availability prerequisites.

Attached providers include bubblewrap, Docker, Firecracker, KubeVirt, gVisor, cloud-browser and stagehand. The NLEW planner selects the highest-priority available attached provider; when no provider is available it fails closed. Kernel/Firecracker remains an attached option, not a prerequisite for all execution.

## Ownership boundary

- `tavall-nlew` owns reusable NLEW identities, records, policies, relationships and fenced transitions. It owns no runtime or isolation enforcement.
- `tavall-cloud` owns Executors, providers, placement and runtime enforcement.
- `tavall-security` owns the sandbox provider registry, NLEW sandbox planner, cleanroom verification orchestration and attached-provider selection.
- `tavall-cleanroom` remains the isolated analysis runtime and signed-verdict authority; it is invoked inside the selected NLEW provider.
- Durable shared Executors remain the default for ordinary agent/CI work, and retired sandbox-era Linux accounts/grants are not reintroduced. The Multi-Level Dynamic Sandbox architecture is an NLEW composition for untrusted/third-party containment, not a revival of retired host sandbox accounts.

## Enforcement

- Lint `nlew.dynamic-sandbox-required` requires NLEW dynamic sandbox plans and attached-provider use for cleanroom/security/third-party execution tooling.
- Lint `nlew.third-party-sandbox-attachments` validates the attached provider registry and requires at least one attached non-kernel provider.
- The Tavall Cleanroom workflow routes analysis through NLEW sandbox selection and records the NLEW plan/provider in verification evidence.
- `tavall-security` provides `sandboxes validate`, `sandboxes list`, `cleanroom verify-ssot --sandbox-provider` and real cleanroom execution inside bubblewrap/Docker providers.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/NLEW_DYNAMIC_SANDBOX.md` | 2026-12-23 | PR to `main`. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-23 | Policy document; no 1:1 twin required. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `TavallStudios/tavall-docs/docs/quality/NLEW_DYNAMIC_SANDBOX.md` | — | PR to `main`. | Owner direction: NLEW is Tavall's Multi-Level Dynamic Sandbox architecture; attach third-party sandboxes and enforce with lint/workflows. |

</details>
