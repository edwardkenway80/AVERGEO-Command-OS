"""Owner-reviewed AI task planning. Plans never execute actions directly."""
from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, select
from sqlalchemy.orm import Session

from app.agent_policy import evaluate_action
from app.agent_jobs import AgentJob
from app.ai_orchestrator import provider
from app.database import Base, get_db
from app.identity import Owner, owner_required, parameters_digest, now
from app.models import AuditLog

router = APIRouter(prefix="/api/v1/agent/plans", tags=["agent planning"])


class AgentPlan(Base):
    __tablename__ = "agent_plans"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    goal = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="draft", index=True)
    summary = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


class AgentPlanStep(Base):
    __tablename__ = "agent_plan_steps"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    plan_id = Column(String(36), ForeignKey("agent_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    title = Column(String(240), nullable=False)
    description = Column(Text, nullable=False, default="")
    action = Column(String(120), nullable=False)
    resource = Column(String(300), nullable=False)
    parameters_json = Column(Text, nullable=False, default="{}")
    dependencies_json = Column(Text, nullable=False, default="[]")
    estimated_minutes = Column(Integer, nullable=False, default=15)
    impact = Column(String(16), nullable=False)
    risk = Column(String(16), nullable=False)
    policy_decision = Column(String(24), nullable=False)
    policy_reason = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="planned")
    job_id = Column(String(36), ForeignKey("agent_jobs.id", ondelete="SET NULL"), nullable=True)


class PlanDraft(BaseModel):
    goal: str = Field(min_length=8, max_length=4000)


class PlanStepDraft(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    description: str = Field(default="", max_length=2000)
    action: str = Field(min_length=3, max_length=120)
    resource: str = Field(min_length=1, max_length=300)
    parameters: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[int] = Field(default_factory=list, max_length=20)
    estimated_minutes: int = Field(ge=1, le=1440)
    impact: str = Field(pattern="^(low|medium|high)$")
    risk: str = Field(pattern="^(low|medium|high|critical)$")


class PlanModel(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    steps: list[PlanStepDraft] = Field(min_length=1, max_length=20)


def _out(plan: AgentPlan, steps: list[AgentPlanStep]) -> dict[str, Any]:
    return {
        "plan_id": plan.id, "goal": plan.goal, "summary": plan.summary,
        "status": plan.status, "created_at": plan.created_at,
        "steps": [{
            "step_id": s.id, "position": s.position, "title": s.title,
            "description": s.description, "action": s.action, "resource": s.resource,
            "parameters": json.loads(s.parameters_json),
            "dependencies": json.loads(s.dependencies_json),
            "estimated_minutes": s.estimated_minutes, "impact": s.impact,
            "risk": s.risk, "policy_decision": s.policy_decision,
            "policy_reason": s.policy_reason, "status": s.status, "job_id": s.job_id,
        } for s in steps],
    }


def _get_plan(plan_id: str, owner: Owner, db: Session) -> tuple[AgentPlan, list[AgentPlanStep]]:
    plan = db.scalar(select(AgentPlan).where(AgentPlan.id == plan_id, AgentPlan.owner_id == owner.id))
    if not plan:
        raise HTTPException(404, "Plan not found")
    steps = db.scalars(select(AgentPlanStep).where(AgentPlanStep.plan_id == plan.id)
                       .order_by(AgentPlanStep.position)).all()
    lifecycle = {"pending_approval": "awaiting_approval", "queued": "queued", "leased": "leased", "running": "running", "succeeded": "succeeded", "failed": "failed", "cancelled": "cancelled"}
    for step in steps:
        if step.job_id:
            job = db.get(AgentJob, step.job_id)
            if job and job.status in lifecycle:
                step.status = lifecycle[job.status]
    return plan, steps


@router.post("/draft", status_code=201)
def draft_plan(data: PlanDraft, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    ai = provider()
    system = """You are a cautious task planner for a private agent system. Return ONLY valid JSON with keys summary and steps.
Each step must have title, description, action, resource, parameters object, dependencies (zero-based indices of earlier steps only), estimated_minutes (1..1440), impact (low|medium|high), risk (low|medium|high|critical).
Use only these action identifiers when relevant: project.list, task.list, audit.list, system.health, agent.health, workspace.list, file.read, file.write, external.write, deployment.run, secret.modify, permission.escalate, shell.execute, resource.delete.
Do not claim execution. Never invent credentials or paths. Unknown actions are not allowed. Prefer planning and read-only checks. Keep the plan to at most 20 steps."""
    try:
        message = ai.chat([{"role": "system", "content": system},
                           {"role": "user", "content": data.goal}], False)
        raw = message.get("content")
        if not isinstance(raw, str):
            raise ValueError("AI response has no text content")
        parsed = PlanModel.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as exc:
        raise HTTPException(502, "AI planner returned an invalid plan. Retry or refine the goal.") from exc

    plan = AgentPlan(owner_id=owner.id, goal=data.goal, summary=parsed.summary, status="draft")
    db.add(plan)
    db.flush()
    saved: list[AgentPlanStep] = []
    for index, item in enumerate(parsed.steps):
        if any(dep < 0 or dep >= index for dep in item.dependencies) or len(set(item.dependencies)) != len(item.dependencies):
            db.rollback()
            raise HTTPException(502, "AI planner returned an invalid dependency graph.")
        encoded_parameters = json.dumps(item.parameters, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        if len(encoded_parameters.encode("utf-8")) > 8192:
            db.rollback()
            raise HTTPException(502, "AI planner returned oversized step parameters.")
        policy = evaluate_action(item.action)
        step = AgentPlanStep(
            plan_id=plan.id, position=index, title=item.title, description=item.description,
            action=item.action, resource=item.resource,
            parameters_json=encoded_parameters,
            dependencies_json=json.dumps(item.dependencies), estimated_minutes=item.estimated_minutes,
            impact=item.impact, risk=item.risk, policy_decision=policy.decision,
            policy_reason=policy.reason, status="blocked" if policy.decision == "denied" else "planned",
        )
        db.add(step)
        saved.append(step)
    db.add(AuditLog(action="agent.plan.drafted", resource_type="agent_plan", resource_id=plan.id,
                    outcome="success", details=json.dumps({"steps": len(saved)}, separators=(",", ":"))))
    db.commit()
    db.refresh(plan)
    for step in saved:
        db.refresh(step)
    return _out(plan, saved)


@router.get("")
def list_plans(owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plans = db.scalars(select(AgentPlan).where(AgentPlan.owner_id == owner.id)
                       .order_by(AgentPlan.created_at.desc()).limit(50)).all()
    return [_out(plan, db.scalars(select(AgentPlanStep).where(AgentPlanStep.plan_id == plan.id)
                                  .order_by(AgentPlanStep.position)).all()) for plan in plans]


@router.get("/{plan_id}")
def get_plan(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan, steps = _get_plan(plan_id, owner, db)
    return _out(plan, steps)


@router.post("/{plan_id}/approve")
def approve_plan(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan, steps = _get_plan(plan_id, owner, db)
    if plan.status != "draft":
        raise HTTPException(409, "Only draft plans can be approved")
    # Plan approval authorizes only the reviewed plan structure. It is NOT an execution approval.
    for step in steps:
        if step.policy_decision == "denied":
            step.status = "blocked"
            continue
        dependencies = json.loads(step.dependencies_json)
        if any(steps[index].policy_decision == "denied" for index in dependencies):
            step.status = "blocked"
            continue
        if dependencies:
            step.status = "waiting_dependency"
            continue
        params = json.loads(step.parameters_json)
        encoded = json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        job_status = "queued" if step.policy_decision == "automatic" else "pending_approval"
        job = AgentJob(owner_id=owner.id, action=step.action, resource=step.resource,
                       parameters_json=encoded, parameters_hash=parameters_digest(params), status=job_status)
        db.add(job)
        db.flush()
        step.job_id = job.id
        step.status = "queued" if job_status == "queued" else "awaiting_approval"
    plan.status = "approved"
    plan.updated_at = now()
    db.add(AuditLog(action="agent.plan.approved", resource_type="agent_plan", resource_id=plan.id,
                    outcome="success", details="Owner approved the plan structure; sensitive steps still require exact-bound individual approvals."))
    db.commit()
    return _out(plan, steps)


@router.post("/{plan_id}/advance")
def advance_plan(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan, steps = _get_plan(plan_id, owner, db)
    if plan.status != "approved":
        raise HTTPException(409, "Only approved plans can advance")
    queued = 0
    for step in steps:
        if step.status != "waiting_dependency":
            continue
        ready = True
        for index in json.loads(step.dependencies_json):
            predecessor = steps[index]
            predecessor_job = db.get(AgentJob, predecessor.job_id) if predecessor.job_id else None
            if not predecessor_job or predecessor_job.status != "succeeded":
                ready = False
                break
        if not ready:
            continue
        params = json.loads(step.parameters_json)
        encoded = json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        job_status = "queued" if step.policy_decision == "automatic" else "pending_approval"
        job = AgentJob(owner_id=owner.id, action=step.action, resource=step.resource,
                       parameters_json=encoded, parameters_hash=parameters_digest(params), status=job_status)
        db.add(job)
        db.flush()
        step.job_id = job.id
        step.status = "queued" if job_status == "queued" else "awaiting_approval"
        queued += 1
    db.add(AuditLog(action="agent.plan.advanced", resource_type="agent_plan", resource_id=plan.id,
                    outcome="success", details=f"Owner advanced {queued} dependency-ready steps."))
    db.commit()
    return {"plan_id": plan.id, "queued_steps": queued, "plan": _out(plan, steps)}




class RecoveryRecommendation(BaseModel):
    step_position: int = Field(ge=0, le=19)
    recommendation: str = Field(min_length=3, max_length=500)
    next_action: str = Field(pattern="^(inspect|retry_existing_job|revise_plan|request_owner_approval)$")
    retry_job_id: str | None = Field(default=None, max_length=36)


class ExecutionAnalysis(BaseModel):
    assessment: str = Field(min_length=1, max_length=2000)
    bottlenecks: list[str] = Field(default_factory=list, max_length=10)
    recommendations: list[RecoveryRecommendation] = Field(default_factory=list, max_length=10)


def _execution_snapshot(plan: AgentPlan, steps: list[AgentPlanStep], db: Session) -> dict[str, Any]:
    records = []
    counts: dict[str, int] = {}
    failed = []
    active = []
    total_minutes = 0
    for step in steps:
        total_minutes += step.estimated_minutes
        job = db.get(AgentJob, step.job_id) if step.job_id else None
        status = step.status
        counts[status] = counts.get(status, 0) + 1
        result = json.loads(job.result_json) if job and job.result_json else None
        item = {
            "step_id": step.id, "position": step.position, "title": step.title,
            "action": step.action, "risk": step.risk, "policy_decision": step.policy_decision,
            "status": status, "job_id": step.job_id, "attempts": job.attempts if job else 0,
            "result": result,
        }
        records.append(item)
        if status == "failed":
            failed.append(item)
        if status in {"queued", "leased", "running", "awaiting_approval", "waiting_dependency"}:
            active.append(item)
    terminal = sum(counts.get(s, 0) for s in ("succeeded", "failed", "blocked", "cancelled"))
    completed = counts.get("succeeded", 0)
    return {
        "plan_id": plan.id, "plan_status": plan.status,
        "total_steps": len(steps), "completed_steps": completed,
        "failed_steps": len(failed), "active_steps": len(active),
        "progress_percent": round(completed * 100 / len(steps)) if steps else 0,
        "estimated_total_minutes": total_minutes,
        "step_counts": counts, "failed": failed, "active": active,
        "steps": records,
        "health": "failed" if failed else ("completed" if terminal == len(steps) and completed == len(steps)
                   else ("active" if active else "needs_review")),
    }


@router.get("/{plan_id}/monitor")
def monitor_plan(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan, steps = _get_plan(plan_id, owner, db)
    return _execution_snapshot(plan, steps, db)


@router.post("/{plan_id}/analyze")
def analyze_execution(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan, steps = _get_plan(plan_id, owner, db)
    snapshot = _execution_snapshot(plan, steps, db)
    # Only bounded operational metadata and validated job results are sent to the configured provider.
    safe_steps = []
    for item in snapshot["steps"]:
        result = item["result"]
        safe_result = None
        if isinstance(result, dict):
            safe_result = {key: str(result[key])[:500] for key in ("error", "message", "status", "version", "count")
                           if key in result and isinstance(result[key], (str, int, float, bool))}
        safe_steps.append({
            "position": item["position"], "title": item["title"], "action": item["action"],
            "risk": item["risk"], "policy_decision": item["policy_decision"],
            "status": item["status"], "attempts": item["attempts"],
            "result": safe_result, "job_id": item["job_id"],
        })
    system = """You are an execution analyst for a private agent system. Analyze only the supplied execution snapshot.
Return ONLY JSON with assessment (string), bottlenecks (array of strings), recommendations (array).
Each recommendation has step_position (zero-based), recommendation (string), next_action (inspect|retry_existing_job|revise_plan|request_owner_approval), retry_job_id (string or null).
Never claim a task succeeded unless its status is succeeded. Never suggest bypassing policy or approvals.
Only recommend retry_existing_job for a failed read-only action that is explicitly shown in the snapshot. Do not execute, queue, retry, approve, or modify anything.
Do not invent devices, files, credentials, or results. Keep recommendations concise and bounded to 10."""
    try:
        response = provider().chat([
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps({
                "goal": plan.goal, "summary": plan.summary,
                "plan_status": plan.status, "steps": safe_steps,
            }, ensure_ascii=False, separators=(",", ":"))},
        ], False)
        raw = response.get("content")
        if not isinstance(raw, str):
            raise ValueError("AI response has no text content")
        analysis = ExecutionAnalysis.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as exc:
        raise HTTPException(502, "Execution analyst returned an invalid response. Retry the analysis.") from exc

    validated = []
    for recommendation in analysis.recommendations:
        item = recommendation.model_dump()
        if item["step_position"] >= len(steps):
            continue
        step = steps[item["step_position"]]
        job = db.get(AgentJob, step.job_id) if step.job_id else None
        if item["next_action"] == "retry_existing_job":
            if (not job or job.status != "failed" or job.action not in {"agent.health", "workspace.list"}
                    or item["retry_job_id"] != job.id):
                item["next_action"] = "inspect"
                item["retry_job_id"] = None
        else:
            item["retry_job_id"] = None
        validated.append(item)
    db.add(AuditLog(action="agent.plan.execution_analyzed", resource_type="agent_plan",
                    resource_id=plan.id, outcome="success",
                    details=f"Generated {len(validated)} advisory execution recommendation(s); no actions taken."))
    db.commit()
    return {"plan_id": plan.id, "snapshot": snapshot,
            "analysis": {"assessment": analysis.assessment,
                         "bottlenecks": analysis.bottlenecks,
                         "recommendations": validated},
            "actions_taken": False}
\n@router.post("/{plan_id}/cancel")
def cancel_plan(plan_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    plan, steps = _get_plan(plan_id, owner, db)
    if plan.status not in {"draft", "approved"}:
        raise HTTPException(409, "Plan can no longer be cancelled")
    plan.status = "cancelled"
    plan.updated_at = now()
    for step in steps:
        if step.status in {"planned", "queued", "awaiting_approval", "waiting_dependency"}:
            step.status = "cancelled"
            if step.job_id:
                job = db.get(AgentJob, step.job_id)
                if job and job.status in {"queued", "pending_approval"}:
                    job.status = "cancelled"
    db.add(AuditLog(action="agent.plan.cancelled", resource_type="agent_plan", resource_id=plan.id,
                    outcome="success", details="Owner cancelled plan; unleased jobs were cancelled."))
    db.commit()
    return _out(plan, steps)
