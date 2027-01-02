# AVERGEO Local Agent — V0.6 secure identity foundation

## Added in V0.6

- Canonical JSON request signing with Ed25519.
- The signature covers device ID, HTTP method, exact path, timestamp, nonce, protocol version, and SHA-256 of the exact body bytes.
- Verification rejects stale requests, unsupported methods, altered payloads, invalid signatures, and reused nonces.
- A bounded in-memory replay window supports tests and single-process development.
- Windows DPAPI-backed storage protects a 32-byte Ed25519 private seed for the current Windows user.

## Deployment constraints

- This is a cryptographic protocol foundation, not a connected agent transport. No HTTP polling loop, task execution, or server route is enabled by this change.
- The API must resolve the active enrolled device public key and verify the signature before parsing or dispatching a capability.
- Production replay protection MUST use shared durable storage with a uniqueness constraint on device ID + nonce across all API workers. The included in-memory window is not production multi-worker storage.
- Require HTTPS and validate the server certificate. The agent must initiate connections; do not open an inbound listener.
- A valid device signature proves possession of the enrolled key only. It does not grant action permission or bypass owner approval.
- DPAPI protects the key for the current Windows user profile; it does not replace account security or server-side device revocation.
- Key generation, enrollment handshake, server endpoint integration, persistent replay records, and approval-bound execution remain separate steps.

## Local development

PowerShell:
- Create a Python 3.12 virtual environment.
- Install with `pip install -e ".[dev]"`.
- Run `pytest -q`.
