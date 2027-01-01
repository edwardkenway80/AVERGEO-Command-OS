# AVERGEO Command OS

**Personal Business & Intelligence Operating System**

A private, hybrid local/server operating system for managing projects, connected accounts, files, AI workspaces, agents, automations, and operational events from one place.

## Product decisions

- Deployment: Local Windows node + private server
- Autonomy: Mixed permissions; read-only and low-risk tasks may run automatically, sensitive actions require explicit approval
- Scope: Personal operating system for projects, accounts, files, communication, and digital operations
- Architecture: Modular monolith first; split services only when justified
- Initial release: V0.1 Core Foundation

## Repository layout

```text
apps/
  api-server/       FastAPI backend
  dashboard/        React + TypeScript frontend
  local-agent/      Windows local companion
packages/
  api-contracts/
  shared-types/
  agent-protocol/
infrastructure/
  database/
  scripts/
  backup/
docs/
```

## Documentation

- [Product Requirements](docs/PRD.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Database ERD](docs/ERD.md)
- [Security Model](docs/SECURITY.md)
- [Roadmap](docs/ROADMAP.md)

## Development status

The repository is being bootstrapped. V0.1 focuses on the core data model, authentication boundary, projects registry, audit trail, and a functional dashboard shell. External OAuth integrations and autonomous agents are deliberately deferred until the core security model is tested.

## Local development

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## License

Private project. No open-source license is granted at this stage.
