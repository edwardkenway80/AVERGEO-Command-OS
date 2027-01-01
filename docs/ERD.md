# Database ERD

The initial schema is intentionally smaller than the eventual product model. Add tables when their module is implemented and tested.

```mermaid
erDiagram
    USERS ||--o{ DEVICES : registers
    USERS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ PROJECT_RESOURCES : contains
    PROJECTS ||--o{ TASKS : has
    USERS ||--o{ TASKS : creates
    USERS ||--o{ AUDIT_LOGS : performs
    PROJECTS ||--o{ AUDIT_LOGS : relates_to

    USERS {
      uuid id PK
      text email
      text display_name
      text status
      timestamptz created_at
    }

    DEVICES {
      uuid id PK
      uuid user_id FK
      text device_name
      text device_type
      text status
      timestamptz last_seen_at
    }

    PROJECTS {
      uuid id PK
      uuid owner_id FK
      text name
      text slug
      text category
      text status
      text description
      text repository_url
      text local_path
      timestamptz created_at
      timestamptz updated_at
    }

    PROJECT_RESOURCES {
      uuid id PK
      uuid project_id FK
      text resource_type
      text name
      text url
      jsonb metadata
      timestamptz created_at
    }

    TASKS {
      uuid id PK
      uuid project_id FK
      uuid created_by FK
      text title
      text status
      text priority
      timestamptz due_at
      timestamptz created_at
    }

    AUDIT_LOGS {
      uuid id PK
      uuid actor_user_id FK
      text action
      text resource_type
      uuid resource_id
      text outcome
      jsonb metadata
      timestamptz created_at
    }
```

## Initial constraints

- UUID primary keys.
- Unique project slug per owner.
- Foreign keys with deliberate delete behavior; prefer archive over cascade deletion for business records.
- Index project owner/status, task project/status, and audit timestamp/resource.
- Store timestamps in UTC.
- Never store raw OAuth tokens or passwords in audit metadata.

## Later schema groups

- `integrations`: providers, connections, credentials, sync_runs, webhook_receipts.
- `ai`: providers, models, agents, agent_permissions, conversations, messages, tool_executions.
- `knowledge`: files, documents, chunks, embeddings, knowledge_edges.
- `automation`: workflows, workflow_runs, approvals.
- `notifications`: notifications, delivery_attempts, preferences.
