# Tavall Versioning Architecture

> **Status:** Active
> **Document Type:** Technical / Organization Policy
> **Authority:** Binding for Tavall source, build, artifact, channel, dependency, and release identity
> **Notion Counterpart:** [Tavall Versioning Architecture](https://app.notion.com/p/3e838458ddfd8124a2e9ed5ba5b6ccce)
> **CI/CD Authority:** [CI_CD.md](CI_CD.md)
> **NLEW Authority:** [NLEW_AND_SERVICE_OWNERSHIP.md](NLEW_AND_SERVICE_OWNERSHIP.md)

This document defines Tavall's versioning architecture. Different identities represent different facts; source, build, dependency resolution, artifact, release, NLEW ownership, and execution/deployment classification must not be collapsed into one generic version string.

## Identity Layers

### Source Identity

A source identity is an exact repository and exact Git object ID.

```text
repository + exact Git SHA
```

Example:

```text
TavallStudios/tavall-ci@35ff...
```

Branches, pull-request numbers, workspace paths, and labels such as `latest` are selectors or locations, not immutable source identity.

### Build Policy Identity

Build-policy identity identifies the exact Tavall build/CI platform policy used for an execution: toolchain policy, approved Gradle/build-platform rules, and any canonical policy digest required to reproduce the build.

### Resolution Identity

Resolution identity identifies the exact resolved dependency/lock graph. Dependency intent and dependency resolution are not interchangeable; two builds from the same source can differ if their resolved graphs differ.

### Build Identity

A build identity binds:

```text
source identity
+ optional release identity
+ build-policy identity
+ resolution identity
```

Development builds normally have no release identity. The canonical `tavall-ci-versioning` `BuildIdentity` models exactly this distinction.

### Artifact Identity

An artifact identity binds the produced bytes to:

- Artifact name.
- Artifact version string.
- Artifact channel.
- Exact source identity.
- SHA-256 digest.
- Immutable storage reference.

Changing the bytes changes artifact identity even when a human-facing version string is unchanged. Artifact version is useful metadata; the digest and source binding are what make the artifact immutable.

### Release Identity

A release identity is an explicitly approved immutable release identifier. It is absent for ordinary unreleased development candidates.

A Git SHA is not a release. A snapshot version is not automatically a release. A successful CI run is not automatically a release. Promotion creates or selects release state only through the owning release/delivery workflow.

`DEVELOPMENT`, `STAGING`, and `PRODUCTION` are execution/deployment classifications and target metadata. When applied to a logical service, they describe the service's selected deployment/runtime target Environment. They are not source, build, artifact, release, Lane, Workspace, Executor, or Environment identities by themselves. Promotion records the selected target while preserving the validated artifact identity and digest.

## Version Number Policy

### Internal Development Versions

Tavall internal development artifacts use incremental snapshot numbering:

```text
0.<iteration>.<sub>-SNAPSHOT
```

Example:

```text
0.292.1-SNAPSHOT
```

The numeric value is a human/tool-facing artifact version. It does **not** replace exact source identity, build identity, resolution identity, or artifact digest.

Incremental snapshot numbers may advance as internal work advances. They must not be used to guess another repository's current development head.

### Public and Approved Releases

Public/open-source or explicitly approved releases use the product/module's declared release numbering policy, normally a stable semantic-style version such as `0.1.0`, `1.0.0`, or an explicitly documented compatibility variant.

Release numbering communicates compatibility/product lineage. Release identity additionally binds the approved immutable release state and must remain traceable to source/build/artifact evidence.

## Artifact Channels

Canonical Tavall artifact channels are:

| Channel | Meaning |
| --- | --- |
| `SNAPSHOT` | Internal/unreleased development artifact. |
| `ALPHA` | Explicit early release/testing channel with release intent. |
| `BETA` | Explicit broader pre-release/testing channel. |
| `RELEASE` | Approved stable release artifact. |

The canonical `tavall-ci-versioning` implementation exposes these channels directly.

`SNAPSHOT` is valid as an artifact channel or artifact-version suffix. **It is not valid as a floating cross-repository dependency-selection protocol.**

## Dependency Versioning

First-party Tavall dependency selection is explicit. A dependency resolves through one of these modes:

1. Exact source identity.
2. Approved immutable Tavall artifact/release.
3. Approved public OSS release.

Development composition prefers exact source when validating coordinated changes across repositories/modules. Released consumption prefers approved immutable release/artifact identity.

Forbidden implicit authorities include:

- `latest` development artifact.
- Whichever `SNAPSHOT` was published most recently.
- Maven Local as organizational truth.
- An arbitrary sibling checkout.
- A stale executor workspace.
- GitHub Packages as a silent fallback for private source composition.

Missing version/source information fails closed.

## Cross-Repository Development

Cross-repository development candidates are composed from exact source identities:

```text
repo-a @ exact SHA
repo-b @ exact SHA
repo-c @ exact SHA
        |
        v
 exact candidate
```

Tavall CI may materialize those sources and compose them through Gradle composite builds and dependency substitution. No fake intermediate release is required merely to test coordinated changes.

## Build and Artifact Promotion

The canonical progression is:

```text
exact source
    |
    v
build identity
    |
    v
immutable artifact identity + digest
    |
    v
STAGING validation
    |
    v
explicit release / production authorization
    |
    v
promotion of the same artifact
```

STAGING and PRODUCTION should consume the already validated artifact. Rebuilding from the same source in every Environment creates a new build/artifact identity and defeats the point of promotion evidence.

For package consumption, the existing immutable release manifest also carries Maven `group:artifact:version`, `ArtifactChannel`, and the durable CI-evidence reference. `ReleaseIndex` resolves those coordinates back to the original `ArtifactIdentity` and immutable storage reference. Publication is allowed only after the existing PromotionGate accepts `REQUIRED_ALL` and `ACCEPTED_MAIN`, and the existing immutable publisher verifies the artifact digest. This package index does not create another release or artifact identity.

The Maven file repository is a derived view under `packages/maven/<group path>/<artifact>/<version>/`: package files are hard links to the SHA-256 store, with generated POM and checksum sidecars. Gradle can consume that path as a file repository. The immutable manifest and SHA-256 object remain authoritative; the view may be regenerated and does not change runtime promotion, rollback, or last-known-good behavior. Package rollback remains a pointer move to an earlier immutable manifest. This does not authorize Maven Local or host-user Gradle caches.

## Versions vs. Runtime Revisions (Retiring "Generation" as Identity)

**Owner direction (2026-12-20): Versions take canon over Generations across all Tavall systems.**

`VERSIONING.md` defines no "generation" identity. Where older runtime, module, CD, or Cloud contracts used the word `generation` alongside or in place of `version`, the two conflicted. The binding rule across all Tavall repositories is:

1. **Canonical identity is always version + immutable digest, never generation.**
   - Source identity is `repository + exact Git SHA`.
   - Artifact identity is `name + artifact version + channel + exact source + SHA-256 digest + immutable storage ref`.
   - Release identity is the approved immutable release reference (`ReleaseIdentity` / `ReleaseIndex`).
   - Desired and observed deployment/module state must identify what is deployed by its canonical **artifact version / release identity / SHA-256 digest**, never by a bare generation integer.
2. **Legitimate runtime fencing counters are subordinate `revision` / `epoch` tokens, never identities.**
   - Monotonic compare-and-swap (CAS) counters for configuration mutations, HTTP endpoint posture toggles, distributed leases, or classloader reload isolation are operational concurrency fences—not versions or releases.
   - Rename and document them explicitly as `revision`, `epoch`, or `fencingToken` (for example: `configurationRevision`, `expectedRevision`, `leaseEpoch`, `reloadEpoch`), and bind any deployment/module revision to its canonical `ArtifactIdentity` / `ReleaseIdentity` and SHA-256 digest.
3. **Never invert the hierarchy.**
   - A module or runtime version is never "reported by a generation"; a reload epoch or runtime revision is an instance lifecycle counter subordinate to the module's canonical artifact version and digest.
   - Directory-bundle and storage publication paths must never shadow release/artifact identity with bare generation numbers as the public selector; immutable digests and `ReleaseIndex` coordinates are authoritative.
4. **UI, CLI, and Ops presentation.**
   - Operator surfaces (Ops Dashboard, Studio, CLI) display canonical **Version / Source Revision / Artifact Digest** first; any internal runtime CAS counter is secondary metadata labeled `Revision` or `Epoch`, never competing with `Version`.

## Version Changes and Evidence

A change to any of the following may require fresh evidence or a new identity:

- Source SHA.
- `.tavallci` definition affecting the build.
- Build-policy identity.
- Resolved dependency graph.
- Produced artifact bytes/digest.
- Artifact channel/version.
- Release identity.
- Delivery configuration used for promotion.

Human-facing version equality does not make two builds equivalent.

## Implementation Mapping

The canonical reusable implementation lives in `TavallStudios/tavall-ci/tavall-ci-versioning`:

- `SourceIdentity`
- `BuildIdentity`
- `BuildPolicyIdentity`
- `ResolutionIdentity`
- `ReleaseIdentity`
- `ArtifactIdentity`
- `ArtifactChannel`
- `ImmutableArtifactReference`

`TavallStudios/tavall-ci/docs/architecture/IDENTITIES.md` remains the implementation-level CI identity reference. This document owns the Tavall-wide policy and numbering/channel semantics above it.

## Final Rules

- Never overload one generic version string with source, build, resolution, artifact, release, NLEW, or deployment meaning.
- **Versions take canon over generations:** never use a `generation` counter as source, build, artifact, module, or release identity; rename operational CAS/lease/reload fences to subordinate `revision` or `epoch` fields bound to canonical artifact/release identity.
- Exact source is repository + exact Git SHA.
- Development build identity does not require a fake release identity.
- Internal development artifacts use incremental `0.<iteration>.<sub>-SNAPSHOT` numbering.
- Snapshot numbering never selects another repository's development head.
- Artifact identity binds version/channel to exact source, digest, and immutable storage reference.
- `SNAPSHOT`, `ALPHA`, `BETA`, and `RELEASE` are artifact channels, not substitutes for source identity.
- Cross-repository development resolves exact source.
- Released consumption resolves explicit immutable releases/artifacts.
- STAGING/PRODUCTION promote validated artifact identity instead of rebuilding.
- `DEVELOPMENT`, `STAGING`, and `PRODUCTION` are classifications/target metadata, not NLEW object identities or version identities.
- NLEW ownership and service placement are governed by `NLEW_AND_SERVICE_OWNERSHIP.md`; Environments remain general-purpose and services default to Environment ownership.

## Delegated Documents

- [CI_CD.md](CI_CD.md) — CI/CD execution, evidence, artifact and promotion policy.
- [NLEW_AND_SERVICE_OWNERSHIP.md](NLEW_AND_SERVICE_OWNERSHIP.md) — Node/Lane/Environment/Workspace/Executor semantics and service ownership defaults.
- [GIT_WORKFLOW.md](GIT_WORKFLOW.md) — branch/PR/release integration workflow.
- `TavallStudios/tavall-ci/docs/architecture/IDENTITIES.md` — CI implementation identity model.
- `TavallStudios/tavall-ci/docs/architecture/SOURCE_AGGREGATION.md` — exact-source development composition.

## Documentation Update State

<details>
<summary>Documentation Update State</summary>

### Current Locations

| Surface | Sync State | Location | Last Updated | Evidence |
| --- | --- | --- | --- | --- |
| GitHub | `PRIMARY` | `TavallStudios/tavall-docs/docs/quality/VERSIONING.md` | 2026-12-20 | Added binding Versions-over-Generations policy in [PR #221](https://github.com/TavallStudios/tavall-docs/pull/221) (`d71cdf6`); retires `generation` as identity across all Tavall systems. |
| Notion | `1:1` | `Tavall / Platform & Infrastructure / Tavall Versioning Architecture` | 2026-12-20 | Reconciled 1:1 with GitHub `d71cdf6` (PR #130 + PR #221) on `2026-12-20T20:50:26Z` (`page_id=3e838458-ddfd-8124-a2e9-ed5ba5b6ccce`). |

### Update History

| Timestamp | Surface | Event | Location | Previous Location | Evidence | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-09-27 2:46 PM PDT | GitHub + Notion | `CREATED` | Canonical VERSIONING 1:1 pair | Identity/versioning rules split across CI docs, implementation, and prior design | Current documentation reconciliation | Separated source/build/artifact/release identity and canonized internal snapshot numbering plus artifact channels. |
| 2026-10-02 11:17 PM PDT | GitHub + Notion | `UPDATED` | Canonical VERSIONING 1:1 pair | 2026-09-27 synchronized content | GitHub PR #53 merge `97c92e58f50768a7bbf934e1f18787123d9d637d` | Correctly separated source/build/artifact/release identity; Cloud Environment ownership is defined by the current service-only NLEW policy. |
| 2026-10-03 | GitHub | `SUPERSEDED` | `docs/quality/VERSIONING.md` | PR #53/#54 Environment wording correction | Main correction later superseded by user direction | The temporary general-purpose Environment wording conflicted with the accepted service-only rule. Versioning identities remain provider-neutral and independent of Environment identity. |
| 2026-10-03 | GitHub + Notion | `CORRECTED` | `NLEW_AND_SERVICE_OWNERSHIP.md` and its Notion twin | Service-only Cloud Environment rule | Current policy correction PR | Cloud Environments belong only to registered logical-service runtime targets; source/build/CI use exact source and the shared Executor. No source/build/artifact/version/channel/digest/release identity changes. |
| 2026-10-09 2:49 PM PDT | GitHub | `UPDATED` | `docs/quality/VERSIONING.md` | Same path | PR #61 | The general-purpose Environment model is restored by user direction in NLEW_AND_SERVICE_OWNERSHIP.md; the service-only statements in the rows above are historical. Versioning identities remain independent of Environment identity. |
| 2026-11-14 10:26 PM PST | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/VERSIONING.md` | Same path | [PR #130](https://github.com/TavallStudios/tavall-docs/pull/130) | Defined package coordinate lookup, immutable CI-evidence binding, derived Maven view, and pointer-only package rollback. |
| 2026-12-20 | GitHub | `UPDATED` | `TavallStudios/tavall-docs/docs/quality/VERSIONING.md` | Same path | [PR #221](https://github.com/TavallStudios/tavall-docs/pull/221) (`d71cdf6`) | Established that canonical versions (`ArtifactIdentity`/`ReleaseIdentity` + digest) take canon over `generation` across all systems; operational CAS/lease/reload counters are subordinate `revision`/`epoch` fences. |
| 2026-12-20 20:50 UTC | Notion | `SYNCED` | `Tavall / Platform & Infrastructure / Tavall Versioning Architecture` | `TEMPORARY_DRIFT` (`2026-10-03`) | Re-fetched `page_last_edited_at=2026-12-20T20:50:26.609Z` | Closed 6-week Notion drift; Notion twin now matches GitHub `d71cdf6` (PR #130 Phase 6 coordinates + PR #221 Versions-over-Generations policy). |

</details>
