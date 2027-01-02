import base64
import hashlib
import hmac
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, String, Text, delete, func, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, get_db

router = APIRouter(prefix="/api/v1", tags=["owner identity"])
COOKIE = "avergeo_owner_session"
ITERATIONS = 310_000

def now():
    return datetime.now(timezone.utc)

def is_expired(value: datetime) -> bool:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value <= now()

def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()

def parameters_digest(parameters: dict[str, Any]) -> str:
    canonical = json.dumps(parameters, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return digest(canonical)

def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return "pbkdf2_sha256$" + str(ITERATIONS) + "$" + salt.hex() + "$" + value.hex()

def password_valid(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt, expected = encoded.split("$", 3)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return scheme == "pbkdf2_sha256" and hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

class Owner(Base):
    __tablename__ = "owners"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = Column(String(80), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)

class OwnerSession(Base):
    __tablename__ = "owner_sessions"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)

class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username_key = Column(String(160), nullable=False, index=True)
    remote_host = Column(String(128), nullable=False, index=True)
    attempted_at = Column(DateTime(timezone=True), default=now, nullable=False, index=True)

class Device(Base):
    __tablename__ = "devices"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    public_key = Column(Text, nullable=False)
    status = Column(String(20), default="active", nullable=False)
    enrolled_at = Column(DateTime(timezone=True), default=now, nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_ip = Column(String(128), nullable=True)
    agent_version = Column(String(40), nullable=True)
    agent_status = Column(String(20), nullable=True)
    capabilities_json = Column(Text, nullable=True)

class Enrollment(Base):
    __tablename__ = "device_enrollments"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True))

class DeviceChallenge(Base):
    __tablename__ = "device_challenges"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    device_id = Column(String(36), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True)
    challenge_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True))

class Approval(Base):
    __tablename__ = "approvals"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(120), nullable=False)
    resource = Column(String(300), nullable=False)
    parameters_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)

class Bootstrap(BaseModel):
    bootstrap_key: str = Field(min_length=1, max_length=256)
    username: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=256)
class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=1, max_length=256)
class TokenRequest(BaseModel):
    device_name: str = Field(min_length=2, max_length=120)
class EnrollRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    name: str = Field(min_length=2, max_length=120)
    public_key: str = Field(min_length=32, max_length=8192)
class ChallengeVerify(BaseModel):
    challenge: str = Field(min_length=32, max_length=256)
    signature: str = Field(min_length=40, max_length=512)
class ApprovalCreate(BaseModel):
    action: str = Field(min_length=3, max_length=120)
    resource: str = Field(min_length=1, max_length=300)
    parameters: dict[str, Any] = Field(default_factory=dict)
    ttl_seconds: int = Field(default=300, ge=30, le=900)
class ApprovalConsume(BaseModel):
    action: str = Field(min_length=3, max_length=120)
    resource: str = Field(min_length=1, max_length=300)
    parameters: dict[str, Any] = Field(default_factory=dict)

def set_session(db: Session, owner: Owner, response: Response):
    raw = secrets.token_urlsafe(48)
    db.add(OwnerSession(owner_id=owner.id, token_hash=digest(raw),
                        expires_at=now() + timedelta(hours=settings.session_ttl_hours)))
    response.set_cookie(COOKIE, raw, httponly=True, secure=settings.session_cookie_secure,
                        samesite="strict", max_age=settings.session_ttl_hours * 3600, path="/")

def browser_origin_guard(request: Request) -> None:
    """Reject cross-origin browser requests to cookie-authenticated endpoints.

    Requests without Origin remain supported for non-browser clients; browsers
    additionally expose Sec-Fetch-Site, which blocks cross-site requests even
    when an Origin header is absent.
    """
    if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
        raise HTTPException(403, "Cross-site requests are not allowed")
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in {item.rstrip("/") for item in settings.allowed_origins}:
        raise HTTPException(403, "Request origin is not allowed")


def owner_required(request: Request, db: Session = Depends(get_db)):
    browser_origin_guard(request)
    raw = request.cookies.get(COOKIE)
    if not raw:
        raise HTTPException(401, "Owner session required")
    session = db.scalar(select(OwnerSession).where(OwnerSession.token_hash == digest(raw)))
    if not session or is_expired(session.expires_at):
        raise HTTPException(401, "Owner session expired or invalid")
    owner = db.get(Owner, session.owner_id)
    if not owner:
        raise HTTPException(401, "Owner session invalid")
    return owner

