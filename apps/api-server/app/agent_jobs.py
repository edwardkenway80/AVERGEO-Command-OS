"""Durable owner-governed Local Agent job queue."""
from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, select, update
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.identity import Approval, Owner, owner_required, parameters_digest, now
from app.models import AuditLog
from app.agent_policy import evaluate_action

EXECUTABLE_ACTIONS = {"agent.health", "workspace.list"}
MAX_JOB_ATTEMPTS = 5

router = APIRouter(prefix="/api/v1/agent/jobs", tags=["agent jobs"])


class AgentJob(Base):
    __tablename__ = "agent_jobs"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    target_device_id = Column(String(36), ForeignKey("devices.id", ondelete="CASCADE"), nullable=True, index=True)
    action = Column(String(120), nullable=False)
    resource = Column(String(300), nullable=False)
    parameters_json = Column(Text, nullable=False)
    parameters_hash = Column(String(64), nullable=False)
    status = Column(String(30), nullable=False, default="pending_approval", index=True)
    approval_id = Column(String(36), ForeignKey("approvals.id", ondelete="SET NULL"), nullable=True)
    lease_token_hash = Column(String(64), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    leased_device_id = Column(String(36), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True, index=True)
    execution_started_at = Column(DateTime(timezone=True), nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    result_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


class JobCreate(BaseModel):
    action: str = Field(min_length=3, max_length=120)
    resource: str = Field(min_length=1, max_length=300)
    parameters: dict[str, Any] = Field(default_factory=dict)
    target_device_id: str | None = Field(default=None, max_length=36)


class JobAuthorize(BaseModel):
    approval_id: str = Field(min_length=36, max_length=36)


def _job_out(job: AgentJob) -> dict[str, Any]:
    return {
        "job_id": job.id, "action": job.action, "resource": job.resource,
        "parameters": json.loads(job.parameters_json), "status": job.status,
        "target_device_id": job.target_device_id, "approval_id": job.approval_id,
        "attempts": job.attempts, "result": json.loads(job.result_json) if job.result_json else None,
        "lease_expires_at": job.lease_expires_at,
        "leased_device_id": job.leased_device_id, "execution_started_at": job.execution_started_at,
        "created_at": job.created_at,
    }


@router.post("", status_code=201)
def create_job(data: JobCreate, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    policy = evaluate_action(data.action)
    if policy.decision == "denied":
        raise HTTPException(403, "This action is denied by agent policy")
    if data.target_device_id:
        from app.identity import Device
        device = db.scalar(select(Device).where(Device.id == data.target_device_id,
                                                Device.owner_id == owner.id, Device.status == "active"))
        if not device:
            raise HTTPException(404, "Active owner device not found")
    encoded = json.dumps(data.parameters, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    status = "queued" if policy.decision == "automatic" else "pending_approval"
    job = AgentJob(owner_id=owner.id, target_device_id=data.target_device_id,
                   action=data.action, resource=data.resource, parameters_json=encoded,
                   parameters_hash=parameters_digest(data.parameters), status=status)
    db.add(job)
    db.flush()
    db.add(AuditLog(action="agent.job.created", resource_type="agent_job", resource_id=job.id,
                    outcome="success", details=f"Policy decision: {policy.decision}"))
    db.commit()
    db.refresh(job)
    return _job_out(job)


@router.post("/{job_id}/authorize")
def authorize_job(job_id: str, data: JobAuthorize, owner: Owner = Depends(owner_required),
                  db: Session = Depends(get_db)):
    job = db.scalar(select(AgentJob).where(AgentJob.id == job_id, AgentJob.owner_id == owner.id))
    if not job:
        raise HTTPException(404, "Job not found")
    if job.status != "pending_approval":
        raise HTTPException(409, "Job is not awaiting approval")
    approval = db.scalar(select(Approval).where(
        Approval.id == data.approval_id, Approval.owner_id == owner.id,
        Approval.action == job.action, Approval.resource == job.resource,
        Approval.parameters_hash == job.parameters_hash,
        Approval.consumed_at.is_(None), Approval.expires_at > now(),
    ))
    if not approval:
        raise HTTPException(409, "Approval does not match this job, is expired, or was consumed")
    claimed = db.execute(update(Approval).where(
        Approval.id == approval.id, Approval.consumed_at.is_(None), Approval.expires_at > now()
    ).values(consumed_at=now()), execution_options={"synchronize_session": False})
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Approval has already been consumed")
    job.approval_id = approval.id
    job.status = "queued"
    job.updated_at = now()
    db.add(AuditLog(action="agent.job.authorized", resource_type="agent_job", resource_id=job.id,
                    outcome="success", details=f"Approval {approval.id} consumed for exact job parameters."))
    db.commit()
    db.refresh(job)
    return _job_out(job)


@router.get("")
def list_jobs(owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    jobs = db.scalars(select(AgentJob).where(AgentJob.owner_id == owner.id)
                      .order_by(AgentJob.created_at.desc()).limit(200)).all()
    return [_job_out(job) for job in jobs]

@router.get("/operations")
def operations(owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    jobs = db.scalars(select(AgentJob).where(AgentJob.owner_id == owner.id)).all()
    counts = {state: sum(1 for job in jobs if job.status == state)
              for state in ("pending_approval", "queued", "leased", "running", "succeeded", "failed")}
    return {"counts": counts, "total": len(jobs), "max_attempts": MAX_JOB_ATTEMPTS}


@router.post("/{job_id}/retry")
def retry_job(job_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    job = db.scalar(select(AgentJob).where(AgentJob.id == job_id, AgentJob.owner_id == owner.id))
    if not job:
        raise HTTPException(404, "Job not found")
    if job.status != "failed":
        raise HTTPException(409, "Only failed jobs can be retried")
    if job.action not in EXECUTABLE_ACTIONS:
        raise HTTPException(403, "This agent version cannot execute the job action")
    changed = db.execute(update(AgentJob).where(
        AgentJob.id == job.id, AgentJob.owner_id == owner.id, AgentJob.status == "failed"
    ).values(status="queued", attempts=0, result_json=None, lease_token_hash=None,
             lease_expires_at=None, leased_device_id=None, execution_started_at=None, updated_at=now()),
       execution_options={"synchronize_session": False})
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Job could not be retried")
    db.add(AuditLog(action="agent.job.retried", resource_type="agent_job", resource_id=job.id,
                    outcome="success", details="Owner manually requeued a failed read-only job."))
    db.commit()
    return {"job_id": job.id, "status": "queued", "attempts": 0}
