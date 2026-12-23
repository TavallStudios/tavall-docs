# Cache Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall Cache
> **Canonical Java implementation:** [`tavall-cache`](https://github.com/TavallStudios/tavall-cache)
> **Applies to:** Derived, expiring, or expensive-to-recompute state in memory, disk, Redis, MongoDB, PostgreSQL, and Qdrant adapters

## Contract

A Cache owns derived or expiring state behind an explicit cache contract. It is never the authority for correctness-critical durable state. The owning service decides what may be cached, how entries are keyed, when they expire or are invalidated, and what a cache miss means.

Tavall Cache separates:

- **Base contracts:** keys, values, metadata, cache maps, and statistics.
- **Semantic routing:** semantic entries, tags, tier selection, routing policy, and adapter/codec contracts.
- **Storage adapters:** memory, disk, Redis, MongoDB, PostgreSQL, and Qdrant implementations.

## Invariants

- **Not the source of truth.** Durable state lives in Tavall Database or Tavall Filesystem. A cache can be cleared at any time without losing authoritative state.
- **Explicit key identity.** Keys include the domain, type, and version needed to prevent collisions and stale reads.
- **Explicit lifetime.** Every cache entry has a defined TTL, eviction rule, or invalidation owner.
- **Bounded resources.** Memory and tier usage are bounded by policy; unbounded maps are not caches.
- **Owned invalidation.** The service that owns the write decides when to invalidate or refresh dependent cache entries.
- **Observable behavior.** Hits, misses, evictions, and failures are measurable through cache statistics.
- **Adapter isolation.** Storage-specific clients stay behind adapter boundaries; consumers depend on the cache contract.
- **Failure is a miss or typed error.** A cache failure never silently corrupts authoritative state.

## Banned Anti-Patterns

- Using a cache as durable storage or as the only copy of business data.
- Static or global caches that survive module unload.
- Unbounded maps with no TTL, eviction, or owner.
- Caching without an invalidation path.
- Returning stale data as authoritative after a failed invalidation.
- Coupling domain code to Redis, Mongo, PostgreSQL, or Qdrant client types.
- Cache keys without domain or version separation.
- Treating a Registry as a cache or a cache as a Registry.

## Java Reference Usage

Consumers resolve the cache contract through Tavall DI and keep cache policy in the owning service or handler. The service checks the cache, falls back to the authoritative store, and populates the cache with an explicit TTL and invalidation rule.

```java
@DelegatesTo
public final class AccountProfileService
        implements IAccountProfileService, DependencyAccess<ICache, IAccountStore> {

    private ICache getCache() {
        return getInstance().cache();
    }

    private IAccountStore getAccountStore() {
        return getInstance().accountStore();
    }

    public AccountProfile profile(AccountId accountId) {
        CacheKey key = CacheKey.of("account-profile", "v1", accountId.value());
        Optional<AccountProfile> cached = getCache().get(key, AccountProfile.class);
        if (cached.isPresent()) {
            return cached.get();
        }
        AccountProfile profile = getAccountStore().requireProfile(accountId);
        getCache().put(key, profile, CachePolicy.expiring(Duration.ofMinutes(5)));
        return profile;
    }
}
```

The exact cache interfaces and adapter configuration belong to [`tavall-cache`](https://github.com/TavallStudios/tavall-cache). See [Registries, Caches, and Persistence](../code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md) for the durable-state classification rule.

## Non-Java Reference Usage

### TypeScript

Keep cache access behind a typed interface with explicit TTL and an owning service that falls back to the authoritative store.

```ts
interface Cache {
  get<T>(key: string): Promise<T | undefined>;
  set<T>(key: string, value: T, ttlSeconds: number): Promise<void>;
  delete(key: string): Promise<void>;
}

class AccountProfileService {
  constructor(
    private readonly cache: Cache,
    private readonly store: AccountStore,
  ) {}

  async profile(accountId: string): Promise<AccountProfile> {
    const key = `account-profile:v1:${accountId}`;
    const cached = await this.cache.get<AccountProfile>(key);
    if (cached !== undefined) {
      return cached;
    }
    const profile = await this.store.requireProfile(accountId);
    await this.cache.set(key, profile, 300);
    return profile;
  }

  async updateProfile(accountId: string, profile: AccountProfile): Promise<void> {
    await this.store.saveProfile(accountId, profile);
    await this.cache.delete(`account-profile:v1:${accountId}`);
  }
}
```

The composition root owns the `Cache` adapter and its lifetime. Domain handlers never import a Redis or database client directly.

### Python

Use an explicit cache protocol with TTL and an owning service that invalidates after writes.

```python
from typing import Protocol, TypeVar

T = TypeVar("T")


class Cache(Protocol):
    def get(self, key: str, value_type: type[T]) -> T | None: ...
    def set(self, key: str, value: object, ttl_seconds: int) -> None: ...
    def delete(self, key: str) -> None: ...


class AccountProfileService:
    def __init__(self, cache: Cache, store: "AccountStore") -> None:
        self._cache = cache
        self._store = store

    def profile(self, account_id: str) -> "AccountProfile":
        key = f"account-profile:v1:{account_id}"
        cached = self._cache.get(key, AccountProfile)
        if cached is not None:
            return cached
        profile = self._store.require_profile(account_id)
        self._cache.set(key, profile, ttl_seconds=300)
        return profile

    def update_profile(self, account_id: str, profile: "AccountProfile") -> None:
        self._store.save_profile(account_id, profile)
        self._cache.delete(f"account-profile:v1:{account_id}")
```

## Cross-Language Checklist

- Cache is derived state, never the authority.
- Keys include domain, type, and version.
- TTL or eviction is explicit and bounded.
- The write owner invalidates or refreshes dependent entries.
- Storage clients stay behind adapters.
- Unload clears or disposes owned cache resources.
- Metrics expose hits, misses, evictions, and failures.

## Related Documents

- [Registries, Caches, and Persistence](../code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md)
- [Storage and Database](STORAGE_AND_DB.md)
- [Registry](REGISTRY.md)
- [Tavall Cache](https://github.com/TavallStudios/tavall-cache)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file 29bebe7a-6c29-4a74-a760-3884c650578e` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/CACHE.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/CACHE.md` | — | SSOT standardization pass. | Added language-agnostic Cache contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file 29bebe7a-6c29-4a74-a760-3884c650578e` | `TavallStudios/tavall-docs/docs/quality/primitives/CACHE.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
