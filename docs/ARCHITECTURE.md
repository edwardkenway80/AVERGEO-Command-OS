# System Architecture

## 1. Architecture style

Start with a modular monolith on the private server and a separately running Windows Local Agent. Avoid premature microservices. The dashboard communicates with the API; the local agent initiates an authenticated outbound connection to the server.

## 2. Logical components

### Dashboard
React + TypeScript web application. Responsible for presentation, client-side navigation, forms, and real-time event display. It is not a trusted authorization boundary.

### API Server
FastAPI application. Owns authentication, authorization, validation, business rules, database transactions, integration coordination, and audit logging.

### Local Agent
A Windows companion process. Exposes only explicitly registered capabilities, such as listing approved project folders, reading selected files, and retrieving Git status. It must not expose arbitrary shell execution or unrestricted filesystem access.

### PostgreSQL
Canonical store for users, devices, projects, resources, tasks, integrations metadata, agent definitions, events, approvals, and audit records.

### AI Orchestrator
Provider-neutral service that selects a model, retrieves authorized context, proposes tool calls, and routes them through server-side policy enforcement.

### Integration Adapters
Provider-specific modules. Each adapter owns OAuth/API details, scopes, token refresh, rate-limit handling, webhook verification, and normalized event mapping.

## 3. Deployment topology

- Local Windows node: dashboard browser, Local Agent, optional local model runtime, approved local project directories.
- Private server: API, PostgreSQL, integration adapters, event processing, notifications, and optional remote model access.
- Connectivity: private VPN (WireGuard or Tailscale) plus HTTPS. Do not expose PostgreSQL or administrative endpoints directly to the public internet.

## 4. Data flow

1. External provider emits a webhook or scheduled sync detects a change.
2. Adapter verifies authenticity and normalizes the event.
3. Event is persisted with an idempotency key.
4. Project/resource resolver associates it with a known resource.
5. Notification service creates an alert.
6. AI may summarize or propose follow-up work using authorized context.
7. Policy engine checks tool, resource, scope, and risk.
8. Approval service gates actions requiring human consent.
9. Executor performs the approved action and verifies the result.
10. Audit service records the outcome.

## 5. Core engineering decisions

- REST for CRUD and commands; WebSocket or Server-Sent Events for live updates.
- MCP is an adapter for tool exposure, not the internal authorization system.
- All tools call the same server-side policy enforcement layer.
- Use idempotency keys for webhook and automation processing.
- Keep provider-specific payloads in adapter boundaries; normalize internal event types.
- Local Agent uses outbound authenticated communication and device registration.
- Do not allow a model to query PostgreSQL directly.

## 6. Suggested backend modules

`core`, `auth`, `projects`, `resources`, `tasks`, `integrations`, `events`, `notifications`, `ai`, `agents`, `approvals`, `audit`, `local_devices`.

## 7. Evolution path

V0.1: projects, tasks, audit, dashboard.
V0.2: GitHub read integration and event normalization.
V0.3: file metadata and knowledge retrieval.
V0.4: AI workspace and provider adapters.
V0.5: Local Agent.
V0.6+: OAuth integrations and controlled automations.
