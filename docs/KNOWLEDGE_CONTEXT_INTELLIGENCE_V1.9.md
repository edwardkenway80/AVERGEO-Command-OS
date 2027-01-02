# V1.9 — Knowledge & Context Intelligence

## Purpose
Provide a private, owner-scoped operational knowledge registry for durable decisions, notes, runbooks, architecture records, incidents and references. The registry supplies searchable context across projects and agent plans without requiring vector infrastructure.

## Knowledge records
- Typed entries: note, decision, runbook, architecture, incident and reference.
- Categories, tags, source type/reference and optional project or plan association.
- Owner-scoped create, read, search, update and archive/restore operations.
- Search across title, body and tags, with bounded result counts.
- Content and metadata limits enforced by Pydantic and API validation.

## AI context boundary
- New records are excluded from AI context by default.
- The owner must explicitly enable **Allow AI agents to retrieve this entry** per record.
- `knowledge.search` returns only active, owner-scoped records with `ai_context=true`.
- Search returns at most eight bounded records and does not expose archived or non-consented entries.
- AI retrieval is read-only. It cannot edit, archive, create or delete knowledge.

## Storage and migrations
- SQLite and PostgreSQL compatible SQLAlchemy model.
- Alembic migration `0011_knowledge_items`, following `0010_agent_workflows`.
- CI now runs `alembic upgrade head` against a fresh SQLite database and checks `alembic current` before backend tests.

## API
- `POST /api/v1/knowledge`
- `GET /api/v1/knowledge?q=...&kind=...&category=...&status=active|archived|all`
- `GET /api/v1/knowledge/{item_id}`
- `PATCH /api/v1/knowledge/{item_id}`
- AI tool: `knowledge.search`

## Deliberate non-goals
- No embeddings or pgvector requirement in this release.
- No automatic ingestion from GitHub, files or connected accounts.
- No unrestricted file reading or external crawling.
- No automatic promotion of agent output into trusted knowledge.
- No AI access to entries unless the owner opts in per entry.
