# V0.7 — Signed Local Agent Gateway

The gateway verifies Ed25519-signed requests from active enrolled devices. The signature covers method, path, device ID, timestamp, nonce, and SHA-256 of the exact raw body. Requests outside a 90-second clock-skew window or with reused nonces are rejected. Nonces are stored under a database uniqueness constraint for cross-worker replay protection.

V0.7 introduced the signed polling endpoint and durable nonce records. V0.8 extends polling with a durable job queue and expiring leases; see `docs/AGENT_JOBS_V0.8.md`.

**Safety boundary:** polling transfers declarative job metadata only. The response explicitly sets `execution_enabled: false`. The Local Agent must not interpret a leased job as permission to run arbitrary commands. No shell, process, file, deployment, or external-service execution is implemented by this gateway.

Deploy with Alembic migrations `0005_agent_request_nonces` and `0006_agent_jobs` applied, HTTPS enabled, and all API workers sharing the same transactional database. Device revocation remains authoritative.
