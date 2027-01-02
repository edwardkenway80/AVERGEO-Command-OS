# V1.7 — Agent Execution Intelligence

## Purpose
V1.7 adds visibility and advisory recovery analysis to owner-approved plans. It does not add new Local Agent capabilities and does not execute AI recommendations.

## Execution monitoring
- `GET /api/v1/agent/plans/{plan_id}/monitor` returns plan progress, successful/failed/active step counts, estimated total effort, current step states, and failed job result summaries.
- Progress percentage counts successful steps only.
- Plan state is derived from the existing job records; the monitor does not alter job state.

## AI execution analysis
- `POST /api/v1/agent/plans/{plan_id}/analyze` sends bounded plan and execution metadata to the configured AI provider.
- Result summaries are minimized to a small allowlist of operational fields (error, message, status, version, count) and bounded in length.
- The provider returns an assessment, bottlenecks and recovery recommendations.
- The API validates recommendation positions and verifies any proposed retry against the exact failed job, its current state and the Local Agent read-only executable allowlist.
- Unverified retry recommendations are downgraded to inspection advice.
- The endpoint returns `actions_taken: false`; analysis itself never changes jobs or plans.

## Owner-controlled recovery
- The dashboard can show a retry control only for a recommendation validated against a failed `agent.health` or `workspace.list` job.
- Clicking retry calls the existing owner-only job retry endpoint. That endpoint rechecks failed state and executable action.
- No automatic retry, plan rewrite, approval, queueing, deployment, external write, shell or arbitrary code execution is introduced.

## Dashboard
The Task Planner now includes:
- execution health and progress,
- successful, failed and active/waiting step counts,
- estimated total plan effort,
- AI assessment and bottlenecks,
- validated recovery recommendations,
- explicit owner-triggered retry for eligible read-only failed jobs.

## Security boundaries
- Existing ActionPolicy remains authoritative.
- Sensitive actions still require the existing exact-parameter Approval workflow.
- Local Agent executable actions remain `agent.health` and `workspace.list`.
- AI recommendations are advisory, not authorization.
- No database migration is required for V1.7.
