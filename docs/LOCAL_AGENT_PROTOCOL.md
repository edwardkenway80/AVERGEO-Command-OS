# Local Agent Signed Request Protocol (V0.6)

## Request signature

The agent signs canonical UTF-8 JSON containing protocol version (1), enrolled device identifier, uppercase HTTP method (GET or POST only), exact absolute URL path, Unix timestamp in seconds, cryptographically random nonce, and SHA-256 digest of the exact request body bytes.

The Ed25519 signature is URL-safe Base64. The verifier checks a maximum clock skew (90 seconds by default) and consumes the nonce only after signature validation.

## Required server behavior

1. Resolve the device by ID and require active, non-revoked status.
2. Load its registered Ed25519 public key.
3. Verify the signature over the exact method, path, and raw body bytes.
4. Atomically insert (device_id, nonce) into a durable table with a uniqueness constraint and expiry. Reject uniqueness conflicts.
5. Only then parse the request and evaluate its capability through the server policy engine.
6. If an action requires approval, require an unexpired, unused approval bound to the exact action, resource, and canonical parameters.
7. Audit accepted and rejected requests without logging private keys or bearer secrets.

## Security boundaries

A device signature authenticates the sender; it is not authorization. Never let a valid signature itself authorize file reads, writes, deployments, shell execution, external writes, or permission changes. The agent has no inbound listener and must use HTTPS with normal certificate validation.

The Python ReplayWindow is an in-memory test/development helper only. Multi-worker production deployments must use a shared durable nonce store.