@router.get("/auth/status")
def auth_status(db: Session = Depends(get_db)):
    initialized = db.scalar(select(Owner.id).limit(1)) is not None
    return {"initialized": initialized, "bootstrap_enabled": bool(settings.owner_bootstrap_key) and not initialized}

@router.post("/auth/bootstrap", status_code=201)
def bootstrap(data: Bootstrap, request: Request, response: Response, db: Session = Depends(get_db)):
    browser_origin_guard(request)
    if not settings.owner_bootstrap_key:
        raise HTTPException(503, "Owner bootstrap is disabled")
    if not hmac.compare_digest(data.bootstrap_key, settings.owner_bootstrap_key):
        raise HTTPException(401, "Invalid bootstrap key")
    if db.scalar(select(Owner.id).limit(1)):
        raise HTTPException(409, "Owner is already initialized")
    owner = Owner(id="owner", username=data.username, password_hash=password_hash(data.password))
    db.add(owner)
    db.flush()
    set_session(db, owner, response)
    db.commit()
    return {"id": owner.id, "username": owner.username}

@router.post("/auth/login")
def login(data: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    browser_origin_guard(request)
    attempted_at = now()
    window_start = attempted_at - timedelta(minutes=15)
    username_key = data.username.casefold()[:160]
    remote_host = request.client.host if request.client else "unknown"
    # Keep the throttle table bounded to the active window.
    db.execute(delete(LoginAttempt).where(LoginAttempt.attempted_at < window_start))
    recent_failures = db.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.username_key == username_key,
            LoginAttempt.remote_host == remote_host,
            LoginAttempt.attempted_at >= window_start,
        )
    ) or 0
    if recent_failures >= 5:
        raise HTTPException(
            429,
            "Too many failed login attempts. Try again after the 15-minute window.",
            headers={"Retry-After": "900"},
        )
    owner = db.scalar(select(Owner).where(Owner.username == data.username))
    if not owner or not password_valid(data.password, owner.password_hash):
        db.add(LoginAttempt(
            username_key=username_key,
            remote_host=remote_host,
            attempted_at=attempted_at,
        ))
        db.commit()
        raise HTTPException(401, "Invalid credentials")
    db.execute(delete(LoginAttempt).where(
        LoginAttempt.username_key == username_key,
        LoginAttempt.remote_host == remote_host,
    ))
    set_session(db, owner, response)
    db.commit()
    return {"id": owner.id, "username": owner.username}

@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    browser_origin_guard(request)
    raw = request.cookies.get(COOKIE)
    if raw:
        session = db.scalar(select(OwnerSession).where(OwnerSession.token_hash == digest(raw)))
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(COOKIE, path="/", httponly=True,
                           secure=settings.session_cookie_secure, samesite="strict")

@router.get("/auth/me")
def me(owner: Owner = Depends(owner_required)):
    return {"id": owner.id, "username": owner.username}

