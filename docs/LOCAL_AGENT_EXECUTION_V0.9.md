# V0.9 — Local Agent Execution Runtime

## Executable capabilities

This release enables only two fixed, read-only actions:

- `agent.health`: reports local agent health and registered capability names.
- `workspace.list`: returns names and entry types under an explicitly configured workspace root.

The executor accepts a strict JSON job envelope. It never evaluates commands, imports arbitrary modules, starts subprocesses, or accepts arbitrary filesystem paths. Workspace roots are configured by name. Parent traversal, absolute paths, and symlink escapes are denied. Result serialization is bounded to 8 KiB.

## Job lifecycle

1. The enrolled device polls over the existing Ed25519-signed outbound gateway.
2. The server leases only `agent.health` and `workspace.list` jobs.
3. The lease is bound to the exact enrolled device and expires after 120 seconds.
4. The device submits a signed `/start` transition.
5. The device submits a signed `/result` envelope. The server validates the action-specific result schema, size, lease token, expiry, and device binding before recording `succeeded` or `failed`.
6. A second result submission cannot change the terminal state.

## Deliberately not executable

Approval-required actions (`file.read`, `file.write`, `external.write`, `deployment.run`) are not dispatched by V0.9, even after queue authorization. V0.8 consumes an approval when a job is authorized; that record is not yet a device-bound, execution-time grant. Do not treat queue authorization as sufficient permission for a local side effect.

Denied actions remain denied, including `shell.execute`, `secret.modify`, `permission.escalate`, and `resource.delete`.

## Migration and tests

Apply Alembic revision `0007_agent_execution_runtime` after `0006_agent_jobs`. It adds lease-device binding and execution-start metadata.

CI covers backend API lifecycle and validation, dashboard build, and local-agent capability/executor tests.

## Remaining integration work

The executor and signed gateway lifecycle are implemented as separate boundaries. A supervised Windows polling service that invokes the executor and submits results is intentionally deferred; V0.9 does not claim unattended end-to-end execution on the user's workstation.
