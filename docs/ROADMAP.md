# Roadmap

## V0.1 — Foundation
- FastAPI API, React dashboard, projects, tasks, audit log, CI.
## V0.2 — Agent governance
- Default-deny action registry and policy evaluation endpoints.
## V0.3 — Owner identity and device enrollment
- Single-owner bootstrap, password hashing, HttpOnly sessions and one-time device enrollment.
## V0.4 — Device trust and approval records
- Ed25519 challenge-response, device revocation and exact-bound approvals.
## V0.5 — Authentication hardening and Local Agent foundation
- Login throttling and restricted local read-only capability runtime.
## V0.6 — Signed agent transport
- Device-signed outbound protocol and protected Windows key storage.
## V0.7 — Secure agent gateway
- Signed gateway requests, replay protection and device-bound polling.
## V0.8 — Agent job queue and approval binding
- Owner-controlled job queue, approval binding and receipt lifecycle.
## V0.9 — Restricted Local Agent execution runtime
- Strict read-only executor and signed job lifecycle for explicitly supported actions.
## V1.0 — Command Center UI
- Command Center identity, hybrid navigation and light/dark themes.
- Responsive dashboard shell, API-backed overview, project/task views and audit timeline.
- Navigation foundations for agents, automations, integrations, approvals, knowledge and settings.
- Planned modules remain clearly marked until their services are implemented.
## V1.1 — Supervised Windows Agent Runner
- Outbound-only signed polling, start and result transport.
- DPAPI-protected device key and lease-token journal.
- Durable SQLite at-most-once execution journal and retry discipline.
- Console runner supervised under the enrolling Windows user; native Windows Service installer remains deferred pending service-account key provisioning.
- Only agent.health and workspace.list are executable.
## V1.2 — GitHub Intelligence
- Server-side GitHub token adapter; credential never reaches the browser.
- Read-only repository, branch, pull request and Actions workflow run views.
- Optional project-to-repository mapping.
- Bounded requests, sanitized response projections and integration tests.

## Next — V1.3 AI Orchestrator
- Provider adapters and model routing behind a server-side credential boundary.
- Agent registry, task context and governed tool invocation.
- Approval-aware execution and auditable AI runs.

## Later
- AI provider adapters and orchestration; OAuth integrations; approval center; automation engine; knowledge base; notifications.
