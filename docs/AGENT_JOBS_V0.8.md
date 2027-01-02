# V0.8 — Agent Job Queue and Approval Binding

## Job lifecycle

- Owner creates a declarative job with action, resource, canonical JSON parameters, and optional target device.
- The action policy is evaluated server-side. Unknown and denied actions are rejected.
- Automatic/read-only actions enter `queued`; approval-required actions enter `pending_approval`.
- The owner authorizes a pending job by presenting an existing approval ID. The server atomically consumes that approval only if owner, action, resource, parameter digest, expiry, and single-use state all match the job.
- Active enrolled devices receive eligible queued jobs through the signed polling gateway.
- A successful conditional update leases each job for 120 seconds, with a one-time random lease token. Only its SHA-256 hash is stored.
- Expired leases return to `queued`. A device may acknowledge receipt with a signed request and the matching lease token.

## Endpoints

Owner session required:
- `POST /api/v1/agent/jobs`
- `GET /api/v1/agent/jobs`
- `POST /api/v1/agent/jobs/{job_id}/authorize`

Signed enrolled-device request required:
- `POST /api/v1/agent/gateway/poll`
- `POST /api/v1/agent/gateway/complete`

## Execution boundary

This release is a queue and receipt protocol, not an execution runtime. Poll responses set `execution_enabled: false`. Acknowledging a job means only that the device received it; it does not mean the requested action ran. No shell, subprocess, file access, deployment, or external write implementation is included.

Before enabling any future executor, add a reviewed capability registry, resource allowlists, idempotency semantics, strict input/output schemas, execution sandboxing, and approval binding at the final execution boundary. Device signature and job lease alone are not authorization to execute.

## Operations

Apply Alembic revision `0006_agent_jobs` after `0005_agent_request_nonces`. All API workers must share the same transactional database so unique nonce constraints and conditional job claims coordinate across workers. Use HTTPS and keep the agent outbound-only.
