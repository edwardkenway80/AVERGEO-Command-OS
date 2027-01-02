# AVERGEO Local Agent — V1.1

V1.1 adds a supervised, outbound-only Windows runner that connects the existing Ed25519 gateway to the restricted V0.9 executor.

## Supported capabilities

Only `agent.health` and `workspace.list` are executable. Jobs are structured JSON; no shell, subprocess, arbitrary Python, file writes, deletes, file-content reads, deployments, or external writes are exposed.

## Windows installation

Use Python 3.12 on Windows 11.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Create an enrollment token from the authenticated owner interface/API. It expires after ten minutes and is single-use. Then enroll the device:

```powershell
avergeo-agent enroll --server https://your-private-api.example --token "<one-time-token>" --name "Windows Workstation" --workspace avergeo="D:\\AVERGEO\\Projects"
```

For local development only, loopback HTTP is accepted, for example `http://127.0.0.1:8000`. Remote servers must use HTTPS with normal certificate validation. Add only individual project directories to the workspace allowlist; never add a drive root or the full user profile.

The command creates:
- A 32-byte Ed25519 device key protected by Windows DPAPI for the current Windows user.
- A non-secret JSON configuration file.
- A SQLite execution journal. Lease tokens stored in the journal are DPAPI-protected.

Start the supervised runner:

```powershell
avergeo-agent run
```

The runner is a foreground console daemon in this release. It initiates outbound HTTPS requests only; it opens no inbound port. It can be hosted under the same Windows user account using Task Scheduler (At log on). Do not run it as LocalSystem unless the device key is re-enrolled for that service identity, because DPAPI user scope is account-specific. A native Windows Service installer is deferred until service-account/key provisioning is implemented.

## Runtime behavior

- Signed `poll`, `start`, and `result` requests use the V0.6 Ed25519 canonical request format.
- HTTPS certificate validation is left enabled; only loopback development may use HTTP.
- The runner processes jobs serially and uses bounded exponential backoff with jitter.
- It refuses jobs with less than 15 seconds remaining on the lease.
- The SQLite journal records a job before execution. If the process restarts after reservation, the job is reported as interrupted and is never executed again.
- A failed result submission is retained and retried with the same payload and lease token. Lease re-delivery uses the durable cached result rather than running the capability again.
- Revoked devices are rejected by the gateway; the runner does not bypass server authentication.

## Limits and safety

- No approval-required action is executable in V1.1. The only executable actions remain `agent.health` and `workspace.list`.
- The runner is not a general-purpose remote command agent.
- No secret values or lease tokens are printed to logs.
- The console runner is supervised by its process/Task Scheduler; no privileged Windows Service installation is included.
- Owner-session authentication and device controls remain in the dashboard roadmap.

## Tests

```powershell
pytest -q
```
