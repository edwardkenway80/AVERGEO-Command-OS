# Local Agent Protocol and Security Boundaries

## V0.6 device request signature

The agent signs canonical UTF-8 JSON containing protocol version (1), enrolled device identifier, uppercase HTTP method (GET or POST only), exact absolute URL path, Unix timestamp in seconds, cryptographically random nonce, and SHA-256 digest of the exact request body bytes.

The Ed25519 signature is URL-safe Base64. The verifier checks a maximum clock skew (90 seconds by default). Query strings are not part of the signed path and are rejected by the polling endpoint.

## V0.7 server-side verification

The server exposes `POST /api/v1/agent/poll`:

1. Read the exact raw request body (maximum 64 KiB).
2. Require device ID, timestamp, nonce, and Ed25519 signature headers.
3. Resolve the device and require active, non-revoked status.
4. Verify the signature against the enrolled public key and exact method, path, timestamp, nonce, and body digest.
5. Atomically persist `(device_id, nonce)` under a database uniqueness constraint. A uniqueness conflict rejects replay across API workers.
6. Return an empty command list in V0.7.

Expired nonce rows are pruned during authenticated polling. The database unique constraint, not process memory, is the replay barrier. Use PostgreSQL for multi-worker production deployments; SQLite is suitable only for single-instance local development.

## Authorization is separate

A device signature authenticates the sender; it is not authorization. V0.7 does not dispatch capabilities or execute commands. Future execution must separately:
- resolve a fixed registered capability;
- evaluate the server-side action policy;
- require a valid, unused approval bound to the exact action, resource, and canonical parameters where policy requires it;
- record the outcome in the audit log.

Never let a valid device signature authorize file writes, deployment, shell execution, external writes, or permission changes.

## Transport requirements

The agent initiates outbound requests only; it does not open an inbound listener. Non-local deployments must terminate HTTPS with valid certificate verification. Do not expose the API, PostgreSQL, or device administration endpoints publicly without an authenticated private network boundary.
