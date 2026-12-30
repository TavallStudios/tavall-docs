# EventBus Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall EventBus
> **Canonical Java implementation:** [`tavall-eventbus`](https://github.com/TavallStudios/tavall-eventbus)
> **Applies to:** Typed in-process event registration, ordering, dispatch, middleware, and lifecycle-scoped subscriptions

## Contract

An EventBus owns typed event registration, subscription ordering, and dispatch inside one runtime. Event definitions declare payload type, domain, capability, and dispatch settings. Subscriptions bind a handler to an event definition with an owner and priority. The router owns dispatch and lifecycle cleanup.

Tavall EventBus exposes:

- **Typed event definitions:** `TavallEvent<E>` owns payload type and immutable settings.
- **Router:** `IEventRouter` registers handlers and dispatches synchronously (`dispatch`) or asynchronously (`dispatchAsync`).
- **Subscription handle:** `EventSubscription<E>` reports priority, owner, active state, and supports `unsubscribe()`.
- **Owner cleanup:** `unregisterAll(owner)` removes subscriptions and observers when a module or service unloads.
- **Observability:** observers, envelope replay by trace or scope, and subscription counts.
- **Middleware:** ordered cross-cutting hooks around dispatch; domain behavior stays in handlers.

## Invariants

- **Typed payloads.** Every event has an explicit payload class and definition; untyped string topics are not the primary contract.
- **Owner-scoped subscriptions.** Every long-lived subscription has an owner so module reload or service unload can call `unregisterAll(owner)`.
- **Explicit sync or async.** Dispatch mode is declared by the event settings or the caller; handlers do not assume an implicit thread.
- **Deterministic ordering.** Handler priority and middleware order are explicit and stable for a dispatch.
- **Error isolation.** One failing handler does not silently corrupt the router; failures are reported to the dispatch boundary or observer.
- **No unbounded queues.** Async dispatch uses a bounded executor policy owned by the runtime.
- **Immutable payload contract.** Event payloads are plain data and are not mutated concurrently by handlers.
- **Middleware is cross-cutting only.** Middleware handles observability, authorization, or context; business rules live in typed handlers.
- **Replay is observable state.** Replay envelopes are recorded for trace and scope inspection; they are not a durable message broker.

## Banned Anti-Patterns

- Domain-specific listener maps or ad-hoc event dispatchers that reimplement the EventBus.
- Static global buses shared across runtime generations.
- Subscriptions without an owner that survive module unload.
- Unbounded async queues or fire-and-forget tasks with no failure surface.
- Swallowing handler exceptions silently.
- Business logic inside middleware.
- Mutable shared payload objects mutated by multiple handlers.
- Using the event bus as a durable message queue or audit log.
- Lowercase or ambiguous event names when a typed definition exists.

## Java Reference Usage

Define a typed event and subscribe with an owner so unload can remove it. Use `fire` for the event's configured dispatch mode or `fireAsync` for explicit asynchronous dispatch.

```java
@DelegatesTo
public final class PlayerJoinEvent extends TavallEvent<PlayerJoinPayload> {

    public PlayerJoinEvent(IEventRouter router) {
        super(PlayerJoinPayload.class, EventSettings.builder()
                .domain(EventDomain.PLAYER)
                .cancellable(true)
                .build(), router);
    }
}
```

```java
@DelegatesTo
public final class PlayerJoinHandler
        implements IPlayerJoinHandler, DependencyAccess<PlayerJoinEvent> {

    private PlayerJoinEvent getPlayerJoinEvent() {
        return getInstance().playerJoinEvent();
    }

    public EventSubscription<PlayerJoinPayload> subscribe(Object owner) {
        return getPlayerJoinEvent().subscribe(owner, EventPriority.NORMAL, this::handle);
    }

    private void handle(PlayerJoinPayload payload) {
        // Handle the typed event.
    }
}
```

The owning runtime calls `IEventRouter.unregisterAll(owner)` during module reload or unload. Observers and middleware are registered through the router, not through static global state.

See [`tavall-eventbus`](https://github.com/TavallStudios/tavall-eventbus) and [Reloadable Lifecycle](RELOADABLE_LIFECYCLE.md).

## Non-Java Reference Usage

### TypeScript

Use a typed event map, owner-scoped subscriptions, and explicit synchronous or asynchronous dispatch.

```ts
type EventMap = {
  "player.join": PlayerJoinPayload;
  "account.linked": AccountLinkedPayload;
};

type Handler<K extends keyof EventMap> = (payload: EventMap[K]) => void | Promise<void>;

class EventRouter<Events extends Record<string, unknown>> {
  private readonly subscriptions = new Map<keyof Events, Set<{ owner: object; handler: Handler<never> }>>();

  subscribe<K extends keyof Events>(event: K, owner: object, handler: Handler<Events[K]>): () => void {
    const set = this.subscriptions.get(event) ?? new Set();
    const entry = { owner, handler: handler as Handler<never> };
    set.add(entry);
    this.subscriptions.set(event, set);
    return () => set.delete(entry);
  }

  async dispatch<K extends keyof Events>(event: K, payload: Events[K]): Promise<void> {
    for (const entry of [...(this.subscriptions.get(event) ?? [])]) {
      await entry.handler(payload as never);
    }
  }

  unregisterAll(owner: object): void {
    for (const set of this.subscriptions.values()) {
      for (const entry of [...set]) {
        if (entry.owner === owner) {
          set.delete(entry);
        }
      }
    }
  }
}
```

The runtime owns one router per generation and calls `unregisterAll(owner)` on unload. Domain code does not create module-local listener maps.

### Python

Use typed event definitions and an owner-scoped router with explicit cleanup.

```python
from dataclasses import dataclass
from typing import Callable, Generic, TypeVar

P = TypeVar("P")


@dataclass(frozen=True)
class EventDefinition(Generic[P]):
    name: str
    payload_type: type[P]


class EventRouter:
    def __init__(self) -> None:
        self._subscriptions: dict[str, list[tuple[object, Callable[[object], None]]]] = {}

    def subscribe(self, event: EventDefinition[P], owner: object, handler: Callable[[P], None]) -> None:
        self._subscriptions.setdefault(event.name, []).append((owner, handler))  # type: ignore[arg-type]

    def dispatch(self, event: EventDefinition[P], payload: P) -> None:
        for _, handler in tuple(self._subscriptions.get(event.name, ())):
            handler(payload)

    def unregister_all(self, owner: object) -> None:
        for name, entries in self._subscriptions.items():
            self._subscriptions[name] = [entry for entry in entries if entry[0] is not owner]
```

## Cross-Language Checklist

- Events are typed and owned by definitions.
- Subscriptions are owner-scoped and removed on unload.
- Sync versus async dispatch is explicit.
- Ordering is deterministic and declared.
- Handler failures are isolated and reported.
- Async queues are bounded.
- Middleware is cross-cutting; domain rules stay in handlers.

## Related Documents

- [Reloadable Lifecycle](RELOADABLE_LIFECYCLE.md)
- [Registry](REGISTRY.md)
- [Composition and DI](COMPOSITION_AND_DI.md)
- [Tavall EventBus](https://github.com/TavallStudios/tavall-eventbus)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file ef832c6c-743b-49bf-a880-73f2e3ed5f18` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/EVENT_BUS.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/EVENT_BUS.md` | — | SSOT standardization pass. | Added language-agnostic EventBus contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file ef832c6c-743b-49bf-a880-73f2e3ed5f18` | `TavallStudios/tavall-docs/docs/quality/primitives/EVENT_BUS.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
