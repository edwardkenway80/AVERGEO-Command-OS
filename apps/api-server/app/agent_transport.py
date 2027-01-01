"""Signed, read-only Local Agent polling endpoint.

A valid signature authenticates an enrolled device. It does not authorize capabilities.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
from datetime import timedelta

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.identity import Device, DeviceRequestNonce, now

router = APIRouter(prefix="/api/v1/agent", tags=["local agent"])


def canonical_json(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def verify_signed_request(request: Request, db: Session) -> Device:
    device_id = request.headers.get("x-device-id", "")
    timestamp_raw = request.headers.get("x-device-timestamp", "")
    nonce = request.headers.get("x-device-nonce", "")
    signature_raw = request.headers.get("x-device-signature", "")
    if not device_id or not timestamp_raw.isdigit() or not nonce or len(nonce) > 128 or not signature_raw:
        raise HTTPException(401, "Device authentication headers are missing or invalid")
    timestamp = int(timestamp_raw)
    current = int(time.time())
    if abs(current - timestamp) > 90:
        raise HTTPException(401, "Device request timestamp is outside the accepted window")

    device = db.scalar(select(Device).where(Device.id == device_id, Device.status == "active"))
    if not device:
        raise HTTPException(401, "Active enrolled device not found")

    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > 65536:
        raise HTTPException(413, "Agent request body is too large")
    body = request.scope.get("body")
    # Starlette caches request.body(); await it here so the exact signed bytes are used.
    import anyio
    body = anyio.from_thread.run(request.body) if False else None
    # The endpoint is async and supplies raw_body explicitly through request.state.
    body = getattr(request.state, "signed_body", b"")
    message = {
        "body_sha256": hashlib.sha256(body).hexdigest(),
        "device_id": device_id,
        "method": request.method.upper(),
        "nonce": nonce,
        "path": request.url.path,
        "timestamp": timestamp,
        "version": 1,
    }
    try:
        signature = base64.b64decode(signature_raw.encode("ascii"), altchars=b"-_", validate=True)
        public_bytes = base64.b64decode(device.public_key, validate=True)
        if len(public_bytes) != 32 or len(signature) != 64:
            raise ValueError("Invalid Ed25519 key or signature length")
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(signature, canonical_json(message))
    except (ValueError, UnicodeError, InvalidSignature):
        raise HTTPException(401, "Device request signature verification failed")

    # The unique constraint is the cross-worker replay barrier. Never rely on
    # process-local memory for production nonce consumption.
    db.execute(delete(DeviceRequestNonce).where(DeviceRequestNonce.expires_at < now()))
    db.add(DeviceRequestNonce(device_id=device.id, nonce=nonce, expires_at=now() + timedelta(minutes=3)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Device request nonce has already been used")
    return device


@router.post("/poll")
async def poll(request: Request, db: Session = Depends(get_db)):
    body = await request.body()
    request.state.signed_body = body
    if len(body) > 65536:
        raise HTTPException(413, "Agent request body is too large")
    device = verify_signed_request(request, db)
    # V0.7 deliberately returns no work. Capability dispatch is a later phase
    # and must pass policy evaluation and exact approval checks independently.
    return {"device_id": device.id, "server_time": int(time.time()), "commands": []}
