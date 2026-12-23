# Config Primitive Specification

> **Status:** Active contract; canonical implementation pending
> **Authority:** Language-agnostic contract derived from Tavall JSON-only configuration and composition-root rules
> **Canonical Java implementation:** Pending canonical module
> **Applies to:** Runtime, module, service, CLI, and adapter configuration in every Tavall target

## Contract

Configuration is typed data loaded once at a composition boundary, validated against an explicit schema, and exposed as an immutable value. The composition root reads configuration and passes typed values or a typed config contract to consumers. Consumers never discover configuration through scattered environment reads or untyped maps.

Tavall configuration is **JSON only**. Environment variables and deployment metadata may supply explicit, allowlisted overrides, but they do not replace the JSON schema. Secrets are referenced by name or secret provider, never embedded in configuration files or logged.

## Invariants

- **JSON-only source.** Configuration files use JSON. YAML is not an accepted configuration format.
- **Typed schema.** Each configuration section has an explicit type, required fields, defaults, and validation rules.
- **Load at composition root.** Configuration is loaded and validated before managed components are activated.
- **Immutable after load.** Loaded configuration values are immutable. Reload creates a new validated value and activates it through the lifecycle boundary.
- **Allowlisted overrides.** Environment or deployment overrides are explicit, documented, and validated; arbitrary environment lookups are not configuration.
- **Secrets by reference.** Configuration names a secret or provider reference; it never contains raw credentials.
- **Fail closed on invalid config.** Missing required fields, unknown critical keys, and invalid values fail startup with a typed error naming the field.
- **One owner per section.** A module owns its configuration section and exposes only the typed values its consumers need.

## Banned Anti-Patterns

- YAML configuration files.
- Scattered `System.getenv`, `os.environ`, or `process.env` reads inside domain handlers and services.
- Untyped maps or dynamic property bags passed through the object graph.
- Mutable global configuration mutated at runtime.
- Reading configuration from the filesystem or environment inside a request handler.
- Embedding secrets, tokens, passwords, or private keys in configuration files.
- Logging full configuration objects that may contain sensitive references.
- Silent fallback to defaults when required configuration is missing or invalid.
- Reloading configuration in place without validation or lifecycle ownership.

## Java Reference Usage

The target Java shape uses a typed configuration record loaded and validated at the composition root, then registered through Tavall DI. This is the required consumer pattern until a canonical config module provides the loader and validation contract.

```java
public record ServerConfig(
        String host,
        int port,
        Duration requestTimeout,
        SecretReference databasePassword) {

    public ServerConfig {
        if (host == null || host.isBlank()) {
            throw new IllegalArgumentException("config.host is required.");
        }
        if (port < 1 || port > 65535) {
            throw new IllegalArgumentException("config.port must be between 1 and 65535.");
        }
        if (requestTimeout == null || requestTimeout.isNegative() || requestTimeout.isZero()) {
            throw new IllegalArgumentException("config.requestTimeout must be positive.");
        }
        Objects.requireNonNull(databasePassword, "config.databasePassword is required.");
    }
}
```

```java
@DelegatesTo
public final class ServerHandler
        implements IServerHandler, DependencyAccess<ServerConfig> {

    private ServerConfig getServerConfig() {
        return getInstance().serverConfig();
    }

    public ServerBinding binding() {
        ServerConfig config = getServerConfig();
        return new ServerBinding(config.host(), config.port());
    }
}
```

The composition root parses JSON with the canonical JSON mapper, validates required fields, resolves `SecretReference` through the secret provider, and registers the immutable record before activation. Reload follows [Reloadable Lifecycle](RELOADABLE_LIFECYCLE.md).

## Non-Java Reference Usage

### TypeScript

Parse JSON at startup, validate with an explicit schema, freeze the result, and pass it through the composition root.

```ts
interface ServerConfig {
  readonly host: string;
  readonly port: number;
  readonly requestTimeoutMs: number;
  readonly databasePasswordSecretRef: string;
}

function parseServerConfig(raw: unknown): ServerConfig {
  if (typeof raw !== "object" || raw === null) {
    throw new Error("config root must be a JSON object.");
  }
  const value = raw as Record<string, unknown>;
  const host = value.host;
  const port = value.port;
  const requestTimeoutMs = value.requestTimeoutMs;
  const databasePasswordSecretRef = value.databasePasswordSecretRef;

  if (typeof host !== "string" || host.length === 0) {
    throw new Error("config.host is required.");
  }
  if (typeof port !== "number" || !Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error("config.port must be an integer between 1 and 65535.");
  }
  if (typeof requestTimeoutMs !== "number" || requestTimeoutMs <= 0) {
    throw new Error("config.requestTimeoutMs must be positive.");
  }
  if (typeof databasePasswordSecretRef !== "string" || databasePasswordSecretRef.length === 0) {
    throw new Error("config.databasePasswordSecretRef is required.");
  }

  return Object.freeze({ host, port, requestTimeoutMs, databasePasswordSecretRef });
}
```

Consumers receive `ServerConfig`; they do not read `process.env` or reload JSON files during requests.

### Python

Load and validate JSON at the application entry point, then inject the immutable configuration object.

```python
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ServerConfig:
    host: str
    port: int
    request_timeout_ms: int
    database_password_secret_ref: str


def load_server_config(path: Path) -> ServerConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("config root must be a JSON object.")
    host = raw.get("host")
    port = raw.get("port")
    timeout = raw.get("requestTimeoutMs")
    secret_ref = raw.get("databasePasswordSecretRef")
    if not isinstance(host, str) or not host.strip():
        raise ValueError("config.host is required.")
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("config.port must be an integer between 1 and 65535.")
    if not isinstance(timeout, int) or timeout <= 0:
        raise ValueError("config.requestTimeoutMs must be positive.")
    if not isinstance(secret_ref, str) or not secret_ref.strip():
        raise ValueError("config.databasePasswordSecretRef is required.")
    return ServerConfig(
        host=host,
        port=port,
        request_timeout_ms=timeout,
        database_password_secret_ref=secret_ref,
    )
```

## Cross-Language Checklist

- Configuration is JSON and validated against a typed schema.
- Loading happens once at the composition root.
- Values are immutable after load.
- Environment overrides are explicit and allowlisted.
- Secrets are references resolved by a secret provider.
- Invalid configuration fails closed with a field-specific error.
- Reload creates a new validated value through lifecycle ownership.

## Related Documents

- [Composition and DI](COMPOSITION_AND_DI.md)
- [Reloadable Lifecycle](RELOADABLE_LIFECYCLE.md)
- [Storage and Database](STORAGE_AND_DB.md)
- [Validation, Fallbacks, and Anti-Patterns](../code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file c3ec6a0b-8f09-46bc-926a-a06a213e1107` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/CONFIG.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/CONFIG.md` | — | SSOT standardization pass. | Added language-agnostic Config contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file c3ec6a0b-8f09-46bc-926a-a06a213e1107` | `TavallStudios/tavall-docs/docs/quality/primitives/CONFIG.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
