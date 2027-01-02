"""Signed Local Agent gateway with a narrow execution lifecycle."""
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
from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint, delete, select, update, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.identity import Device
from app.agent_jobs import AgentJob
from app.models import AuditLog

router = APIRouter(prefix="/api/v1/agent/gateway", tags=["local agent gateway"])
CLOCK_SKEW_SECONDS = 90
MAX_BODY_BYTES = 16 * 1024
MAX_RESULT_BYTES = 8 * 1024
NONCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{22,128}$")
EXECUTABLE_ACTIONS = frozenset({"agent.health", "workspace.list"})
MAX_JOB_ATTEMPTS = 5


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
    if abs(int(time.time()) - timestamp) > CLOCK_SKEW_SECONDS:
        raise HTTPException(401, "Agent request timestamp is outside the accepted window")

    device = db.scalar(select(Device).where(Device.id == device_id, Device.status == "active"))
    if not device:
        raise HTTPException(401, "Active enrolled device not found")
    try:
        public_bytes = base64.b64decode(device.public_key, validate=True)
        signature = base64.b64decode(signature_raw.encode("ascii"), altchars=b"-_", validate=True)
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(
            signature, _canonical_message(device_id, request.method, request.url.path, timestamp, nonce, body)
        )
    except (ValueError, UnicodeError, InvalidSignature):
        raise HTTPException(401, "Agent request signature is invalid")

    now_dt = utc_now()
    device.last_seen_at = now_dt
    device.last_ip = request.client.host if request.client else None
    db.execute(delete(AgentRequestNonce).where(AgentRequestNonce.expires_at < now_dt))
    db.add(AgentRequestNonce(
        device_id=device_id, nonce=nonce,
        expires_at=datetime.fromtimestamp(timestamp + CLOCK_SKEW_SECONDS, timezone.utc),
    ))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Agent request nonce has already been used")
    return device


async def _authenticated_payload(request: Request, db: Session) -> tuple[Device, dict[str, Any]]:
    chunks = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            raise HTTPException(413, "Agent request body is too large")
        chunks.append(chunk)
    body = b"".join(chunks)
    device = _authenticate_and_consume(request, body, db)
    db.commit()  # consume nonce even when subsequent payload validation fails
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(400, "Agent request body must be valid JSON")
    if not isinstance(payload, dict):
        raise HTTPException(422, "Agent request body must be an object")
    return device, payload


def _lease_job(db: Session, device: Device, payload: dict[str, Any]) -> AgentJob:
    if set(payload) != {"job_id", "lease_token"}:
        raise HTTPException(422, "Expected job_id and lease_token only")
    job_id, lease_token = payload.get("job_id"), payload.get("lease_token")
    if not isinstance(job_id, str) or not isinstance(lease_token, str) or len(lease_token) < 32:
        raise HTTPException(422, "Invalid job lease credentials")
    job = db.scalar(select(AgentJob).where(
        AgentJob.id == job_id,
        AgentJob.lease_token_hash == hashlib.sha256(lease_token.encode()).hexdigest(),
        AgentJob.lease_expires_at > utc_now(),
        AgentJob.leased_device_id == device.id,
    ))
    if not job:
        raise HTTPException(409, "Job lease is invalid, expired, or belongs to another device")
    return job


