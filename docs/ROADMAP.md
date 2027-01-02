# Roadmap

## V0.1 — Foundation
- FastAPI API, React dashboard, projects, tasks, audit log, CI.
## V0.2 — Agent governance
- Default-deny action registry and policy evaluation endpoints. No execution endpoints.
## V0.3 — Owner identity and device enrollment
- Single-owner bootstrap protected by a server-side secret.
- Salted password hashing and opaque HttpOnly sessions.
- One-time, expiring device enrollment tokens and device registry.
## V0.4 — Device trust and approval records
- Ed25519 challenge-response verification for enrolled devices.
- Owner-controlled device revocation.
- Exact action/resource/parameter-bound approvals with short expiry and one-time consumption.
- No agent execution or filesystem access.
## V0.5 — Authentication hardening and Local Agent foundation
- Persisted owner login throttling and secure-by-default session cookies.
- Restricted local capability runtime with explicit workspace roots and path traversal protection.
- Read-only workspace metadata listing; no file-content reads, shell, writes, or deletes.
- CI coverage for the isolated local-agent package.
- Next: device-signed outbound transport, replay protection, Windows DPAPI key storage, and approval-bound execution.
