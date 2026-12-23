# Registry Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall Registry
> **Canonical Java implementation:** [`tavall-registry`](https://github.com/TavallStudios/tavall-registry)
> **Applies to:** Runtime keyed identity such as definitions, providers, strategies, active objects, and sessions

## Contract

A Registry owns one runtime keyed identity for one runtime generation. It provides typed registration, lookup, presence checks, snapshots, and lifecycle cleanup. It is not a general-purpose mutable map and it is not a service locator.

Use a Registry when a runtime needs to own **active keyed objects** whose identity and lifecycle belong to that generation. Use Tavall DI for collaborator wiring, a Cache for derived or expiring values, and a Database or Filesystem for durable state.

## Invariants

- **One owner per identity.** One Registry owns a given runtime keyed identity. Consumers do not introduce competing maps or forwarding services.
- **Scoped lifetime.** The runtime that creates the Registry clears it on unload before removing it from the dependency graph.
- **Typed keys and values.** Keys and values have explicit domain types; raw map views are not consumer API.
- **First registration wins by default.** `createRegistry` publishes only when the key is absent. Replacement requires an explicit domain operation and a tested rule.
- **Snapshot reads.** Callers receive unmodifiable snapshots or domain read models, not live mutable map views.
- **Null safety.** Null keys and null values are rejected; absence is represented explicitly.
- **Thread ownership is explicit.** Concurrent map behavior does not make stored values thread-safe or replace the owning runtime's thread contract.
- **Secondary indexes are optional.** Add an indexed registry only when a distinct maintained lookup is required.

## Banned Anti-Patterns

- Static or global maps that survive runtime unload.
- Competing maps for the same runtime identity.
- Exposing the live backing map to consumers.
- Using a Registry as a service locator for dependency injection.
- Silent replacement of an existing key during first-wins registration.
- Storing durable state in a Registry without a persistence owner.
- Treating a Registry as a Cache with TTL or eviction semantics.
- Clearing a Registry while other owners can still mutate or read it.

## Java Reference Usage

A domain Registry subclasses `AbstractRegistry` through Tavall DI. The runtime creates, fills, and clears it; consumers receive it as a managed collaborator and use named getters.

```java
@DelegatesTo
public final class AdminDashboardModuleRegistry
        extends AbstractRegistry<String, AdminDashboardModule> {

    public void register(AdminDashboardModule module) {
        createRegistry(module.moduleKey(), module);
    }

    public Optional<AdminDashboardModule> module(String moduleKey) {
        return Optional.ofNullable(moduleKey == null ? null : getRegistryData(moduleKey));
    }

    public List<AdminDashboardModule> modules() {
        return getRegistryDataAsList();
    }
}
```

```java
@DelegatesTo
public final class AdminDashboardHandler
        implements IAdminDashboardHandler,
        DependencyAccess<ITavallOrganizationDataHandler, AdminDashboardModuleRegistry> {

    private AdminDashboardModuleRegistry getAdminDashboardModuleRegistry() {
        return getInstance().adminDashboardModuleRegistry();
    }
}
```

See [Tavall Registry Access Styles](https://github.com/TavallStudios/tavall-registry/blob/main/docs/REGISTRY_ACCESS_STYLES.md) and [Registries, Caches, and Persistence](../code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md).

## Non-Java Reference Usage

### TypeScript

Wrap the keyed state in a typed Registry object that returns snapshots and exposes a scoped `dispose()`.

```ts
class AdminDashboardModuleRegistry {
  private readonly modules = new Map<string, AdminDashboardModule>();

  register(module: AdminDashboardModule): void {
    if (!module.moduleKey || !module) {
      throw new Error("Registry key and value are required.");
    }
    if (this.modules.has(module.moduleKey)) {
      throw new Error(`Registry key already exists: ${module.moduleKey}`);
    }
    this.modules.set(module.moduleKey, module);
  }

  get(moduleKey: string): AdminDashboardModule | undefined {
    return this.modules.get(moduleKey);
  }

  list(): readonly AdminDashboardModule[] {
    return [...this.modules.values()];
  }

  dispose(): void {
    this.modules.clear();
  }
}
```

The runtime owns one instance per generation and calls `dispose()` on unload. Consumers receive the typed Registry, not the `Map`.

### Python

Use a typed wrapper with explicit ownership and a `clear()` called by the runtime teardown.

```python
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class Registry(Generic[K, V]):
    def __init__(self) -> None:
        self._items: dict[K, V] = {}

    def register(self, key: K, value: V) -> None:
        if key is None or value is None:
            raise ValueError("Registry key and value are required.")
        if key in self._items:
            raise KeyError(f"Registry key already exists: {key!r}")
        self._items[key] = value

    def get(self, key: K) -> V | None:
        return self._items.get(key)

    def values(self) -> tuple[V, ...]:
        return tuple(self._items.values())

    def clear(self) -> None:
        self._items.clear()
```

## Cross-Language Checklist

- Registry is owned by one runtime generation.
- Keys and values are typed.
- Reads return snapshots or typed domain results.
- First-wins registration is explicit; replacement is deliberate.
- Unload clears the Registry before releasing the owner.
- No global or cross-generation Registry survives unload.

## Related Documents

- [Registries, Caches, and Persistence](../code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md)
- [Application-Owned Mutable Maps](../code-architecture/APPLICATION_OWNED_MUTABLE_MAPS.md)
- [Cache](CACHE.md)
- [Storage and Database](STORAGE_AND_DB.md)
- [Reloadable Lifecycle](RELOADABLE_LIFECYCLE.md)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file 6a482bb3-3bcd-4c5f-aca0-0f7077180ef6` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/REGISTRY.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/REGISTRY.md` | — | SSOT standardization pass. | Added language-agnostic Registry contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file 6a482bb3-3bcd-4c5f-aca0-0f7077180ef6` | `TavallStudios/tavall-docs/docs/quality/primitives/REGISTRY.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
