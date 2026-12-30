# Reloadable JVM features

## Change the owning feature

Every agent editing JVM production code must identify the consumer, owning module, runtime and release unit. Move touched feature behavior into the existing reloadable owner and leave host code responsible for stable contracts, composition, identity, authorization and lifecycle. Use the Tavall Registry and DI lifecycle. Keep browser clients, native Link, shared APIs and infrastructure in their own release units.

For each changed production feature, validate its tracked `.tavallcd/module.yaml` against the owning loader. A JVM feature needs a stable module ID and entrypoint, isolated class loading, bounded drain and cleanup of the retired generation. Register lifecycle hooks in order from load through close. Keep state and contracts outside the replaceable implementation. Test activation, failed replacement, in-flight work, resource cleanup and rollback to the previous digest. Record the active generation and unchanged host PID before claiming a reload.

If the loader cannot accept the change, document the missing boundary, the exact release plan and the smallest host work needed to support the next reload. Never mark a host restart as a module replacement. A manifest alone cannot turn a Spring bean into a replaceable feature.

## Route calls between JVMs

Keep calls inside a JVM typed and local. For another JVM use a typed service contract on Tavall Networking, the Cloud-owned service route and the registered private transport. Preserve request identity, grants, correlation, cancellation, deadlines and backpressure across generations. Resolve the active service through the router. Never pin a slot address or construct a private socket or HTTP client inside feature logic. Keep protocol implementations in their owning networking providers. External integrations use their dedicated adapters. Use Link's existing file relay for device transfers and return bounded receipts.

Verify service calls across two JVMs, including permission denial, a generation switch while a request is in flight and rollback. Static checks detect common bypasses and malformed feature descriptors. Review every touched JVM path for missing ownership, including host-only changes and applications that have yet to declare a feature. Runtime evidence is separate.
