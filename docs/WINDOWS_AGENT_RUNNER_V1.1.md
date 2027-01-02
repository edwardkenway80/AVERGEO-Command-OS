# V1.1 — Supervised Windows Agent Runner

## Scope

V1.1 connects the existing signed V0.7 gateway and V0.9 restricted executor through a supervised Windows foreground runner.

## Flow

1. Generate an Ed25519 keypair locally; protect the private seed using Windows DPAPI for the current Windows user.
2. Enroll the public key using the existing one-time, ten-minute owner-issued enrollment token.
3. Poll the gateway over outbound HTTPS using the existing canonical Ed25519 signed-request protocol.
4. Validate the returned device identity and strict job envelope.
5. Reserve the job in a durable SQLite journal before sending the signed start transition.
6. Execute only `agent.health` or `workspace.list`.
7. Persist the result and DPAPI-protected lease token before submitting the signed result.
8. Retry a failed submission with the identical payload; after a restart, never execute a previously reserved job again.

## Reliability and security

- HTTPS with default certificate validation; plain HTTP only for loopback development.
- No inbound listener.
- Serial job execution.
- Exponential backoff with jitter, capped at five minutes.
- Fifteen-second lease safety margin.
- SQLite WAL and FULL synchronous durability for the local execution journal.
- Lease tokens in the journal are DPAPI-protected; private key material is DPAPI-protected.
- The runner does not log tokens, private key material, or request signatures.
- Unknown job fields and actions are rejected by the executor.
- Revoked or inactive devices are rejected by the server gateway.
- A process crash after durable reservation is treated as an interrupted execution and is never re-run.

## Deliberate limitations

- Only `agent.health` and `workspace.list` execute. Approval-required and destructive operations remain unavailable.
- The runner currently ships as a foreground console daemon. It can be supervised with Windows Task Scheduler under the same user account that enrolled the device.
- A native Windows Service installer is deferred because DPAPI user-scope key provisioning must be bound to a deliberate service identity. Running under LocalSystem would not be able to decrypt a key enrolled under a normal user.
- Result delivery after a server-side accepted response whose acknowledgement is lost remains marked delivery-unknown locally. The runner never re-executes the job; server-side idempotent result receipts are a later hardening item.

## Validation

CI covers backend, dashboard, and local-agent tests. Windows DPAPI integration still requires execution on a real Windows 11 host; non-Windows CI validates the platform guard and uses a test protector for journal tests.
