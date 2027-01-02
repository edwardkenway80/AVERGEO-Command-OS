# AVERGEO Command OS

**Personal Business & Intelligence Operating System**

A private hybrid local/server control plane for projects, connected accounts, AI workspaces, enrolled devices, governed agents and operational events.

## Product decisions
- Deployment: Windows local node + private server
- Autonomy: mixed permissions; read-only actions may run automatically, sensitive actions require exact owner approval, destructive or arbitrary shell actions are denied
- Scope: personal operating system, not a public SaaS
- Architecture: modular monolith first
- Current development: V1.9 Knowledge & Context Intelligence

## Current implementation
- FastAPI API and React + TypeScript dashboard
- Single-owner bootstrap and password-based sign-in
- HttpOnly, SameSite=Strict owner session cookies with origin checks and login throttling
- Owner-governed device enrollment, Ed25519 challenge verification, signed heartbeats and device revocation
- Exact-parameter, expiring, single-use approvals
- Projects, tasks, audit timeline and durable agent job queue
- Restricted Windows Local Agent runner with outbound signed transport
- Read-only GitHub Intelligence integration
- AI Workspace with server-side OpenAI-compatible provider configuration and policy-checked read-only tools
- Bounded five-agent workflow review with persisted owner-scoped results; no autonomous execution or approval bypass
- Owner-scoped Knowledge Library for decisions, runbooks, architecture, incidents and references
- Explicit per-entry AI context consent and bounded read-only knowledge retrieval tool
- V1.6 owner-reviewed AI task planning with dependency gates and per-step risk/policy classification
- V1.7 execution monitoring, AI failure analysis and policy-validated recovery recommendations
- SQLite local default; PostgreSQL supported through `DATABASE_URL`

## Repository layout
```text
apps/
  api-server/       FastAPI backend
  dashboard/        React + TypeScript frontend
  local-agent/      Restricted Windows agent
docs/               Product, architecture, security and development docs
```

## Documentation
- [Product Requirements](docs/PRD.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Database ERD](docs/ERD.md)
- [Security Model](docs/SECURITY.md)
- [V1.4 Security & Governance](docs/SECURITY_GOVERNANCE_V1.4.md)
- [V1.9 Knowledge & Context Intelligence](docs/KNOWLEDGE_CONTEXT_INTELLIGENCE_V1.9.md)
- [V1.6 Agent Intelligence & Task Planning](docs/AGENT_INTELLIGENCE_TASK_PLANNING_V1.6.md)
- [V1.7 Agent Execution Intelligence](docs/AGENT_EXECUTION_INTELLIGENCE_V1.7.md)
- [V1.5 Agent Operations & Observability](docs/AGENT_OPERATIONS_V1.5.md)
- [Roadmap](docs/ROADMAP.md)
- [Windows development setup](docs/DEVELOPMENT.md)

## Owner initialization
1. Configure `OWNER_BOOTSTRAP_KEY` on the API server before first startup.
2. For HTTP localhost development only, set `SESSION_COOKIE_SECURE=false`. Keep it true behind HTTPS.
3. Open the dashboard and create the single owner account using the bootstrap key.
4. After initialization, the bootstrap endpoint cannot create another owner. Remove or rotate the bootstrap key after the owner has been created.
5. Sign in using the owner username and password. The dashboard uses the HttpOnly session cookie; no API key is embedded in browser JavaScript.

The dashboard sends credentialed requests to the API. Configure `CORS_ORIGINS` to the exact trusted dashboard origin(s).

## Security boundaries
- Owner sessions protect dashboard, project, task, AI, GitHub and governance APIs.
- Device requests use signed Ed25519 envelopes and replay protection.
- Approval records bind action, resource and canonical parameters; they are short-lived and single-use.
- Approvals do not make denied actions executable. The current agent executor remains restricted to its explicitly supported read-only actions.
- No arbitrary shell, arbitrary code execution, unrestricted filesystem access or public SaaS exposure is implemented.

## License
Private project. No open-source license is granted at this stage.
