"""Bounded multi-agent workflow coordination. Agents advise; owners retain execution control."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, select
from sqlalchemy.orm import Session

from app.agent_plans import AgentPlan, AgentPlanStep, _execution_snapshot
from app.agent_jobs import AgentJob
from app.ai_orchestrator import provider
from app.database import Base, get_db
from app.identity import Owner, owner_required, now
from app.models import AuditLog

router = APIRouter(prefix="/api/v1/agent/workflows", tags=["workflow orchestration"])

ROLES = (
    ("goal_analyst", "Clarify the requested outcome and identify missing assumptions."),
    ("planner", "Review the existing plan structure, ordering and dependency readiness."),
    ("risk_reviewer", "Review policy decisions, risk and approval boundaries. Never weaken policy."),
    ("execution_monitor", "Assess actual execution state and blockers using only supplied telemetry."),
    ("result_verifier", "Verify what is evidenced as complete and identify remaining work."),
)
MAX_ROUNDS = 5
MAX_STEPS = 20
MAX_CONTEXT_BYTES = 24000
MAX_STAGE_TEXT = 1200


class WorkflowRun(Base):
    __tablename__ = "agent_workflow_runs"
    __table_args__ = (UniqueConstraint("plan_id", name="uq_agent_workflow_runs_plan_id"),)
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    plan_id = Column(String(36), ForeignKey("agent_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(24), nullable=False, default="completed")
    rounds = Column(Integer, nullable=False, default=0)
    result_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


class StageOutput(BaseModel):
    summary: str = Field(min_length=1, max_length=MAX_STAGE_TEXT)
    findings: list[str] = Field(default_factory=list, max_length=8)
    recommendation: str = Field(min_length=1, max_length=MAX_STAGE_TEXT)


def _load_run(run: WorkflowRun) -> dict[str, Any]:
    return {"workflow_id": run.id, "plan_id": run.plan_id, "status": run.status,
            "rounds": run.rounds, "max_rounds": MAX_ROUNDS,
            "stages": json.loads(run.result_json), "updated_at": run.updated_at}


def _plan_context(plan: AgentPlan, steps: list[AgentPlanStep], db: Session) -> dict[str, Any]:
    snapshot = _execution_snapshot(plan, steps, db)
    return {
        "goal": plan.goal[:4000], "summary": plan.summary[:2000],
        "plan_status": plan.status,
        "steps": [{
            "position": s.position, "title": s.title[:240], "description": s.description[:500],
            "action": s.action, "risk": s.risk, "policy": s.policy_decision,
            "dependencies": json.loads(s.dependencies_json), "status": s.status,
            "job_id": s.job_id,
        } for s in steps[:MAX_STEPS]],
        "execution": {
            "health": snapshot["health"], "progress_percent": snapshot["progress_percent"],
            "completed_steps": snapshot["completed_steps"], "failed_steps": snapshot["failed_steps"],
            "active_steps": snapshot["active_steps"],
        },
    }


def _run_agents(context: dict[str, Any]) -> list[dict[str, Any]]:
    encoded = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_CONTEXT_BYTES:
        raise HTTPException(413, "Workflow context exceeds the configured safety bound")
    results: list[dict[str, Any]] = []
    ai = provider()
    for role, mission in ROLES:
        prompt = (
            "You are one specialist in a governed multi-agent workflow. " + mission + "\n"
            "Use only the supplied JSON context and earlier specialist outputs. Return ONLY JSON with "
            "summary (string), findings (array of at most 8 strings), recommendation (string). "
            "Never claim execution without evidence. Never create jobs, retry, approve, dispatch, "
            "change policy, request secrets, or recommend bypassing owner approval. "
            "Keep each text field under 1200 characters.\n"
            + json.dumps({"context": context, "previous_agents": results}, ensure_ascii=False, separators=(",", ":"))
        )
        try:
            response = ai.chat([{"role": "system", "content": prompt}], False)
            raw = response.get("content")
            if not isinstance(raw, str) or len(raw) > 12000:
                raise ValueError("invalid bounded response")
            parsed = StageOutput.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as exc:
            raise HTTPException(502, f"Workflow specialist {role} returned an invalid response") from exc
        results.append({"role": role, **parsed.model_dump()})
    return results


@router.post("/{plan_id}/run")
def run_workflow(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan = db.scalar(select(AgentPlan).where(AgentPlan.id == plan_id, AgentPlan.owner_id == owner.id))
    if not plan:
        raise HTTPException(404, "Plan not found")
    existing = db.scalar(select(WorkflowRun).where(WorkflowRun.plan_id == plan.id).with_for_update())
    if existing and existing.status == "completed":
        return _load_run(existing)
    steps = db.scalars(select(AgentPlanStep).where(AgentPlanStep.plan_id == plan.id)
                       .order_by(AgentPlanStep.position)).all()
    if not steps or len(steps) > MAX_STEPS:
        raise HTTPException(409, "Workflow requires a valid plan containing 1 to 20 steps")
    for step in steps:
        deps = json.loads(step.dependencies_json)
        if any(not isinstance(dep, int) or dep < 0 or dep >= step.position for dep in deps):
            raise HTTPException(409, "Plan dependency graph is invalid; workflow stopped")
    context = _plan_context(plan, steps, db)
    stages = _run_agents(context)
    # Verification is advisory: no stage can mutate plans, jobs, approvals or policy.
    result = {"coordinator": "bounded_sequential", "stages": stages,
              "decision": "owner_review_required", "actions_taken": False,
              "execution_dispatched": False}
    if existing:
        existing.status = "completed"
        existing.rounds = len(stages)
        existing.result_json = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        existing.updated_at = now()
        run = existing
    else:
        run = WorkflowRun(plan_id=plan.id, owner_id=owner.id, status="completed",
                          rounds=len(stages), result_json=json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        db.add(run)
    db.add(AuditLog(action="agent.workflow.completed", resource_type="agent_workflow",
                    resource_id=plan.id, outcome="success",
                    details=json.dumps({"rounds": len(stages), "actions_taken": False}, separators=(",", ":"))))
    db.commit()
    db.refresh(run)
    return _load_run(run)


@router.get("/{plan_id}")
def get_workflow(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan = db.scalar(select(AgentPlan.id).where(AgentPlan.id == plan_id, AgentPlan.owner_id == owner.id))
    if not plan:
        raise HTTPException(404, "Plan not found")
    run = db.scalar(select(WorkflowRun).where(WorkflowRun.plan_id == plan_id))
    if not run:
        raise HTTPException(404, "Workflow has not been run")
    return _load_run(run)
