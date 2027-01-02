# V1.8 — Autonomous Workflow Orchestration

## Purpose
V1.8 coordinates a bounded five-specialist review around an existing owner-reviewed plan: goal analyst, planner, risk reviewer, execution monitor and result verifier. A sequential coordinator passes the bounded context and prior specialist outputs to each stage.

## Workflow contract
- Exactly five specialist rounds per successful run; no recursive agent loops.
- At most 20 plan steps and a bounded serialized context.
- Each specialist returns a validated, size-limited summary, findings and recommendation.
- Results are persisted per plan and repeated run requests return the stored result (idempotent).
- The workflow is owner-scoped and requires the existing HttpOnly owner session.
- Corrupt dependency references are rejected before specialist calls.

## Governance
- This stage is advisory orchestration, not autonomous execution.
- No jobs are created, leased, dispatched, retried or completed by the coordinator.
- No plan, approval, policy, device or job state is modified.
- Existing ActionPolicy and exact-parameter, expiring, single-use approvals remain authoritative.
- The Local Agent executable allowlist remains `agent.health` and `workspace.list`.
- AI output is untrusted and schema-validated; invalid responses stop the workflow.
- A completed workflow explicitly returns `actions_taken: false` and `execution_dispatched: false`.

## API
- `POST /api/v1/agent/workflows/{plan_id}/run` — run the five-stage review once.
- `GET /api/v1/agent/workflows/{plan_id}` — retrieve the persisted review.

The dashboard exposes **Run 5-agent review** inside Task Planner. The owner must still use the existing plan review, approval and advance controls for any permitted operation.