@router.post("/devices/enrollment-tokens", status_code=201)
def issue_token(data: TokenRequest, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    raw = secrets.token_urlsafe(32)
    expires = now() + timedelta(minutes=10)
    db.add(Enrollment(owner_id=owner.id, token_hash=digest(raw), expires_at=expires))
    db.commit()
    return {"token": raw, "device_name": data.device_name, "expires_at": expires.isoformat()}

@router.post("/devices/enroll", status_code=201)
def enroll(data: EnrollRequest, db: Session = Depends(get_db)):
    item = db.scalar(select(Enrollment).where(Enrollment.token_hash == digest(data.token)))
    if not item or item.consumed_at is not None or is_expired(item.expires_at):
        raise HTTPException(401, "Enrollment token is invalid, expired, or already used")
    try:
        key = base64.b64decode(data.public_key, validate=True)
        Ed25519PublicKey.from_public_bytes(key)
    except (ValueError, TypeError):
        raise HTTPException(422, "public_key must be a base64-encoded Ed25519 public key")
    if len(key) != 32:
        raise HTTPException(422, "Ed25519 public key must contain 32 bytes")
    # Atomically claim the enrollment token so concurrent requests cannot enroll
    # multiple devices with the same one-time token.
    claimed = db.execute(
        update(Enrollment).where(
            Enrollment.id == item.id,
            Enrollment.consumed_at.is_(None),
            Enrollment.expires_at > now(),
        ).values(consumed_at=now()),
        execution_options={"synchronize_session": False},
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Enrollment token was already consumed")
    device = Device(owner_id=item.owner_id, name=data.name, public_key=data.public_key)
    db.add(device)
    db.commit()
    return {"device_id": device.id, "name": device.name, "status": device.status}

@router.get("/devices")
def devices(owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    rows = db.scalars(select(Device).where(Device.owner_id == owner.id).order_by(Device.enrolled_at.desc())).all()
    return [{
        "id": d.id, "name": d.name, "status": d.status, "enrolled_at": d.enrolled_at,
        "last_seen_at": d.last_seen_at,
        "online": d.status == "active" and d.last_seen_at is not None
                  and (now() - (d.last_seen_at.replace(tzinfo=timezone.utc) if d.last_seen_at.tzinfo is None else d.last_seen_at)).total_seconds() <= 90,
        "agent_version": d.agent_version, "agent_status": d.agent_status,
        "capabilities": json.loads(d.capabilities_json) if d.capabilities_json else [],
    } for d in rows]

@router.post("/devices/{device_id}/challenge", status_code=201)
def issue_device_challenge(device_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.id == device_id, Device.owner_id == owner.id))
    if not device or device.status != "active":
        raise HTTPException(404, "Active device not found")
    raw = secrets.token_urlsafe(32)
    expires = now() + timedelta(minutes=2)
    challenge = DeviceChallenge(device_id=device.id, challenge_hash=digest(raw), expires_at=expires)
    db.add(challenge)
    db.commit()
    return {"challenge_id": challenge.id, "challenge": raw, "expires_at": expires.isoformat()}

@router.post("/devices/{device_id}/verify")
def verify_device(device_id: str, data: ChallengeVerify, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.id == device_id, Device.status == "active"))
    if not device:
        raise HTTPException(401, "Active device not found")
    challenge = db.scalar(select(DeviceChallenge).where(
        DeviceChallenge.device_id == device_id,
        DeviceChallenge.challenge_hash == digest(data.challenge)))
    if not challenge or challenge.consumed_at is not None or is_expired(challenge.expires_at):
        raise HTTPException(401, "Challenge is invalid, expired, or already used")
    try:
        public_key = base64.b64decode(device.public_key, validate=True)
        signature = base64.b64decode(data.signature, validate=True)
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, data.challenge.encode())
    except (ValueError, TypeError, InvalidSignature):
        raise HTTPException(401, "Device signature verification failed")
    consumed = db.execute(
        update(DeviceChallenge).where(
            DeviceChallenge.id == challenge.id,
            DeviceChallenge.consumed_at.is_(None),
            DeviceChallenge.expires_at > now(),
        ).values(consumed_at=now()),
        execution_options={"synchronize_session": False},
    )
    if consumed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Challenge was already consumed")
    db.commit()
    return {"verified": True, "device_id": device.id}

@router.post("/devices/{device_id}/revoke")
def revoke_device(device_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.id == device_id, Device.owner_id == owner.id))
    if not device:
        raise HTTPException(404, "Device not found")
    device.status = "revoked"
    db.commit()
    return {"device_id": device.id, "status": device.status}

@router.post("/approvals", status_code=201)
def create_approval(data: ApprovalCreate, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    from app.agent_policy import evaluate_action
    policy = evaluate_action(data.action)
    if policy.decision != "approval_required":
        raise HTTPException(403, "Only actions classified as approval_required can receive an approval")
    approval = Approval(owner_id=owner.id, action=data.action, resource=data.resource,
                        parameters_hash=parameters_digest(data.parameters),
                        expires_at=now() + timedelta(seconds=data.ttl_seconds))
    db.add(approval)
    db.commit()
    return {"approval_id": approval.id, "action": approval.action, "resource": approval.resource,
            "expires_at": approval.expires_at.isoformat(), "single_use": True}

@router.get("/approvals")
def list_approvals(owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    rows = db.scalars(select(Approval).where(Approval.owner_id == owner.id).order_by(Approval.created_at.desc()).limit(100)).all()
    return [{"approval_id": a.id, "action": a.action, "resource": a.resource,
             "expires_at": a.expires_at, "consumed": a.consumed_at is not None,
             "expired": is_expired(a.expires_at)} for a in rows]

@router.post("/approvals/{approval_id}/consume")
def consume_approval(approval_id: str, data: ApprovalConsume,
                     owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    result = db.execute(
        update(Approval).where(
            Approval.id == approval_id,
            Approval.owner_id == owner.id,
            Approval.action == data.action,
            Approval.resource == data.resource,
            Approval.parameters_hash == parameters_digest(data.parameters),
            Approval.consumed_at.is_(None),
            Approval.expires_at > now(),
        ).values(consumed_at=now()),
        execution_options={"synchronize_session": False},
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Approval does not match, has expired, or was already consumed")
    db.commit()
    return {"approval_id": approval_id, "consumed": True}
