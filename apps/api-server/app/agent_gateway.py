"""Authenticated, non-executing Local Agent polling gateway."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint, delete, select, update, or_, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.identity import Device
from app.agent_jobs import AgentJob
from app.models import AuditLog

router = APIRouter(prefix="/api/v1/agent/gateway", tags=["local agent gateway"])
CLOCK_SKEW_SECONDS = 90
MAX_BODY_BYTES = 16 * 1024
NONCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{22,128}$")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AgentRequestNonce(Base):
    __tablename__ = "agent_request_nonces"
    __table_args__ = (UniqueConstraint("device_id", "nonce", name="uq_agent_nonce_device_nonce"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    device_id = Column(String(36), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True)
    nonce = Column(String(128), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


def _canonical_message(device_id: str, method: str, path: str, timestamp: int, nonce: str, body: bytes) -> bytes:
    fields: dict[str, Any] = {
        "body_sha256": hashlib.sha256(body).hexdigest(),
        "device_id": device_id,
        "method": method.upper(),
        "nonce": nonce,
        "path": path,
        "timestamp": timestamp,
        "version": 1,
    }
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _authenticate_and_consume(request: Request, body: bytes, db: Session) -> Device:
    device_id = request.headers.get("x-agent-device", "")
    timestamp_raw = request.headers.get("x-agent-timestamp", "")
    nonce = request.headers.get("x-agent-nonce", "")
    signature_raw = request.headers.get("x-agent-signature", "")
    if not device_id or len(device_id) > 36 or not timestamp_raw.isdecimal():
        raise HTTPException(401, "Missing or malformed agent authentication headers")
    if not NONCE_PATTERN.fullmatch(nonce):
        raise HTTPException(401, "Invalid agent nonce")
    if request.url.query or request.url.fragment:
        raise HTTPException(400, "Signed gateway requests cannot contain a query or fragment")
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(413, "Agent request body is too large")
    timestamp = int(timestamp_raw)
    current = int(time.time())
    if abs(current - timestamp) > CLOCK_SKEW_SECONDS:
        raise HTTPException(401, "Agent request timestamp is outside the accepted window")

    device = db.scalar(select(Device).where(Device.id == device_id, Device.status == "active"))
    if not device:
        raise HTTPException(401, "Active enrolled device not found")
    try:
        public_bytes = base64.b64decode(device.public_key, validate=True)
        public_key = Ed25519PublicKey.from_public_bytes(public_bytes)
        signature = base64.b64decode(signature_raw.encode("ascii"), altchars=b"-_", validate=True)
        public_key.verify(signature, _canonical_message(
            device_id, request.method, request.url.path, timestamp, nonce, body
        ))
    except (ValueError, UnicodeError, InvalidSignature):
        raise HTTPException(401, "Agent request signature is invalid")

    # The unique (device_id, nonce) constraint is the cross-worker replay barrier.
    # Delete expired rows in the same transaction; never rely on process memory.
    now_dt = utc_now()
    db.execute(delete(AgentRequestNonce).where(AgentRequestNonce.expires_at < now_dt))
    db.add(AgentRequestNonce(
        device_id=device_id,
        nonce=nonce,
        expires_at=datetime.fromtimestamp(timestamp + CLOCK_SKEW_SECONDS, timezone.utc),
    ))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Agent request nonce has already been used")
    return device


@router.post("/poll")
async def poll_agent(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    if request.method != "POST":
        raise HTTPException(405, "Only POST is supported")
    body = await request.body()
    device = _authenticate_and_consume(request, body, db)
    # Commit the nonce before interpreting the payload: even authenticated but
    # malformed requests must not be replayable.
    db.commit()
    try:
        payload = json.loads(body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(400, "Agent request body must be valid JSON")
    if not isinstance(payload, dict) or payload.get("protocol_version") != 1:
        raise HTTPException(422, "Unsupported agent polling payload")
    now_dt = utc_now()
    # Expired leases return to the queue. Claiming uses a conditional UPDATE,
    # so concurrent workers cannot lease the same job successfully.
    db.execute(update(AgentJob).where(
        AgentJob.status == "leased", AgentJob.lease_expires_at <= now_dt
    ).values(status="queued", lease_token_hash=None, lease_expires_at=None))
    candidates = db.scalars(select(AgentJob).where(
        AgentJob.status == "queued",
        or_(AgentJob.target_device_id.is_(None), AgentJob.target_device_id == device.id),
    ).order_by(AgentJob.created_at.asc()).limit(10)).all()
    leased = []
    for job in candidates:
        raw_lease = secrets.token_urlsafe(32)
        claimed = db.execute(update(AgentJob).where(
            AgentJob.id == job.id, AgentJob.status == "queued"
        ).values(
            status="leased",
            lease_token_hash=hashlib.sha256(raw_lease.encode()).hexdigest(),
            lease_expires_at=now_dt + timedelta(seconds=120),
            attempts=AgentJob.attempts + 1,
            updated_at=now_dt,
        ), execution_options={"synchronize_session": False})
        if claimed.rowcount == 1:
            leased.append({
                "job_id": job.id, "action": job.action, "resource": job.resource,
                "parameters": json.loads(job.parameters_json),
                "lease_token": raw_lease, "lease_expires_at": (now_dt + timedelta(seconds=120)).isoformat(),
            })
    db.add(AuditLog(action="agent.poll", resource_type="device", resource_id=device.id,
                    outcome="success", details=f"Authenticated poll; {len(leased)} job lease(s) issued."))
    db.commit()
    return {
        "protocol_version": 1,
        "device_id": device.id,
        "server_time": int(time.time()),
        "jobs": leased,
        "execution_enabled": False,
    }


@router.post("/complete")
async def complete_job(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    body = await request.body()
    device = _authenticate_and_consume(request, body, db)
    db.commit()  # nonce is consumed even when the completion payload is invalid
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(400, "Completion payload must be valid JSON")
    if not isinstance(payload, dict) or set(payload) != {"job_id", "lease_token"}:
        raise HTTPException(422, "Expected job_id and lease_token only")
    job_id, lease_token = payload.get("job_id"), payload.get("lease_token")
    if not isinstance(job_id, str) or not isinstance(lease_token, str) or len(lease_token) < 32:
        raise HTTPException(422, "Invalid completion credentials")
    token_hash = hashlib.sha256(lease_token.encode()).hexdigest()
    job = db.scalar(select(AgentJob).where(
        AgentJob.id == job_id,
        AgentJob.status == "leased",
        AgentJob.lease_token_hash == token_hash,
        AgentJob.lease_expires_at > utc_now(),
        or_(AgentJob.target_device_id.is_(None), AgentJob.target_device_id == device.id),
    ))
    if not job:
        raise HTTPException(409, "Job lease is invalid, expired, or belongs to another device")
    job.status = "completed"
    job.lease_token_hash = None
    job.lease_expires_at = None
    job.updated_at = utc_now()
    db.add(AuditLog(action="agent.job.acknowledged", resource_type="agent_job", resource_id=job.id,
                    outcome="success", details="Agent acknowledged receipt; no job code was executed."))
    db.commit()
    return {"job_id": job.id, "status": "completed", "executed": False}
