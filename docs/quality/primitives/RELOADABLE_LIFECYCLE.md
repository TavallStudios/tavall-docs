# Reloadable Lifecycle Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall module separation and generation lifecycle rules
> **Canonical Java implementation:** Module lifecycle runtime and [`tavall-registry`](https://github.com/TavallStudios/tavall-registry)
> **Applies to:** Reloadable modules, `*-system`, `*-runtime`, and `*-frontend` boundaries, and generation-managed runtimes

## Contract

A reloadable module has an explicit generation lifecycle. The host JVM or process stays alive while a module generation is loaded, activated, reloaded, and retired. Every generation owns its own object graph, classloader or module boundary, resources, subscriptions, and cleanup callbacks.

The lifecycle states are:

- **Load:** construct a new isolated generation, validate its manifest and artifact digest, and build its scoped composition graph.
- **Activate:** expose the generation's contracts and begin serving traffic or events.
- **Reload:** build the replacement generation, verify readiness, switch traffic, and retire the old generation without restarting the host.
- **Deploy:** activate a verified artifact generation under rollout control and record its exact digest.
- **Rollback:** restore the last known good (LKG) generation by digest when verification fails.

## Invariants

- **No host restart.** Load, reload, and deploy execute inside the running host process.
- **Generation isolation.** Reloadable code runs in a `CLASSLOADER_ISOLATED` generation classloader or the language-native equivalent.
- **Scoped graphs.** Each generation owns a scoped TIDI or equivalent dependency graph. It never reuses the prior generation's mutable graph.
- **Explicit module boundaries.** `*-system`, `*-runtime`, and `*-frontend` are separate ownership boundaries. A `core` module is not a dumping ground.
- **Clean switch.** Traffic, registrations, and subscriptions switch to the new generation only after readiness passes.
- **Exact identity.** Every deployed generation is identified by an exact artifact digest, not a mutable branch or floating tag.
- **Deterministic teardown.** Retiring a generation closes resources, removes listeners and subscriptions, disposes the scoped graph, and releases classloaders.
- **LKG rollback.** A failed activation or post-deploy check restores the recorded last known good generation and reports the failure.
- **Plan before rollout.** Rollout uses the canonical planning and rollout tooling (`release.py --plan` and `roll-module.sh` in Java runtimes) with recorded digests.

## Banned Anti-Patterns

- Restarting the host process to apply a module reload.
- Sharing mutable singletons or static caches across generations.
- Retaining references to a retired generation's objects, threads, classloaders, or event subscriptions.
- Mixing system, runtime, and frontend responsibilities in one `core` module.
- Deploying an unverified artifact or a digest that differs from the CI artifact.
- Switching traffic before the replacement generation is ready.
- Silently discarding rollback state or leaving a failed generation partially active.
- Using global registries that survive generation unload without an explicit owner.

## Java Reference Usage

The canonical Java runtime uses isolated generation classloaders, a scoped TIDI graph per generation, and module lifecycle handlers. The composition owner creates the generation, activates it, and disposes the old generation after a successful switch.

```java
@DelegatesTo
public final class ModuleGenerationController
        implements IModuleGenerationController, DependencyAccess<IModuleLifecycleHandler> {

    private IModuleLifecycleHandler getLifecycleHandler() {
        return getInstance().moduleLifecycleHandler();
    }

    public void reload(ModuleReloadRequest request) {
        IModuleLifecycleHandler lifecycle = getLifecycleHandler();
        GenerationHandle replacement = lifecycle.load(request.artifactDigest());
        lifecycle.activate(replacement);
        lifecycle.retire(request.previousGenerationId());
    }
}
```

Operational rollout and verification use `release.py --plan` for the exact artifact digest plan and `roll-module.sh` for the host-side rollout. The runtime records the active digest and the last known good digest before switching.

The default Java work loop starts from a copy of the best existing build and reloads changed modules into it. That rule is owned by the Tavall Software Factory rules (`workflow-tavall-software-factory`, `rules/ci-deploy-testing.md`, "Start from the best existing build, then reload", owner 2026-12-26) and is not restated here.

See [Module Separation](../code-architecture/MODULE_SEPARATION.md) and [Tavall Registry](https://github.com/TavallStudios/tavall-registry).

## Non-Java Reference Usage

### TypeScript

Use a generation object that owns its module instances and disposers. Dynamic import or module loading creates the replacement; activation swaps the exported contract only after readiness.

```ts
interface ModuleGeneration {
  readonly digest: string;
  start(): Promise<void>;
  stop(): Promise<void>;
}

interface ModuleHandle {
  readonly generation: ModuleGeneration;
  readonly contract: ModuleContract;
}

async function reloadModule(
  current: ModuleHandle,
  nextDigest: string,
  loadGeneration: (digest: string) => Promise<ModuleHandle>,
): Promise<ModuleHandle> {
  const replacement = await loadGeneration(nextDigest);
  await replacement.generation.start();
  try {
    await current.generation.stop();
  } catch (error) {
    await replacement.generation.stop();
    throw error;
  }
  return replacement;
}
```

The host retains the LKG digest and handle. It never mutates the current generation in place or shares module-local state through a global singleton.

### Python

Use an explicit generation object with `start()` and `stop()`, and keep the active generation behind a single owner.

```python
from dataclasses import dataclass
from typing import Protocol


class Generation(Protocol):
    digest: str
    def start(self) -> None: ...
    def stop(self) -> None: ...


@dataclass
class ActiveGeneration:
    generation: Generation
    contract: object


def activate_replacement(
    current: ActiveGeneration,
    replacement: ActiveGeneration,
) -> ActiveGeneration:
    replacement.generation.start()
    try:
        current.generation.stop()
    except Exception:
        replacement.generation.stop()
        raise
    return replacement
```

## Cross-Language Checklist

- Host stays alive through load, reload, and deploy.
- Each generation has an isolated classloader or module boundary.
- Each generation owns its dependency graph and disposers.
- Traffic switches only after readiness.
- Deployed identity is an exact artifact digest.
- Rollback restores the recorded LKG generation.
- Retired generations release subscriptions, threads, and resources.

## Related Documents

- [Module Separation](../code-architecture/MODULE_SEPARATION.md)
- [Module Types](../MODULE_TYPES.md)
- [Composition and DI](COMPOSITION_AND_DI.md)
- [Registry](REGISTRY.md)
- [EventBus](EVENT_BUS.md)
- [CI/CD](../CI_CD.md)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file bf77f80b-9c1e-4ab3-ab28-f540c591b6a7` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/RELOADABLE_LIFECYCLE.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/RELOADABLE_LIFECYCLE.md` | — | SSOT standardization pass. | Added language-agnostic reloadable lifecycle contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file bf77f80b-9c1e-4ab3-ab28-f540c591b6a7` | `TavallStudios/tavall-docs/docs/quality/primitives/RELOADABLE_LIFECYCLE.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
