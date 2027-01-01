"""Authenticated, non-executing Local Agent polling gateway."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.identity import Device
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
    db.add(AuditLog(action="agent.poll", resource_type="device", resource_id=device.id,
                    outcome="success", details="Authenticated poll; no command dispatch enabled."))
    db.commit()
    return {
        "protocol_version": 1,
        "device_id": device.id,
        "server_time": int(time.time()),
        "commands": [],
        "dispatch_enabled": False,
    }
