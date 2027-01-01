# Roadmap

## V0.1 — Foundation
- FastAPI API, React dashboard, projects, tasks, audit log, CI.
## V0.2 — Agent governance
- Default-deny action registry and policy evaluation endpoints. No execution endpoints.
## V0.3 — Owner identity and device enrollment
- Single-owner bootstrap protected by a server-side secret.
- Salted password hashing and opaque HttpOnly sessions.
- One-time, expiring device enrollment tokens and device registry.
- No Local Agent execution or filesystem access.
## V0.4 — Approval records and device trust
- Parameter-bound approvals with expiry and one-time consumption.
- Device challenge-response authentication using enrolled public keys.
- Device revocation, session lifecycle controls, rate limits, CSRF protection, and audit events.
## V0.5 — Local Agent transport
- Outbound-only authenticated agent connection.
- Explicit allowlisted capabilities; no arbitrary shell.
- Signed requests and replay protection.
