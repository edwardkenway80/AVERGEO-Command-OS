# Agent Governance (V0.2)

## Purpose
The policy registry is a decision layer, not an execution engine. It lets the orchestrator ask whether an action is permitted before any future tool or Local Agent is invoked.

## Decision classes
- **automatic**: narrowly scoped, read-only internal operations.
- **approval_required**: actions with file or external side effects. The policy endpoint only reports the requirement; it does not create or approve an execution request.
- **denied**: dangerous operations, privilege escalation, unrestricted shell execution, secret modification, destructive deletion, and unknown actions.

## API
Both endpoints require the current private API key:
- GET /api/v1/agent/policies
- POST /api/v1/agent/policies/evaluate

Example request:
```json
{"action":"deployment.run","resource":"production"}
```
The response is a policy decision only. No deployment, file access, shell command, or external write is performed.

## Important limitations
- This is not authentication or device enrollment.
- No agent execution endpoint exists in this release.
- Approval records, approver identity, expiry, replay protection, and parameter-bound approval tokens are not implemented yet.
- resource is informational and is not yet matched against an authorization scope.
- The existing browser API key remains a local/private bootstrap mechanism only.
