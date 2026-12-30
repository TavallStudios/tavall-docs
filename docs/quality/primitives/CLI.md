# CLI Primitive Specification

> **Status:** Active
> **Authority:** Language-agnostic contract extracted from Tavall CLI Architecture
> **Canonical Java implementation:** [`tavall-cli`](https://github.com/TavallStudios/tavall-cli)
> **Applies to:** The `tavall` executable, command frameworks, subcommand adapters, and typed capability boundaries

## Contract

The CLI is an external ingress adapter, not a business-logic layer and not an internal IPC protocol.

- **CLI framework:** owns command mechanics — parsing, routing, validation, error mapping, exit codes, output formatting, and provider discovery.
- **Owning systems:** own their subcommands in dedicated `*-cli` modules.
- **Typed capabilities:** own actual business and domain behavior.
- **Composition:** Tavall DI or the language-native composition root owns command instances and collaborators.

Same-JVM code calls typed capabilities directly. It must not launch the CLI as a subprocess and parse standard output to recover an object.

## Invariants

- **Thin command boundary.** A command parses typed input, calls a typed capability, receives a typed result, and renders output.
- **Domain behavior outside commands.** Business rules live in typed handlers, services, or capabilities, not in command classes.
- **Stable exit codes.** Success, validation failure, operational failure, and unavailable capability map to documented exit codes.
- **Typed input and output.** Commands validate input into typed request objects and return typed results.
- **Provider scope.** Available commands reflect the providers present on the runtime classpath; the framework does not hard-code domain families.
- **No subprocess IPC in-JVM.** Shared-JVM Java consumers call typed APIs directly.
- **Managed commands.** Commands are composition-root-managed components; they do not build their own collaborator graph.
- **Safe output.** Commands never print secrets or raw credential material.

## Banned Anti-Patterns

- Implementing business logic inside a CLI command.
- Launching a CLI subprocess from Java and parsing stdout to reconstruct objects.
- Constructor injection or inline `new` for managed collaborators in Java commands.
- Direct `IDependencyMap` access in a command.
- Printing unstructured errors or relying on stack traces as the error contract.
- Hard-coding domain families into the CLI framework instead of loading owning `*-cli` providers.
- Writing to stdout as a side channel for internal control flow.
- Logging or printing credentials, tokens, or personal data.

## Java Reference Usage

Commands extend `CLICommand<R>` and participate in Tavall DI. A domain-specific interface is added only for a real shared behavioral or lifecycle contract.

```java
@DelegatesTo
public final class CloudServiceDeployCLICommand
        extends CLICommand<CloudServiceDeployResult>
        implements DependencyAccess<ICloudServiceOperations> {

    private ICloudServiceOperations getCloudServiceOperations() {
        return getInstance().cloudServiceOperations();
    }

    @Override
    protected CloudServiceDeployResult execute(CloudServiceDeployRequest request) {
        return getCloudServiceOperations().deploy(request);
    }
}
```

The command validates and adapts input; `ICloudServiceOperations` owns deployment behavior. Output rendering and exit-code mapping stay in the CLI adapter layer.

See [CLI Architecture](../CLI_ARCHITECTURE.md) and [CLI Framework](../code-architecture/CLI_FRAMEWORK.md).

## Non-Java Reference Usage

### TypeScript

Use a command registry whose handlers parse input and call a typed capability. The handler never implements domain logic.

```ts
interface CommandContext {
  readonly services: {
    readonly cloudServiceOperations: CloudServiceOperations;
  };
}

interface CommandDefinition<Input, Result> {
  readonly name: string;
  parse(argv: readonly string[]): Input;
  execute(input: Input, context: CommandContext): Promise<Result>;
  render(result: Result): string;
}

const deployCommand: CommandDefinition<CloudServiceDeployRequest, CloudServiceDeployResult> = {
  name: "cloud service deploy",
  parse: parseDeployRequest,
  execute: (request, context) => context.services.cloudServiceOperations.deploy(request),
  render: renderDeployResult,
};
```

The CLI entry point owns parsing, exit codes, and output. Same-process callers import `CloudServiceOperations` directly instead of invoking the CLI.

### Python

Use a typed handler boundary between the CLI parser and the domain capability.

```python
from dataclasses import dataclass
from typing import Protocol


class CloudServiceOperations(Protocol):
    def deploy(self, request: "CloudServiceDeployRequest") -> "CloudServiceDeployResult": ...


@dataclass(frozen=True)
class CommandContext:
    cloud_service_operations: CloudServiceOperations


def run_deploy(
    request: "CloudServiceDeployRequest",
    context: CommandContext,
) -> "CloudServiceDeployResult":
    return context.cloud_service_operations.deploy(request)


def render_deploy(result: "CloudServiceDeployResult") -> str:
    return result.summary
```

The CLI adapter maps validation and operational failures to documented exit codes. Domain code calls `CloudServiceOperations` directly.

## Cross-Language Checklist

- Framework owns parsing, routing, validation, errors, exit codes, and output.
- Owning systems provide `*-cli` adapters.
- Typed capabilities own business behavior.
- Same-process callers use typed APIs, not subprocess stdout.
- Commands are managed components with typed dependency access.
- Output is safe and secrets are never printed.

## Related Documents

- [CLI Architecture](../CLI_ARCHITECTURE.md)
- [CLI Framework](../code-architecture/CLI_FRAMEWORK.md)
- [Composition and DI](COMPOSITION_AND_DI.md)
- [Logging](LOGGING.md)
- [Tavall CLI](https://github.com/TavallStudios/tavall-cli)

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| Account Storage | `PRIMARY` | `Tavall Account Storage file 796ff2d7-4890-4517-9f47-0a241a79413b` (index `4b1263ad-de01-4905-b2b6-a8ea86f26407`) | 2026-12-23 | Canonical cold-storage record per workflow-tavall-software-factory PR #84. |
| GitHub | `MIRROR` | `TavallStudios/tavall-docs/docs/quality/primitives/CLI.md` | 2026-12-23 | Repo-local mirror/pointer; not canonical. |
| Notion | `RETIRED` | — | 2026-12-23 | Notion is history only; canonical record is Account Storage. |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-23 | GitHub | `CREATED` | `docs/quality/primitives/CLI.md` | — | SSOT standardization pass. | Added language-agnostic CLI contract. |
| 2026-12-23 | Account Storage | `MIGRATED` | `Tavall Account Storage file 796ff2d7-4890-4517-9f47-0a241a79413b` | `TavallStudios/tavall-docs/docs/quality/primitives/CLI.md` | SSOT cold-storage doc canon migration. | Published canonical spec; repo copy is mirror. |

</details>
