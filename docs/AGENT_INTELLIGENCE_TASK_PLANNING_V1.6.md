# V1.6 — Agent Intelligence & Task Planning

## Purpose
V1.6 adds an owner-reviewed planning layer between natural-language goals and the existing governed job queue. The planner proposes bounded steps, dependencies, effort, impact and risk. It does not execute work.

## Workflow
1. The owner submits a goal to `POST /api/v1/agent/plans/draft`.
2. The configured OpenAI-compatible provider returns a strict JSON plan (maximum 20 steps).
3. The API validates the plan schema and dependency graph. Dependencies may refer only to earlier steps.
4. Every proposed action is re-evaluated by the existing server-side ActionPolicy. Unknown actions are denied.
5. The owner reviews the immutable draft and approves the plan structure.
6. Approval queues only dependency-free steps. Steps requiring approval become jobs in `pending_approval`; they still need a separate exact-parameter approval through the existing approval flow.
7. Dependent steps remain `waiting_dependency`. The owner can request advancement; only steps whose predecessors have succeeded are queued.
8. The Local Agent still enforces its unchanged executable allowlist.

## API
- `POST /api/v1/agent/plans/draft` — generate and persist a draft.
- `GET /api/v1/agent/plans` — list owner plans.
- `GET /api/v1/agent/plans/{plan_id}` — inspect a plan.
- `POST /api/v1/agent/plans/{plan_id}/approve` — approve plan structure, not sensitive execution.
- `POST /api/v1/agent/plans/{plan_id}/advance` — queue dependency-ready steps after predecessors succeed.
- `POST /api/v1/agent/plans/{plan_id}/cancel` — cancel a draft or unleased work.

## Step states
- `planned`: awaiting owner plan review.
- `blocked`: action denied by policy or dependency on a denied step.
- `queued`: automatic-policy job queued.
- `awaiting_approval`: a separate exact-bound action approval is required.
- `waiting_dependency`: predecessor steps must succeed first.
- `leased`, `running`, `succeeded`, `failed`: reflected from the existing job lifecycle.
- `cancelled`: owner cancelled unleased work.

## Risk and governance
Risk and impact are planning estimates, not authorization signals. The server independently evaluates each action. Plan approval never consumes an Approval record, changes policy, expands device capabilities or bypasses the executor. The current Local Agent remains limited to `agent.health` and `workspace.list`; approval-required and denied actions are not executable by this agent version.

## Data and migration
Revision `0009_agent_plans` creates `agent_plans` and `agent_plan_steps`. Plans are owner-scoped. The plan records and step order are retained for auditability; no plan content is sent to a device unless a governed job is created through the existing queue.

## Limitations
- AI-generated estimates may be inaccurate and require owner review.
- Dependency advancement is owner-triggered in this release.
- No automatic execution of plans, arbitrary shell, arbitrary code, unrestricted file access, deployment, or external writes.
- Sensitive steps require a separately created approval matching exact action, resource and parameters.
