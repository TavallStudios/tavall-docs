# Storage and Database Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall Database and Tavall Filesystem
> **Canonical Java implementations:** [`tavall-database`](https://github.com/TavallStudios/tavall-database) and [`tavall-filesystem`](https://github.com/TavallStudios/tavall-filesystem)
> **Applies to:** Durable structured state, immutable artifact bytes, and persistence boundaries

## Contract

Tavall separates durable storage into two explicit owners:

- **Tavall Database** owns durable structured state, entity discovery, entity-manager lifecycle, transactions, and named queries.
- **Tavall Filesystem** owns immutable, digest-bound bytes, SHA-256 manifests, path containment, atomic writes and renames, and verified publication.
- **`tavall-storage` is retired.** GitHub redirects the old name to `tavall-filesystem`. Do not create new code or documentation under a `tavall-storage` identity.

Application code models entities and calls the installed persistence contract. It never owns an `EntityManager`, JDBC connection, transaction callback, or `*Repository` layer. For files, callers publish immutable bytes through the filesystem contract and keep version selection and durable pointers in the owning authority.

## Invariants

- **One durable owner per concern.** Structured state belongs to Tavall Database; immutable bytes belong to Tavall Filesystem.
- **Infrastructure owns transactions.** Application code uses the installed atomic operation or entity-store operation; it does not open or commit transactions itself.
- **Named queries over ad-hoc query construction.** Durable read and bulk-mutation paths use declared named queries.
- **Entity-owned mapping.** Entities own table mapping, named queries, and conversion to and from domain values.
- **Digest-bound files.** Published bytes carry an exact SHA-256 manifest and verified byte length.
- **Path containment.** Filesystem paths reject traversal, absolute escapes, reserved names, and symlink escapes.
- **Atomic physical changes.** Writes, renames, pointer replacement, and generation publication use atomic primitives under the owning lock.
- **Explicit failure.** Unavailable storage fails with a typed error or explicit fallback; it never silently returns partial durable state.
- **No secret or config storage.** Configuration belongs to Config; secrets are referenced, not embedded in persisted records.

## Banned Anti-Patterns

- Application-owned `EntityManager`, JDBC connection, or transaction callback.
- A `*Repository` layer that wraps the entity store without owning a distinct domain policy.
- Ad-hoc query strings where a named query is required.
- Local JSON files, ad-hoc serializers, or duplicate connection providers used as durable storage.
- Storing mutable or unverified bytes as an immutable filesystem artifact.
- Accepting caller-supplied paths without containment checks.
- Using a Cache or Registry as durable storage.
- Reintroducing `tavall-storage` as a new repository or module name.

## Java Reference Usage

Application code reaches durable structured state through `IPostgresDatabase.entities()` (`IPostgresEntityStore`). A managed DataHandler resolves the database through Tavall DI and uses mapped entities and named queries.

```java
@DelegatesTo(ITavallOrganizationDataHandler.class)
public final class TavallOrganizationDataHandler
        implements ITavallOrganizationDataHandler, DependencyAccess<IPostgresDatabase> {

    @Override
    public List<TavallOrganizationMembership> findMemberships(UUID accountId) {
        return requireOpenDatabase().entities().findNamed(
                        TavallOrganizationMembershipEntity.class,
                        TavallOrganizationMembershipEntity.FIND_BY_ACCOUNT,
                        Map.of("accountId", accountId.toString()),
                        0
                ).stream()
                .map(TavallOrganizationMembershipEntity::toDomain)
                .toList();
    }

    private IPostgresDatabase requireOpenDatabase() {
        IPostgresDatabase database = getPostgresDatabase();
        if (!database.entities().isOpen()) {
            throw new IllegalStateException("Organization storage is unavailable.");
        }
        return database;
    }
}
```

Multi-entity writes use `executeAtomic(operation)` with the typed operation context. See [Tavall Database Entity Access Styles](https://github.com/TavallStudios/tavall-database/blob/main/docs/ENTITY_ACCESS_STYLES.md) and [Entity Persistence](../code-architecture/ENTITY_PERSISTENCE.md).

For immutable files, the owning system composes the `tavall-filesystem` SYSTEM with its ZFS or NFS feature through Tavall DI. The filesystem verifies exact bytes and returns a digest-bound result; the consumer records the selected version or pointer in its durable authority.

## Non-Java Reference Usage

### TypeScript

Expose a typed entity store and a typed immutable-file publisher from the composition root. Domain code calls those contracts and never constructs a database client or filesystem path directly.

```ts
interface OrganizationEntityStore {
  isOpen(): boolean;
  findMemberships(accountId: string): Promise<OrganizationMembership[]>;
  saveMembership(membership: OrganizationMembership): Promise<void>;
}

interface ImmutableFileStore {
  publish(bytes: Uint8Array, manifest: FileManifest): Promise<PublishedFile>;
  readVerified(digest: string): Promise<Uint8Array>;
}

class OrganizationService {
  constructor(private readonly store: OrganizationEntityStore) {}

  async memberships(accountId: string): Promise<OrganizationMembership[]> {
    if (!this.store.isOpen()) {
      throw new Error("Organization storage is unavailable.");
    }
    return this.store.findMemberships(accountId);
  }
}
```

`OrganizationEntityStore` is implemented by the database adapter and `ImmutableFileStore` by the filesystem adapter. The composition root owns their lifetimes; domain code receives only the contracts.

### Python

Use explicit protocols for structured storage and verified immutable files.

```python
from typing import Protocol


class OrganizationEntityStore(Protocol):
    def is_open(self) -> bool: ...
    def find_memberships(self, account_id: str) -> list["OrganizationMembership"]: ...
    def save_membership(self, membership: "OrganizationMembership") -> None: ...


class ImmutableFileStore(Protocol):
    def publish(self, content: bytes, manifest: "FileManifest") -> "PublishedFile": ...
    def read_verified(self, digest: str) -> bytes: ...


class OrganizationService:
    def __init__(self, store: OrganizationEntityStore) -> None:
        self._store = store

    def memberships(self, account_id: str) -> list["OrganizationMembership"]:
        if not self._store.is_open():
            raise RuntimeError("Organization storage is unavailable.")
        return self._store.find_memberships(account_id)
```

## Cross-Language Checklist

- Structured state uses the database primitive; immutable bytes use the filesystem primitive.
- Application code owns no transaction, connection, or entity-manager object.
- Queries are declared and typed.
- Files are digest-bound and path-contained.
- Failures are explicit and typed.
- No new work uses the retired `tavall-storage` identity.

## Related Documents

- [Entity Persistence](../code-architecture/ENTITY_PERSISTENCE.md)
- [Database and Persistence Separation Design](../DATABASE_AND_PERSISTENCE_SEPARATION_DESIGN.md)
- [Registries, Caches, and Persistence](../code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md)
- [Cache](CACHE.md)
- [Tavall Database](https://github.com/TavallStudios/tavall-database)
- [Tavall Filesystem](https://github.com/TavallStudios/tavall-filesystem)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file 6588f9c5-f467-45e0-90cb-c255f75ed15e` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/STORAGE_AND_DB.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/STORAGE_AND_DB.md` | — | SSOT standardization pass. | Added language-agnostic storage contract and `tavall-storage` resolution. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file 6588f9c5-f467-45e0-90cb-c255f75ed15e` | `TavallStudios/tavall-docs/docs/quality/primitives/STORAGE_AND_DB.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
