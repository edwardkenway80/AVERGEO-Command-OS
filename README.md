# AVERGEO Command OS

**Personal Business & Intelligence Operating System**

A private, hybrid local/server operating system for managing projects, connected accounts, files, AI workspaces, agents, automations, and operational events from one place.

## Product decisions
- Deployment: Local Windows node + private server
- Autonomy: Mixed permissions; low-risk read operations may run automatically, sensitive actions require approval
- Scope: Personal operating system, not a public SaaS
- Architecture: Modular monolith first
- Current branch: `feat/v0.1-foundation`

## Current implementation
- FastAPI API with API-key protection for business endpoints
- SQLAlchemy models for projects, tasks, and audit logs
- Project and task CRUD endpoints
- React + TypeScript dashboard with project/task views and activity feed
- SQLite local default; PostgreSQL supported through `DATABASE_URL`

## Repository layout
```text
apps/
  api-server/       FastAPI backend
  dashboard/        React + TypeScript frontend
docs/               Product, architecture, security and development docs
```

## Documentation
- [Product Requirements](docs/PRD.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Database ERD](docs/ERD.md)
- [Security Model](docs/SECURITY.md)
- [Roadmap](docs/ROADMAP.md)
- [Windows development setup](docs/DEVELOPMENT.md)

## Run locally
Follow [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). The dashboard is served on port 5173 and the API on port 8000.

## Security note
The sample API key is for local development only. Replace it before use on a private network. Keep real `.env` files and database files out of Git. The Local Agent, OAuth integrations, and autonomous write-capable agents are not implemented yet.

## License
Private project. No open-source license is granted at this stage.
