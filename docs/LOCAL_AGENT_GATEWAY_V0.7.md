# V0.7 — Secure Local Agent Gateway

## Scope

The API exposes one signed polling endpoint:

- `POST /api/v1/agent/gateway/poll`
- Authentication headers: `X-Agent-Device`, `X-Agent-Timestamp`, `X-Agent-Nonce`, and `X-Agent-Signature`.
- The Ed25519 signature uses the V0.6 canonical JSON envelope and covers the exact HTTP method, URL path, timestamp, nonce, device ID, protocol version, and SHA-256 of the exact raw body bytes.
- The endpoint accepts active enrolled devices only and enforces a 90-second clock-skew window.
- A database uniqueness constraint on `(device_id, nonce)` is the replay barrier across API workers. Expired nonce records are pruned during authenticated polls.

## Current response

The endpoint returns an empty `commands` array and `dispatch_enabled: false`. It does not execute capabilities, read workspace files, consume approvals, or perform external side effects. Accepted polls are recorded in the audit log.

## Deployment

- Run Alembic migration `0005_agent_request_nonces` before deploying.
- Serve the API over HTTPS with normal certificate validation.
- Keep the Local Agent outbound-only; do not expose an inbound listener.
- Use a shared transactional database for all API workers. The unique constraint must remain enforced by the database.
- Keep device revocation authoritative: revoked devices cannot poll.
- Do not treat successful signature verification as authorization. Capability policy and exact approval binding remain mandatory before any future side effect.

## Deferred

- Agent-side HTTP polling loop and retry/backoff.
- Owner-controlled job enqueueing and a durable job lease protocol.
- Capability dispatch and approval-bound execution.
- Dashboard device management and live agent status.
