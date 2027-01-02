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

## V1.3 — AI Orchestrator
- OpenAI-compatible provider adapter with server-side credentials and local Ollama-compatible endpoint support.
- Three agent profiles: Command Assistant, Project Analyst and Developer Assistant.
- AI Workspace chat interface.
- Policy-checked read-only tools for projects, tasks, audit and API health.
- Bounded tool-call loop, response limits and remote HTTPS enforcement.
- No shell, file access, deployment, external writes or approval-required execution.

## V1.4 — Security & Governance Center
- Replace browser-embedded API key authentication with the existing single-owner HttpOnly session.
- Owner bootstrap and sign-in experience in the dashboard.
- Owner-only device inventory and revocation controls.
- Approval register with policy-gated issuance, expiry and exact-parameter binding.
- Unified audit events for AI chats, governed tool calls and agent operations.
- Dashboard visibility for enrolled devices, approvals and job states.
- No new execution capability; denied actions remain denied and approval does not bypass the restricted executor.

## V1.5 — Agent Operations & Observability
- Signed runtime heartbeat with agent version, status and bounded capability inventory.
- Device online/offline state derived from recent authenticated traffic; enrollment alone is never shown as connected.
- Agent Operations dashboard with live device telemetry, job state counters and automatic refresh.
- Bounded lease recovery: expired jobs are requeued and exhausted jobs move to failed after five attempts.
- Owner-controlled retry for failed jobs, restricted to the existing read-only executable capability allowlist.
- Audit records for heartbeat and lease recovery; migration adds device runtime metadata.

## V1.6 — Agent Intelligence & Task Planning
- AI-assisted decomposition of owner goals into bounded, dependency-aware steps.
- Per-step effort, impact and risk estimates with server-side policy re-evaluation.
- Owner review and plan-structure approval before jobs are created.
- Dependency-gated progression; dependent steps wait for successful predecessors.
- Approval-required steps still require separate exact-parameter approvals; Local Agent capability allowlist is unchanged.

## V1.7 — Agent Execution Intelligence
- Per-plan execution health, progress and dependency bottleneck monitoring.
- AI analysis of bounded execution metadata and sanitized result summaries.
- Recovery recommendations validated against the actual plan, job state and Local Agent read-only allowlist.
- Owner-triggered retry only; no autonomous retries or policy/approval bypass.
- No automatic plan mutation or execution based on AI recommendations.

## V1.8 — Autonomous Workflow Orchestration
- Bounded five-stage coordinator: goal analyst, planner, risk reviewer, execution monitor and result verifier.
- Persisted, owner-scoped, idempotent workflow reviews with a five-round maximum.
- Validated stage outputs and bounded plan context; invalid dependencies stop orchestration.
- Advisory-only: no dispatch, retry, approval, policy change or Local Agent capability expansion.

## V1.9 — Knowledge & Context Intelligence
- Owner-scoped knowledge records for notes, decisions, runbooks, architecture, incidents and references.
- Search by title, content, tags, kind and category; optional project and plan links.
- Explicit per-record AI-context consent; AI retrieval excludes non-consented and archived entries.
- Read-only bounded knowledge.search tool integrated with the AI Orchestrator.
- Fresh-database Alembic migration smoke test added to CI.

## Later
- Native Windows Service installation with explicit service identity and DPAPI provisioning.
- Device-bound execution-time approval grants for future approved write capabilities.
- OAuth integrations, automation engine and notifications.
- Optional local embeddings and pgvector retrieval after measuring the need.