def _validate_result(action: str, status: Any, result: Any) -> dict[str, Any]:
    if status not in {"succeeded", "failed"} or not isinstance(result, dict):
        raise HTTPException(422, "Invalid execution result envelope")
    if status == "failed":
        if set(result) != {"error", "message"} or not all(isinstance(result[k], str) and len(result[k]) <= 160 for k in result):
            raise HTTPException(422, "Failure result schema is invalid")
    elif action == "agent.health":
        if set(result) != {"status", "capabilities"} or result["status"] != "ok":
            raise HTTPException(422, "Health result schema is invalid")
        if not isinstance(result["capabilities"], list) or len(result["capabilities"]) > 16:
            raise HTTPException(422, "Health capabilities result is invalid")
        if not all(isinstance(item, str) and len(item) <= 80 for item in result["capabilities"]):
            raise HTTPException(422, "Health capabilities result is invalid")
    elif action == "workspace.list":
        if set(result) != {"root", "path", "entries"}:
            raise HTTPException(422, "Workspace listing result schema is invalid")
        if not isinstance(result["root"], str) or len(result["root"]) > 80:
            raise HTTPException(422, "Workspace root result is invalid")
        if not isinstance(result["path"], str) or len(result["path"]) > 500:
            raise HTTPException(422, "Workspace path result is invalid")
        entries = result["entries"]
        if not isinstance(entries, list) or len(entries) > 500:
            raise HTTPException(422, "Workspace listing result is too large")
        for entry in entries:
            if (not isinstance(entry, dict) or set(entry) != {"name", "kind"}
                    or not isinstance(entry["name"], str) or len(entry["name"]) > 255
                    or entry["kind"] not in {"file", "directory"}):
                raise HTTPException(422, "Workspace entry schema is invalid")
    else:
        raise HTTPException(403, "This action is not executable by this agent version")
    try:
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        raise HTTPException(422, "Execution result is not valid JSON")
    if len(encoded.encode("utf-8")) > MAX_RESULT_BYTES:
        raise HTTPException(413, "Execution result exceeds the configured limit")
    return result


