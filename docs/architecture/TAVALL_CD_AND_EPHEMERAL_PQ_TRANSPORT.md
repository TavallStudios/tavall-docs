# Tavall CD Exact Transport & Default Cross-VPC Ephemeral PQ Transport

> **Status:** Active
> **Authority:** Binding for Tavall Continuous Delivery (CD) artifact transport and all cross-VPC node-to-node / service-to-service data transfers
> **Applies to:** `tavall-ci`, `tavall-cloud`, `tavall-cloud-networking`, `tavall-web`, `tavall-web-ops`, and all Tavall runtime nodes
> **Related Owners:** [CI_CD.md](../quality/CI_CD.md), [TAVALL_SERVICE_RELEASE_ON_A_DIME_RUNBOOK.md](../quality/TAVALL_SERVICE_RELEASE_ON_A_DIME_RUNBOOK.md), `tavall-cloud-networking#18`, `tavall-cloud#742`, `tavall-web-ops#26`

## 1. Core Architectural Rule

1. **Reuse existing Tavall transport primitives.** Tavall CD and cross-VPC transfers MUST reuse the existing primitives rather than inventing parallel daemons, side-channel SSH scripts, or unauthenticated HTTP file servers:
   - **Underlay / control plane:** Nebula `1.10.3` (`10.91.0.0/24`) remains the classical encrypted underlay (*encrypted, not PQ* — never claim Nebula alone is PQ).
   - **Per-flow PQ confidentiality:** Hybrid TLS 1.3 `X25519MLKEM768` (minimum; `ML-KEM-1024` hybrid where both endpoints support FIPS 203 Level 5), enforced fail-closed by the shared `tavall-ai#267` evaluator (`JdkRemoteMachineTlsCapabilityInspector` / `RemoteMachineSecurityPolicyEvaluator` and `JcaWorkflowPostQuantumVerifier.configureHybridPqTls13(..., true)`).
   - **Per-flow PQ identity & ephemeral authorization:** Node `ML-DSA-65` (or `ML-DSA-87` + `Ed25519` dual-signature) identity bound at `tavall node join-token` enrollment (`tavall-cloud#742`, same SPKI DER + nonce-signing pattern as `TavallLinkPqIdentity`), authorized by short-lived, single-use, flow-scoped CONTROL-signed transfer tickets.
   - **Storage & atomic staging:** `ICloudFileDistributionTransferAdapter` and Tavall Filesystem atomic staging (`fsync` + atomic `rename` after cryptographic digest and signature verification).
2. **Ephemeral PQ Transport on dynamic randomized non-busy ephemeral ports is the default cross-VPC transfer protocol.** Static always-listening data ports for cross-VPC artifact, weight, snapshot, or backup transfers are prohibited.

---

## 2. Default Cross-VPC Protocol: Ephemeral PQ Transport

### 2.1 Handshake & Dynamic Non-Busy Ephemeral Port Negotiation

```text
  CONTROL (Nebula / PQ control channel)
     │
     ├── 1. TransferRequest(transferId, sourceNode, destNode, artifactSha256, expectedBytes, ttl<=120s)
     │      -> CONTROL verifies RBAC, environment boundary, artifact digest, and node ML-DSA revocations
     │
     ├── 2. Dest allocates a cryptographically randomized non-busy ephemeral port:
     │      - Range: 49152–65535 (or configured high ephemeral subrange)
     │      - Kernel-verified free via bind(addr, port=0) / explicit probe with SO_REUSEADDR=false
     │      - Checked against active host port leases to prevent collisions
     │      - Bound strictly to the VPC/overlay interface (never 0.0.0.0)
     │      - Opens a scoped temporary nftables rule admitting ONLY sourceNode /32 -> dest:ephemeralPort
     │        with hard auto-expiry timer (TTL <= 120s handshake, bounded transfer ceiling)
     │
     ├── 3. CONTROL mints single-use, flow-scoped ML-DSA-65 EphemeralTransferTicket:
     │      { transferId, sourceNodeId, destNodeId, sourceSpkiSha256, destSpkiSha256,
     │        destEndpoint, ephemeralPort, artifactSha256, expectedBytes,
     │        serverNonce, clientNonce, issuedAtUtc, expiresAtUtc, maxBytesPerSec }
     │
     └── 4. Direct Cross-VPC Data Stream (Source -> Dest:ephemeralPort):
            - Mutual TLS 1.3 with strict hybrid PQ key exchange (X25519MLKEM768 / ML-KEM-1024)
            - Classical-only cipher suites and key-share downgrades HARD-REJECTED (fail-closed)
            - Zero session tickets, zero resumption, zero 0-RTT (enableSessionCreation=false)
            - RFC 9266 TLS Exporter channel binding ("EXPORTER-tavall-epq-v1") signed by both peers'
              ML-DSA keys over (transferId || sourceNodeId || destNodeId || ephemeralPort ||
              artifactSha256 || serverNonce || clientNonce)
            - Listener closes immediately after accepting the single authorized connection (max_conn=1)
            - Streaming chunk verification + final SHA-256 + ML-DSA build attestation check
            - Atomic fsync + rename into content-addressed store
            - Immediate teardown: socket close, nftables /32 rule removal, ephemeral key zeroization
```

### 2.2 Mandatory Defense-in-Depth Security Controls

