# V1.4 — Security & Governance Center

## Owner authentication

The dashboard no longer sends `X-API-Key` or reads an API key from Vite environment variables. All dashboard-facing business, AI and GitHub endpoints require the existing owner session.

- `POST /api/v1/auth/bootstrap` creates the one permitted owner and sets an HttpOnly session cookie.
- `POST /api/v1/auth/login` authenticates the owner.
- `POST /api/v1/auth/logout` revokes the current session and clears the cookie.
- `GET /api/v1/auth/me` returns the authenticated owner.
- `GET /api/v1/auth/status` reports whether an owner exists and whether first-owner bootstrap is available. It never returns the bootstrap secret.

Session cookies use HttpOnly, SameSite=Strict and the configured Secure flag. The API applies the existing Origin and Sec-Fetch-Site guard to cookie-authenticated requests. Login throttling remains five failed attempts per username/IP in a 15-minute window.

For localhost HTTP development only, configure `SESSION_COOKIE_SECURE=false`. Keep Secure enabled when the dashboard and API are served over HTTPS. Configure exact dashboard origins in `CORS_ORIGINS`.

## Devices

The Security Center lists owner-enrolled devices and their server-side enrollment status. Owners can revoke a device. Revoked devices are rejected by the signed agent gateway.

Device challenge-response remains cryptographic proof, not a persistent connected/online signal. The dashboard deliberately does not infer that a device is currently running merely because its enrollment status is active.

## Approvals

Approval creation is now restricted to actions classified by the action policy as `approval_required`. Unknown and denied actions cannot receive an approval.

An approval is:
- bound to the exact action, resource and canonical parameter digest;
- limited to 30–900 seconds;
- single-use;
- visible after expiry or consumption for audit purposes.

Approving a job only moves it through the existing authorization gate. It does not expand the Local Agent executor allowlist or authorize arbitrary shell, code, file mutation or deployment execution.

## Audit

AI chat completions and each governed AI tool invocation are written to the existing audit log. The dashboard combines these events with existing project, task and agent lifecycle events.

Audit details record agent, model and tool identity, not full conversation prompts or returned project data.

## API protection

The existing dependency name `require_api_key` is retained internally for compatibility with route imports, but it now resolves exclusively to `owner_required`. A browser-supplied `X-API-Key` is no longer accepted for business or AI routes. GitHub Intelligence routes also require the owner session.

Device-signed gateway endpoints remain authenticated by their Ed25519 device protocol rather than browser cookies.

## Explicit limitations

- This release does not install a native Windows Service.
- An active enrollment is not a live heartbeat or proof that the agent is currently connected.
- Approval records are not execution-time grants for write-capable Local Agent actions.
- No shell, arbitrary code, unrestricted filesystem or deployment execution is introduced.
