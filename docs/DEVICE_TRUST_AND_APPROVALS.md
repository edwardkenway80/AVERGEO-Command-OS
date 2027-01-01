# V0.4 — Device Trust and Approval Records

## Ed25519 device verification
During enrollment, the device submits a base64-encoded 32-byte Ed25519 public key. The owner can request a challenge for an active enrolled device. The challenge is random, expires after two minutes, and is stored as a SHA-256 hash. The device signs the returned challenge bytes; the API verifies the signature with the enrolled public key and consumes the challenge once.

A successful challenge currently returns a verification result only. It does not create a device session or authorize agent operations. That transport/session layer is a later milestone.

## Device revocation
The owner can revoke a device. Revoked devices cannot receive new challenges or pass challenge verification. The device record is retained for auditability.

## Exact-parameter approvals
The owner can create an approval for an exact action, resource, and JSON parameter object. The API canonicalizes the parameter object (sorted keys and compact JSON) and stores only its SHA-256 digest. Approval lifetime is 30–900 seconds, defaults to five minutes, and can be consumed once only when action, resource, and parameters match exactly.

Endpoints:
- `POST /api/v1/approvals`
- `GET /api/v1/approvals`
- `POST /api/v1/approvals/{approval_id}/consume`

## Security limitations
- Approval creation and consumption are currently owner-session operations. They are not yet wired to an agent execution endpoint.
- Device challenge verification is not yet bound to request signatures, timestamps, or a persistent device session.
- Cookie-authenticated owner endpoints reject a supplied Origin that is not in `CORS_ORIGINS`, and reject browser requests marked `Sec-Fetch-Site: cross-site`. Requests without Origin metadata remain supported for non-browser clients; deployments should keep the API private and configure explicit allowed origins.
- Login rate limiting, account lockout, and automated security event retention remain future work.
- No shell, filesystem, deployment, or external-service execution endpoint is introduced.
- Use HTTPS and set `SESSION_COOKIE_SECURE=true` outside local development.
