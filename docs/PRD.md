# Product Requirements Document

## 1. Product definition

AVERGEO Command OS is a private, single-owner-first Business & Intelligence Operating System. It unifies digital projects, connected accounts, files, communications, AI workspaces, agents, automations, and notifications while preserving explicit ownership and permission boundaries.

It is not a conventional ERP, CRM, task manager, or public SaaS product.

## 2. Product principles

1. One operational context across projects and services.
2. Local-first access to personal files and development environments.
3. Private-server coordination for integrations, events, and shared state.
4. Provider-neutral AI architecture.
5. Least-privilege access for every agent and integration.
6. Human approval for consequential or irreversible actions.
7. Observable operations: every execution has a result and audit record.

## 3. Target operator

Initial target: one owner operating multiple software, GIS, AI, infrastructure, and business projects. The data model should permit additional trusted users later, but multi-tenancy is out of scope for V0.x.

## 4. Core modules

- Command Center: system health, active projects, pending approvals, recent events.
- Projects OS: projects, repositories, deployments, databases, environments, tasks.
- Integration Hub: provider connections, OAuth grants, sync status, webhooks.
- AI Workspace: conversations, project context, model/provider selection, retrieval.
- Agent OS: agent definitions, tool allowlists, scoped permissions, execution history.
- Knowledge & Files: file metadata, extraction, chunks, embeddings, relationships.
- Automation Engine: triggers, conditions, actions, schedules, execution logs.
- Notification Center: unified in-app notifications and delivery preferences.
- Security & Audit: identities, devices, policies, approvals, audit events.

## 5. V0.1 scope

### Included
- Backend application foundation.
- Frontend dashboard shell.
- PostgreSQL schema and migrations.
- Owner identity and session boundary (local development implementation first).
- Project CRUD and project-resource relationships.
- Tasks linked to projects.
- Append-only audit events for important mutations.
- Health endpoint and basic application status.

### Excluded
- Third-party OAuth connections.
- Email ingestion or sending.
- Autonomous write-capable agents.
- Remote public exposure.
- Full document RAG pipeline.
- Mobile application.
- Multi-tenant SaaS capabilities.

## 6. Functional requirements

### Projects
- Create, view, update, archive projects.
- Project fields: name, slug, description, category, lifecycle status, local path, repository URL, production URL, metadata.
- Attach resources such as Git repositories, databases, websites, and deployment environments.
- Link tasks to projects.

### Tasks
- Create, update, assign priority and status.
- Link task to a project.
- Record timestamps and completion state.

### Audit
- Record actor, action, resource type, resource ID, timestamp, outcome, and structured metadata.
- Never store access tokens, passwords, or secret values in audit payloads.

### Dashboard
- Display project counts by lifecycle state.
- Display recent audit events.
- Display pending tasks.
- Display service status only when backed by a real health check; never fabricate status.

## 7. Non-functional requirements

- Secure by default; bind local development services to loopback unless explicitly configured.
- Use UUID primary keys.
- Use UTC timestamps in storage.
- Validate all external input.
- Keep secrets out of source control and logs.
- Provide database migrations and repeatable setup.
- Add automated tests for business logic and authorization boundaries.
- Support Windows 11 development without Docker as a requirement.

## 8. Acceptance criteria for V0.1

1. Backend starts and exposes `/api/v1/health`.
2. Frontend starts and can reach the backend.
3. Database migrations apply cleanly.
4. Owner can create, list, update, and archive projects.
5. Tasks can be created and linked to projects.
6. Invalid or unauthorized operations are rejected.
7. Mutations create audit records.
8. A backup can be created and restored in a test environment.
