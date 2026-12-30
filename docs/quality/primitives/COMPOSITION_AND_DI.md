# Composition and Dependency Injection Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall DI (TIDI)
> **Canonical Java implementation:** [`tavall-di`](https://github.com/TavallStudios/tavall-di)
> **Applies to:** Managed object graphs, services, handlers, adapters, and composition roots in every Tavall target

## Contract

A composition root owns object construction, dependency wiring, lifecycle ownership, and replacement. Consumers declare what they need through typed contracts and receive managed collaborators through named accessors. Consumers never construct the managed graph and never act as their own service locator.

The primitive has four parts:

- **Contract:** an interface-first boundary (`I*` in Java) or the language-native equivalent with an explicit consumer-facing type.
- **Registration:** a composition root registers concrete implementations against contract tokens.
- **Access:** a consumer requests a collaborator by a typed, named accessor.
- **Lifecycle ownership:** the composition root creates, replaces, and disposes the instance; consumers do not own it.

## Invariants

- **One graph per runtime generation.** A module or reloadable runtime owns one scoped graph. Do not create a second container or hidden instance cache.
- **Composition root owns construction.** Only bootstrap, composition, and framework infrastructure construct managed objects.
- **Interface-first consumers.** A consumer depends on the smallest meaningful contract, not a concrete implementation.
- **Typed access.** Dependencies resolve through generated or authored typed accessors, not string keys or untyped maps.
- **Stable identity.** Multiple contract tokens may resolve to the same managed instance; replacement swaps the metadata-owned instance consistently.
- **Deterministic disposal.** The lifecycle owner disposes or replaces every managed instance when its generation unloads.
- **Stateless handlers.** Request and event handlers keep no mutable per-request state in fields; mutable state belongs to an explicitly owned service, registry, or repository.
- **No direct infrastructure leakage.** Ordinary consumers never receive the dependency container or mutation APIs.

## Banned Anti-Patterns

- Inline `new` for a managed component inside a consumer.
- Static global service locator or ambient dependency lookup.
- Direct container or dependency-map access from ordinary consumers.
- Constructor injection in Java TIDI code.
- Hidden mutable service fields that change dependency identity at runtime.
- A second container, duplicate instance cache, or manually rebuilt dependency graph.
- String-keyed dependency lookup when a typed accessor exists.
- Wiring business logic into the composition root instead of a typed handler or service.

## Java Reference Usage

The canonical Java shape uses `@DelegatesTo`, `DependencyAccess<...>`, and a named getter. The composition root registers the implementation; the consumer declares the contract and calls the typed accessor.

```java
@DelegatesTo
public final class AccountLinkHandler
        implements IAccountLinkHandler, DependencyAccess<IAccountStore, IClock> {

    private IAccountStore getAccountStore() {
        return getInstance().accountStore();
    }

    private IClock getClock() {
        return getInstance().clock();
    }

    public AccountLinkResult link(AccountLinkRequest request) {
        IAccountStore store = getAccountStore();
        return store.link(request, getClock().now());
    }
}
```

Bootstrap and DI infrastructure use `IDependencyMap` and metadata registration only at the composition boundary. See [Tavall DI Access Styles](https://github.com/TavallStudios/tavall-di/blob/main/docs/DI_ACCESS_STYLES.md) and [Tavall DI System](https://github.com/TavallStudios/tavall-di/blob/main/docs/TAVALL_DI_SYSTEM_FINAL.md).

## Non-Java Reference Usage

### TypeScript

Use a single composition module that constructs implementations and exposes a typed accessor object. Consumers receive that typed object; they do not import the container or construct collaborators.

```ts
interface Clock {
  now(): string;
}

interface AccountStore {
  link(request: AccountLinkRequest, now: string): Promise<AccountLinkResult>;
}

interface AccountDependencies {
  accountStore: AccountStore;
  clock: Clock;
}

function createAccountDependencies(): AccountDependencies {
  const clock: Clock = { now: () => new Date().toISOString() };
  const accountStore: AccountStore = new PostgresAccountStore(clock);
  return { accountStore, clock };
}

class AccountLinkHandler {
  constructor(private readonly dependencies: AccountDependencies) {}

  async link(request: AccountLinkRequest): Promise<AccountLinkResult> {
    return this.dependencies.accountStore.link(
      request,
      this.dependencies.clock.now(),
    );
  }
}
```

The composition root calls `createAccountDependencies()` once per runtime generation. The handler never imports `PostgresAccountStore` or a global container.

### Python

Use an explicit dependency bundle or typed accessor passed from the application entry point.

```python
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class AccountStore(Protocol):
    def link(self, request: "AccountLinkRequest", now: datetime) -> "AccountLinkResult": ...


@dataclass(frozen=True)
class AccountDependencies:
    account_store: AccountStore
    clock: Clock


class AccountLinkHandler:
    def __init__(self, dependencies: AccountDependencies) -> None:
        self._dependencies = dependencies

    def link(self, request: "AccountLinkRequest") -> "AccountLinkResult":
        return self._dependencies.account_store.link(
            request,
            self._dependencies.clock.now(),
        )


def create_account_dependencies() -> AccountDependencies:
    clock: Clock = SystemClock()
    return AccountDependencies(account_store=PostgresAccountStore(clock), clock=clock)
```

## Cross-Language Checklist

- One composition root per runtime generation.
- Contracts are explicit and consumer-facing.
- Accessors are typed and named.
- Consumers own no managed construction.
- Disposal follows generation unload.
- Handlers remain stateless.

## Related Documents

- [Dependency Injection and Orchestration](../code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md)
- [Module Separation](../code-architecture/MODULE_SEPARATION.md)
- [Reloadable Lifecycle](RELOADABLE_LIFECYCLE.md)
- [Interfaces and Abstractions](../code-architecture/INTERFACES_AND_ABSTRACTIONS.md)
- [Handlers](../code-architecture/HANDLERS.md)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file 887a9e61-44e4-4144-8757-b58c3649f990` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/COMPOSITION_AND_DI.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/COMPOSITION_AND_DI.md` | — | SSOT standardization pass. | Added language-agnostic composition and DI contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file 887a9e61-44e4-4144-8757-b58c3649f990` | `TavallStudios/tavall-docs/docs/quality/primitives/COMPOSITION_AND_DI.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
