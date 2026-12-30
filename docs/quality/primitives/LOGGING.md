# Logging Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall Logging
> **Canonical Java implementation:** [`tavall-logging`](https://github.com/TavallStudios/tavall-logging)
> **Applies to:** Operational logging in every Tavall runtime, CLI, worker, and library boundary

## Contract

Logging records operational events for operators. It is not a control-flow mechanism, not an audit log, and not a durability guarantee.

The core rule:

> Log once, at the boundary that decides what a failure means, with a message that names what failed and what the code does next.

Tavall Logging exposes one stateless entry point (`Log` in Java) with severity levels:

| Level | Meaning | Typical use |
| --- | --- | --- |
| `info` | Normal milestone | Lifecycle start, mode selection, one-time configuration facts |
| `success` | Completed step | Startup or long-running step completed |
| `warn` | Expected degradation handled by fallback | Fail-closed state, local mode, unavailable integration |
| `error` | Operation could not handle failure | Unhandled operational failure |
| `critical` | Subsystem or process cannot continue | Fatal startup or integrity failure |
| `exception` | Unexpected failure with stack context | Unknown cause where application frames help diagnosis |

## Invariants

- **Log once.** Lower layers throw or return typed results; they do not also log the same failure.
- **Boundary ownership.** The layer that turns a failure into a fallback or terminal outcome owns the log line.
- **Fixed operational context.** Messages name what failed and what happens next; raw exception messages are included only after redaction or allowlisting.
- **Severity matches consequence.** Handled degradation is `warn`; unhandled failure is `error`; process-threatening failure is `critical`.
- **No secrets or personal data.** Credentials, tokens, session ids, connection strings, and personal data are never logged.
- **No wrapper loggers.** Consumers call the shared logging entry point directly; they do not register, wrap, or inject a logger.
- **Asynchronous output is not audit.** In Java, logging is queued to a daemon thread and lines can be lost on JVM halt. Durable audit records belong in durable storage.

## Banned Anti-Patterns

- `System.out.println` or direct standard-output writes instead of the canonical logger.
- Logging the same failure at multiple layers.
- Wrapper logger classes or logger dependency injection.
- Logging secrets, tokens, session ids, raw authorization headers, or personal data.
- Using logs as the source of truth for audit, billing, or recovery.
- Logging inside tight loops or per-item paths without rate control.
- Relying on stack traces as the error contract instead of typed failures.
- Swallowing an exception after logging it.

## Java Reference Usage

`Log` is a static, stateless utility. Call it directly at the boundary that chooses the outcome.

```java
public AdminAccountsMetaData loadAdminAccountsMetaData(AdminAccountsLookupRequest lookup) {
    try {
        return loadAccounts(lookup);
    } catch (RuntimeException exception) {
        Log.warn("Account-link authority is unavailable while loading Account Tools.");
        return AdminAccountsMetaData.unavailable(UNAVAILABLE);
    }
}
```

For an unexpected failure whose cause is not known in advance:

```java
} catch (RuntimeException exception) {
    Log.exception(exception);
    if (requirePostgres) {
        throw new IllegalStateException("Postgres storage is required but could not be initialized.", exception);
    }
    return Optional.empty();
}
```

Do not follow `Log.exception` with a second `Log.error` repeating the same failure. See [Tavall Logging Access Styles](https://github.com/TavallStudios/tavall-logging/blob/main/docs/LOGGING_ACCESS_STYLES.md).

## Non-Java Reference Usage

### TypeScript

Use one shared logger module and log at the fallback boundary. Never use `console.log` as the application logging contract.

```ts
type LogLevel = "info" | "success" | "warn" | "error" | "critical";

interface Logger {
  log(level: LogLevel, message: string): void;
  exception(error: unknown, message: string): void;
}

async function loadAccounts(lookup: AccountLookup, logger: Logger): Promise<AccountMetadata> {
  try {
    return await accountAuthority.load(lookup);
  } catch {
    logger.log("warn", "Account-link authority is unavailable while loading Account Tools.");
    return AccountMetadata.unavailable();
  }
}
```

The composition root supplies the single logger implementation. Domain code does not wrap or construct loggers per class.

### Python

Use one shared logging entry point and log only where the outcome is decided.

```python
from typing import Protocol


class Logger(Protocol):
    def warn(self, message: str) -> None: ...
    def error(self, message: str) -> None: ...
    def exception(self, error: BaseException, message: str) -> None: ...


def load_accounts(lookup: "AccountLookup", log: Logger) -> "AccountMetadata":
    try:
        return account_authority.load(lookup)
    except RuntimeError:
        log.warn("Account-link authority is unavailable while loading Account Tools.")
        return AccountMetadata.unavailable()
```

The application entry point configures the logger once. Library code never calls `print` for operational logging.

## Cross-Language Checklist

- One shared logging entry point per runtime.
- Log once at the boundary that decides the outcome.
- Severity matches the consequence.
- Messages contain fixed context and next action.
- Secrets and personal data are redacted or omitted.
- Logs are not used as audit or durable state.
- No direct stdout/stderr printing in production paths.

## Related Documents

- [Logging Access Styles](https://github.com/TavallStudios/tavall-logging/blob/main/docs/LOGGING_ACCESS_STYLES.md)
- [Validation, Fallbacks, and Anti-Patterns](../code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md)
- [CLI](CLI.md)
- [Tavall Logging](https://github.com/TavallStudios/tavall-logging)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file dca90eae-2d25-4a55-a779-495fb5cc4855` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/LOGGING.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/LOGGING.md` | — | SSOT standardization pass. | Added language-agnostic Logging contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file dca90eae-2d25-4a55-a779-495fb5cc4855` | `TavallStudios/tavall-docs/docs/quality/primitives/LOGGING.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
