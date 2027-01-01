# V0.3 — Owner Identity and Device Enrollment

## Owner initialization
Set a strong `OWNER_BOOTSTRAP_KEY` in the API server environment, then call `POST /api/v1/auth/bootstrap` once with the key, username, and password (minimum 12 characters). Bootstrap is disabled if the environment key is empty and refuses to create a second owner. Remove the bootstrap secret from the runtime environment after initialization.

Passwords use salted PBKDF2-HMAC-SHA256. Random session tokens are stored only as SHA-256 hashes and delivered in an HttpOnly, SameSite=Strict cookie. Set `SESSION_COOKIE_SECURE=true` behind HTTPS. Session lifetime is configured with `SESSION_TTL_HOURS`.

## Device enrollment
An authenticated owner issues a ten-minute token through `POST /api/v1/devices/enrollment-tokens`. The token is stored only as a hash and can be consumed once by `POST /api/v1/devices/enroll`. Enrollment records a device name and public key. The owner lists enrolled devices through `GET /api/v1/devices`.

## Security boundaries
- The enrollment token is a one-time bearer credential; deliver it only to the intended device.
- The public key is registered but is not yet used for challenge-response authentication.
- Device revocation, session rotation, CSRF protection, rate limiting, login lockout, and audit events are not implemented.
- Existing X-API-Key protection remains on business and policy endpoints for compatibility. The dashboard must not be considered safe for public deployment while its key is bundled in browser code.
- No endpoint executes shell commands or grants filesystem access.
- Use HTTPS, a strong bootstrap secret, and a private network boundary in production.