@router.post("/heartbeat")
async def agent_heartbeat(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    device, payload = await _authenticated_payload(request, db)
    if set(payload) != {"protocol_version", "agent_version", "status", "capabilities"}:
        raise HTTPException(422, "Invalid heartbeat payload")
    version, status, capabilities = payload["agent_version"], payload["status"], payload["capabilities"]
    if (payload["protocol_version"] != 1 or not isinstance(version, str)
            or not re.fullmatch(r"[0-9A-Za-z.+_-]{1,40}", version)
            or not isinstance(status, str) or status not in {"running", "degraded"}
            or not isinstance(capabilities, list)
            or len(capabilities) > 16 or not all(isinstance(x, str) and x in EXECUTABLE_ACTIONS for x in capabilities)):
        raise HTTPException(422, "Heartbeat fields are invalid")
    device.agent_version = version
    device.agent_status = status
    device.capabilities_json = json.dumps(capabilities, separators=(",", ":"))
    db.add(AuditLog(action="agent.heartbeat", resource_type="device", resource_id=device.id,
                    outcome="success", details=f"Agent {version} reported {status}; {len(capabilities)} capability identifier(s)."))
    db.commit()
    return {"device_id": device.id, "status": "accepted", "server_time": int(time.time())}


@router.post("/poll")
async def poll_agent(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    device, payload = await _authenticated_payload(request, db)
    if set(payload) != {"protocol_version"} or payload.get("protocol_version") != 1:
        raise HTTPException(422, "Unsupported agent polling payload")
    now_dt = utc_now()
    exhausted = db.execute(update(AgentJob).where(
        AgentJob.status.in_(["leased", "running"]), AgentJob.lease_expires_at <= now_dt,
        AgentJob.attempts >= MAX_JOB_ATTEMPTS,
    ).values(status="failed", lease_token_hash=None, lease_expires_at=None,
             leased_device_id=None, execution_started_at=None,
             result_json=json.dumps({"error": "LeaseAttemptsExhausted",
                                     "message": "The job exceeded its maximum lease attempts."})))
    requeued = db.execute(update(AgentJob).where(
        AgentJob.status.in_(["leased", "running"]), AgentJob.lease_expires_at <= now_dt,
        AgentJob.attempts < MAX_JOB_ATTEMPTS,
    ).values(status="queued", lease_token_hash=None, lease_expires_at=None,
             leased_device_id=None, execution_started_at=None))
    if exhausted.rowcount or requeued.rowcount:
        db.add(AuditLog(action="agent.jobs.lease_recovery", resource_type="agent_queue",
                        outcome="success",
                        details=f"Requeued {requeued.rowcount}; moved {exhausted.rowcount} to failed after {MAX_JOB_ATTEMPTS} lease attempts."))
    candidates = db.scalars(select(AgentJob).where(
        AgentJob.status == "queued",
        AgentJob.action.in_(EXECUTABLE_ACTIONS),
        or_(AgentJob.target_device_id.is_(None), AgentJob.target_device_id == device.id),
    ).order_by(AgentJob.created_at.asc()).limit(10)).all()
    leased = []
    for job in candidates:
        raw_lease = secrets.token_urlsafe(32)
        expires = now_dt + timedelta(seconds=120)
        claimed = db.execute(update(AgentJob).where(
            AgentJob.id == job.id, AgentJob.status == "queued",
            AgentJob.action.in_(EXECUTABLE_ACTIONS),
            or_(AgentJob.target_device_id.is_(None), AgentJob.target_device_id == device.id),
        ).values(
            status="leased", lease_token_hash=hashlib.sha256(raw_lease.encode()).hexdigest(),
            lease_expires_at=expires, leased_device_id=device.id,
            execution_started_at=None, attempts=AgentJob.attempts + 1, updated_at=now_dt,
        ), execution_options={"synchronize_session": False})
        if claimed.rowcount == 1:
            leased.append({
                "job_id": job.id, "action": job.action, "resource": job.resource,
                "parameters": json.loads(job.parameters_json),
                "lease_token": raw_lease, "lease_expires_at": expires.isoformat(),
            })
    db.add(AuditLog(action="agent.poll", resource_type="device", resource_id=device.id,
                    outcome="success", details=f"Authenticated poll; {len(leased)} executable job lease(s) issued."))
    db.commit()
    return {
        "protocol_version": 1, "device_id": device.id, "server_time": int(time.time()),
        "jobs": leased, "execution_enabled": bool(leased),
    }


@router.post("/start")
async def start_job(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    device, payload = await _authenticated_payload(request, db)
    job = _lease_job(db, device, payload)
    if job.status != "leased":
        raise HTTPException(409, "Job is not in the leased state")
    changed = db.execute(update(AgentJob).where(
        AgentJob.id == job.id, AgentJob.status == "leased",
        AgentJob.leased_device_id == device.id,
        AgentJob.lease_token_hash == hashlib.sha256(payload["lease_token"].encode()).hexdigest(),
        AgentJob.lease_expires_at > utc_now(),
    ).values(status="running", execution_started_at=utc_now(), updated_at=utc_now()),
       execution_options={"synchronize_session": False})
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Job lease could not transition to running")
    db.add(AuditLog(action="agent.job.started", resource_type="agent_job", resource_id=job.id,
                    outcome="success", details=f"Execution started on enrolled device {device.id}."))
    db.commit()
    return {"job_id": job.id, "status": "running"}


@router.post("/result")
async def submit_result(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    device, payload = await _authenticated_payload(request, db)
    if set(payload) != {"job_id", "lease_token", "status", "result"}:
        raise HTTPException(422, "Expected job_id, lease_token, status, and result")
    lease_payload = {"job_id": payload["job_id"], "lease_token": payload["lease_token"]}
    job = _lease_job(db, device, lease_payload)
    if job.status != "running":
        raise HTTPException(409, "Job must be running before a result can be submitted")
    result = _validate_result(job.action, payload["status"], payload["result"])
    new_status = payload["status"]
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    changed = db.execute(update(AgentJob).where(
        AgentJob.id == job.id, AgentJob.status == "running",
        AgentJob.leased_device_id == device.id,
        AgentJob.lease_token_hash == hashlib.sha256(payload["lease_token"].encode()).hexdigest(),
        AgentJob.lease_expires_at > utc_now(),
    ).values(status=new_status, result_json=encoded, lease_token_hash=None,
             lease_expires_at=None, leased_device_id=None, updated_at=utc_now()),
       execution_options={"synchronize_session": False})
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Job result was already submitted or its lease expired")
    db.add(AuditLog(action=f"agent.job.{new_status}", resource_type="agent_job", resource_id=job.id,
                    outcome=new_status, details=f"Validated {new_status} result from enrolled device {device.id}."))
    db.commit()
    return {"job_id": job.id, "status": new_status}
