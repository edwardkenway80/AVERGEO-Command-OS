# Roadmap

## V0.1 — Core Foundation

**Bootstrap implementation committed on `feat/v0.1-foundation`.** Includes the FastAPI service, SQLAlchemy project/task/audit models, API-key boundary, CRUD endpoints, React dashboard, local environment examples, and initial tests. This is an implementation baseline, not yet a release candidate; the initial Alembic migration is included, while local build/test verification and production migration workflow validation remain open.
- Repository conventions and docs
- FastAPI application shell
- React dashboard shell
- PostgreSQL and Alembic
- Owner identity/session boundary
- Projects and project resources
- Tasks
- Audit trail
- Health checks and tests

## V0.2 — Project Intelligence
- GitHub read-only integration
- Repository, branch, commit, issue sync
- Webhook signature verification
- Normalized event feed

## V0.3 — Knowledge Workspace
- Local file registry
- Document extraction pipeline
- Full-text search
- pgvector retrieval
- Project-scoped access control

## V0.4 — AI Workspace
- Provider abstraction
- Conversation persistence
- Context retrieval
- Model selection
- Tool-call proposal and policy checks

## V0.5 — Local Agent
- Device enrollment
- Outbound secure connection
- Approved filesystem roots
- Git status and file metadata tools
- Health and sync reporting

## V0.6 — Integration Hub
- OAuth connection lifecycle
- Google and Microsoft adapters
- Supabase and Cloudflare adapters
- Meta APIs only where account/app eligibility permits

## V0.7 — Agents and Automation
- Agent registry and permissions
- Approval queue
- Workflow definitions and execution
- Idempotent jobs and retry policy

## V1.0 — Private Command OS
- Knowledge graph
- Unified notifications
- Backup/restore drills
- Security review
- Operational dashboards
- Private-server deployment
