# V1.5 — Agent Operations & Observability

## Signed device heartbeat

The Local Agent sends an Ed25519-signed heartbeat through the existing outbound-only gateway every 30 seconds. The envelope is covered by the same device signature, timestamp and nonce replay protection as poll/start/result requests.

The heartbeat contains only:
- protocol version;
- agent version;
- runtime state (`running` or `degraded`);
- the supported capability identifiers.

The server rejects capability identifiers outside the executor allowlist. It records the authenticated device's last-seen time and network peer address, plus version and status metadata. No workspace file names, file contents, environment variables, secrets or arbitrary host telemetry are collected.

A device is considered **online** only when it is active and an authenticated request was received within the last 90 seconds. Enrolled-but-silent devices are **offline**. The poll and lifecycle endpoints also refresh last-seen time, so the heartbeat is not the sole liveness signal.

## Agent Operations dashboard

The Agent Operations page shows:
- online/offline/revoked enrolled devices;
- last-seen time, agent version, reported runtime status and bounded capabilities;
- queue totals for pending approval, queued, leased, running, succeeded and failed jobs;
- job attempt count and bounded failure summary;
- owner-triggered retry for eligible failed read-only jobs.

The dashboard refreshes every 10 seconds while the page is mounted. A failed API request is displayed as an error; stale data is not represented as a successful live connection.

## Lease recovery and retry

The gateway reclaims expired leased/running jobs. A job is requeued while its lease attempt count is below five. After five lease attempts it is marked failed with a bounded `LeaseAttemptsExhausted` result and an audit event.

Owners may manually retry failed jobs only when the action is one of the current executable read-only capabilities:
- `agent.health`
- `workspace.list`

Manual retry resets the attempt counter and queues the job; the gateway still applies the same device binding, signed transport and executor allowlist. Approval-required actions do not become executable through retry. Shell, arbitrary code, filesystem writes/deletes and deployment actions remain unavailable.

## Migration

Alembic revision `0008_agent_heartbeat` adds nullable device runtime metadata columns and a last-seen index. Existing devices remain valid and appear offline until they make an authenticated request.

## Operational boundaries

- The agent remains outbound-only; no inbound listener or remote shell is introduced.
- Heartbeats do not prove the Windows process is healthy beyond its last authenticated report.
- A heartbeat is not a job execution receipt.
- Native Windows Service installation and Windows service-account DPAPI provisioning remain deferred.
- Automatic job execution remains limited to the two read-only capabilities above.
