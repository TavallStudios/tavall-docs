# Tavall Primitive Specifications

> **Status:** Active index
> **Authority:** Shared, language-agnostic primitive contracts for Tavall-owned systems
> **Applies to:** Java 25 production code and non-Java Tavall targets that consume the same platform contracts

These specifications describe **what each primitive guarantees** without binding the contract to one language. Canonical Java implementations remain the reference implementations; non-Java targets must preserve the same contracts, invariants, and failure behavior.

## Canonical Repository Map

| Primitive | Canonical repository | Notes |
| --- | --- | --- |
| Composition / DI | [`tavall-di`](https://github.com/TavallStudios/tavall-di) | TIDI, `DependencyAccess`, `@DelegatesTo`, typed getters |
| Reloadable lifecycle | [`tavall-registry`](https://github.com/TavallStudios/tavall-registry) + runtime modules | Module lifecycle and generation ownership |
| Registry | [`tavall-registry`](https://github.com/TavallStudios/tavall-registry) | Keyed runtime identity for one generation |
| Cache | [`tavall-cache`](https://github.com/TavallStudios/tavall-cache) | Shared cache contracts, semantic routing, tier adapters |
| Storage / database | [`tavall-database`](https://github.com/TavallStudios/tavall-database) and [`tavall-filesystem`](https://github.com/TavallStudios/tavall-filesystem) | Durable structured state and immutable verified bytes |
| CLI | [`tavall-cli`](https://github.com/TavallStudios/tavall-cli) | `tavall` executable, command framework, adapters |
| Logging | [`tavall-logging`](https://github.com/TavallStudios/tavall-logging) | `Log` and `LogText` boundary logging |
| EventBus | [`tavall-eventbus`](https://github.com/TavallStudios/tavall-eventbus) | Listener registration, event domains, middleware |
| Config | Pending canonical module | Contract defined here; JSON-only typed configuration |

### Canonical Repository Resolutions

- **`tavall-storage`:** retired name. GitHub redirects the repository to [`tavall-filesystem`](https://github.com/TavallStudios/tavall-filesystem). `tavall-filesystem` owns immutable bytes and integrity; `tavall-database` owns durable structured state; `tavall-cache` owns derived or expiring state. Do not add new work under a `tavall-storage` identity.
- **`tavall-NLEWs`:** obsolete empty mirror. [`tavall-nlew`](https://github.com/TavallStudios/tavall-nlew) is the canonical NLEW/NEEL library. New code and documentation link to `tavall-nlew`.

## Specifications

1. [Composition and Dependency Injection](COMPOSITION_AND_DI.md)
2. [Reloadable Lifecycle](RELOADABLE_LIFECYCLE.md)
3. [Registry](REGISTRY.md)
4. [Cache](CACHE.md)
5. [Storage and Database](STORAGE_AND_DB.md)
6. [CLI](CLI.md)
7. [Logging](LOGGING.md)
8. [EventBus](EVENT_BUS.md)
9. [Config](CONFIG.md)

## Cross-Language Rule

A primitive specification is a contract, not a library recommendation. A non-Java implementation may choose language-native syntax and packaging, but it must keep the same ownership boundary, lifecycle scope, validation rules, and banned anti-patterns. When a language cannot express a Java mechanism directly, map the invariant to the closest native mechanism and document the mapping.

## Related Documents

- [Code Architecture](../CODE_ARCHITECTURE.md)
- [Module Separation](../code-architecture/MODULE_SEPARATION.md)
- [Registries, Caches, and Persistence](../code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md)
- [Entity Persistence](../code-architecture/ENTITY_PERSISTENCE.md)
- [Dependency Injection and Orchestration](../code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md)
- [CLI Architecture](../CLI_ARCHITECTURE.md)
- [DOCUMENT_ROUTING.yml](../DOCUMENT_ROUTING.yml)

## DOC TODO:

- [ ] Link the Config specification to the canonical implementation once that module is created.
- [ ] Add validated non-Java production references as each target adopts the primitive.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/primitives/README.md` | 2026-12-23 | SSOT primitive specification pass. |
| Notion | `NOT_APPLICABLE` | — | 2026-12-23 | Shared quality documentation is GitHub-owned. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/README.md` | — | SSOT standardization pass. | Added the primitive index and canonical repository resolutions. |

</details>
