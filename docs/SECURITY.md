# Security Model

## Trust boundaries

- Browser UI is untrusted.
- LLM output is untrusted.
- Webhook payloads are untrusted until signature verification succeeds.
- Local Agent is a separate device identity, not an extension of server privilege.
- External provider tokens are secrets and must never be returned to the frontend.

## Required controls

1. Server-side authorization on every protected operation.
2. Least-privilege scopes for every provider connection.
3. Encrypt provider credentials at rest; keep encryption keys outside the database.
4. Use Windows DPAPI or a proper OS secret store for local secrets.
5. Never log access tokens, refresh tokens, passwords, or authorization headers.
6. Verify webhook signatures and reject replayed event IDs.
7. Restrict Local Agent filesystem access to explicitly approved roots.
8. No arbitrary shell tool for AI agents.
9. Require approval for external writes, deployments, account changes, destructive actions, and secret changes.
10. Make approvals specific to an action and its exact parameters, with expiry.
11. Record security-relevant events in append-only audit logs.
12. Use HTTPS over a private VPN for remote access.
13. Back up encrypted data and test restoration.
14. Rotate/revoke credentials when a connection is removed or compromised.

## Agent action classes

- Automatic: read-only queries, local summaries, health checks, report generation.
- Approval required: sending messages, creating external records, modifying files, deployments, configuration changes.
- Denied by default: destructive operations, credential extraction, permission escalation, unrestricted shell execution.

## Secrets

`.env` is local-only and ignored by Git. Commit `.env.example` with placeholders only. Production secrets belong in a protected secret store or environment configuration, never in repository files.


## V0.1 implementation boundary

The current API uses a shared `X-API-Key` configured through `API_KEY`. This is a bootstrap control for a single-owner private/local deployment, not a replacement for user authentication, device identity, per-resource authorization, or OAuth. Use a long random key, keep it outside Git, and expose the API only on loopback or a trusted private network. The browser bundle contains its configured key, so this approach must not be used for a public-facing deployment. A proper owner session and device enrollment flow is required before broader network exposure.

## V0.5 authentication hardening

- Owner login records failed attempts for a 15-minute window, scoped to the normalized username and direct client address.
- Five failures in that window cause a temporary HTTP 429 response; a successful login clears the matching window.
- Owner session cookies default to `Secure; HttpOnly; SameSite=Strict`. Set `SESSION_COOKIE_SECURE=false` only for HTTP localhost development.
- When deployed behind a reverse proxy, configure trusted proxy handling before relying on client-address throttling; do not blindly trust forwarded headers.

## V0.5 Local Agent boundary

The initial local capability runtime exposes only `agent.health` and `workspace.list`. Workspace roots must be explicitly configured. Absolute paths, parent traversal, and resolved symlink escapes are denied. Listing returns entry names and types only; it does not read file contents. There is no shell, process execution, write, delete, network transport, or autonomous execution capability in this foundation. Device-signed outbound transport and approval-bound side effects remain future work.