| Control | Requirement | Failure Behavior |
|---|---|---|
| **Zero static data ports** | No cross-VPC transfer daemon binds a fixed well-known TCP/UDP data port. Every transfer negotiates a fresh randomized non-busy ephemeral port (`49152–65535`, `SO_REUSEADDR=false`). | Refuse transfer setup; never fall back to a static port. |
| **Strict interface & `/32` firewalling** | Ephemeral listener binds only the explicit VPC/overlay address (never wildcard `0.0.0.0`). Temporary nftables rule allows only the exact authorized peer `/32` and self-destructs on close or TTL timeout. | Fail closed if peer `/32` rule cannot be applied. |
| **Single-accept listener (`max_conn=1`)** | The ephemeral listening socket closes immediately after accepting the one expected peer connection; unauthenticated probes or second connections are dropped and audited. | Immediate teardown + security audit event. |
| **Fail-closed hybrid PQ TLS 1.3** | Require TLS 1.3 with hybrid PQ key share (`X25519MLKEM768` minimum; `ML-KEM-1024` hybrid preferred) verified via `tavall-ai#267` evaluator. Disable TLS 1.2, session resumption, session tickets, and 0-RTT. | Abort handshake (`PQ_TRANSPORT_REQUIRED`). Never silently downgrade to classical TLS or plain Nebula. |
| **Channel-bound mutual ML-DSA auth** | Both peers verify CONTROL's `ML-DSA-65` ticket signature, check peer revocation status, and sign the TLS Exporter (`EXPORTER-tavall-epq-v1`) binding `(transferId, nodes, ephemeralPort, artifactSha256, nonces)`. Prevents MITM, ticket replay, and cross-port/cross-artifact splicing. | Reject connection, revoke ticket, emit audit alert. |
| **Ephemeral forward secrecy & zeroization** | Fresh ephemeral KEM + X25519 keys per transfer; zeroize key material and ticket nonces immediately on stream end or error. | Mandatory `finally` cleanup. |
| **Strict byte quota & DoS bounds** | Receiver rejects any stream exceeding `expectedBytes`, enforces idle/stall timeout (`<= 30s`), and applies a token-bucket bandwidth cap (`maxBytesPerSec`) so cross-VPC transfers cannot starve inference or control traffic. | Abort transfer, shred `.staging.<transferId>` file. |
| **Streaming integrity & quarantine** | Write exclusively to isolated `.staging.<transferId>` (`0600`, service-owned). Compute streaming SHA-256 and verify build `ML-DSA` attestation before atomic `fsync` + `rename` into content-addressed store. | On digest or signature mismatch: unlink/shred staging file, record quarantine incident, never promote. |
| **Immutable audit trail** | Record `transferId`, `sourceNodeId`, `destNodeId`, `ephemeralPort`, negotiated TLS PQ group, `artifactSha256`, byte count, duration, and outcome in CONTROL audit log. Never log session keys, ticket secrets, or credentials. | Reject unlogged production transfers. |

---

## 3. Tavall CD Exact Transport Pipeline

Tavall CD delivers immutable artifacts from `tavall-ci` to target runtimes (`DEVELOPMENT`, `STAGING`, `PRODUCTION` BLUE/GREEN slots) using one exact end-to-end transport chain with zero source recompilation per environment:

1. **Immutable Artifact Freeze (`tavall-ci`):**
   - `tavall-ci` builds the exact source SHA once, emits content-addressed bytes (`tavall-storage://artifacts/sha256/<digest>`), and signs the delivery manifest (`repo`, `headSha`, `artifactSha256`, `ciEvidenceId`, `targetService`, `schemaVersion`) with the CI `ML-DSA` signing key.
2. **Control-Plane Release Plan (`tavall-ci-cd` → `tavall-cloud` CONTROL):**
   - `tavall-ci-cd` submits a typed `CloudDeploymentCommand` referencing the immutable artifact digest and target slot (e.g., `prod-wrk-0` standby GREEN slot `:19095`, then BLUE `:19094`).
   - CONTROL verifies the CI signature, exact-head receipt, environment boundary, and Linux-user service isolation (`tavall-web` / non-root `ProtectSystem=strict`).
3. **Artifact Transport (`ICloudFileDistributionTransferAdapter` over Ephemeral PQ Transport):**
   - **Cross-VPC (e.g., `dev-storage` CONTROL Storage → Vultr `prod-wrk-0` VPC, or cross-region GPU pools):** Uses **Ephemeral PQ Transport** (§2) directly over a randomized non-busy ephemeral port with `X25519MLKEM768` + `ML-DSA-65` ticket + temporary `/32` firewall rule. Replaces ad-hoc `scp`/SSH artifact copies once `tavall-cloud#742` and `tavall-cloud-networking#18` are wired on both hosts.
   - **Intra-VPC (same private subnet):** Uses the same **Ephemeral PQ Transport** contract over the Nebula `10.91.0.0/24` underlay so per-hop PQ evidence holds uniformly everywhere.
   - **Zero-copy / delta optimization:** Content-addressed chunks already present in the target node's verified local cache (`sha256` match) are skipped; only missing chunks stream over the ephemeral PQ channel.
4. **Atomic Slot Activation & Health Proof:**
   - Target node verifies the staged artifact SHA-256 and CI `ML-DSA` signature, backs up the current slot JAR + env, installs atomically (`fsync` + `rename`), restarts the standby systemd unit (`tavall-cloud-deployment@<service>-<slot>.service`), and verifies `/health` + live smoke checks.
   - Traffic switches to the verified standby slot; the prior slot remains warm as the instant last-known-good rollback target until the second slot is promoted and verified.
5. **Transition Honesty (Current Live State):**
   - Until `tavall-cloud-networking#18` (PQ-per-flow gateway), `tavall-cloud#742` (ML-DSA ephemeral join-token tickets), and `tavall-cloud#743` (`dev-storage` OS upgrade from OpenSSH 8.9 to OpenSSH 10.2+) land, manual emergency SSH/SCP promotions from `dev-storage` remain classical transport and MUST be recorded honestly as transitional — never claimed as PQ-verified.
