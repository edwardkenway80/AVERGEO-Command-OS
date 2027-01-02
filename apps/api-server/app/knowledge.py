"""Owner-scoped operational knowledge with explicit AI-context consent."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text, select
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.identity import Owner, owner_required, now
from app.models import Project, AuditLog

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"], dependencies=[Depends(owner_required)])

KINDS = {"note", "decision", "runbook", "architecture", "incident", "reference"}
CATEGORIES = {"general", "project", "engineering", "operations", "security", "research"}
SOURCE_TYPES = {"manual", "github", "agent", "file", "imported"}


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("owners.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    plan_id = Column(String(36), ForeignKey("agent_plans.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(240), nullable=False)
    content = Column(Text, nullable=False)
    kind = Column(String(24), nullable=False, default="note")
    category = Column(String(32), nullable=False, default="general", index=True)
    source_type = Column(String(24), nullable=False, default="manual")
    source_ref = Column(String(1000), nullable=True)
    tags_json = Column(Text, nullable=False, default="[]")
    ai_context = Column(Boolean, nullable=False, default=False)
    status = Column(String(16), nullable=False, default="active", index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now)


class KnowledgeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=240)
    content: str = Field(min_length=1, max_length=20000)
    kind: str = Field(default="note", pattern="^(note|decision|runbook|architecture|incident|reference)$")
    category: str = Field(default="general", pattern="^(general|project|engineering|operations|security|research)$")
    source_type: str = Field(default="manual", pattern="^(manual|github|agent|file|imported)$")
    source_ref: str | None = Field(default=None, max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    project_id: str | None = Field(default=None, max_length=36)
    plan_id: str | None = Field(default=None, max_length=36)
    ai_context: bool = False

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        cleaned = []
        for tag in value:
            item = tag.strip()
            if not item or len(item) > 48:
                raise ValueError("Each tag must contain 1 to 48 characters")
            if item not in cleaned:
                cleaned.append(item)
        return cleaned


class KnowledgeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=2, max_length=240)
    content: str | None = Field(default=None, min_length=1, max_length=20000)
    kind: str | None = Field(default=None, pattern="^(note|decision|runbook|architecture|incident|reference)$")
    category: str | None = Field(default=None, pattern="^(general|project|engineering|operations|security|research)$")
    source_type: str | None = Field(default=None, pattern="^(manual|github|agent|file|imported)$")
    source_ref: str | None = Field(default=None, max_length=1000)
    tags: list[str] | None = Field(default=None, max_length=20)
    project_id: str | None = Field(default=None, max_length=36)
    plan_id: str | None = Field(default=None, max_length=36)
    ai_context: bool | None = None
    status: str | None = Field(default=None, pattern="^(active|archived)$")

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        cleaned = []
        for tag in value:
            item = tag.strip()
            if not item or len(item) > 48:
                raise ValueError("Each tag must contain 1 to 48 characters")
            if item not in cleaned:
                cleaned.append(item)
        return cleaned


def _validate_links(db: Session, owner: Owner, project_id: str | None, plan_id: str | None) -> None:
    from app.agent_plans import AgentPlan
    if project_id and not db.scalar(select(Project.id).where(Project.id == project_id)):
        raise HTTPException(404, "Project not found")
    if plan_id and not db.scalar(select(AgentPlan.id).where(AgentPlan.id == plan_id, AgentPlan.owner_id == owner.id)):
        raise HTTPException(404, "Plan not found")


def _out(item: KnowledgeItem) -> dict[str, Any]:
    return {
        "id": item.id, "title": item.title, "content": item.content, "kind": item.kind,
        "category": item.category, "source_type": item.source_type, "source_ref": item.source_ref,
        "tags": json.loads(item.tags_json), "project_id": item.project_id, "plan_id": item.plan_id,
        "ai_context": item.ai_context, "status": item.status,
        "created_at": item.created_at, "updated_at": item.updated_at,
    }


@router.post("", status_code=201)
def create_knowledge(data: KnowledgeCreate, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    _validate_links(db, owner, data.project_id, data.plan_id)
    item = KnowledgeItem(
        owner_id=owner.id, project_id=data.project_id, plan_id=data.plan_id,
        title=data.title.strip(), content=data.content, kind=data.kind, category=data.category,
        source_type=data.source_type, source_ref=data.source_ref,
        tags_json=json.dumps(data.tags, ensure_ascii=False), ai_context=data.ai_context,
    )
    db.add(item)
    db.flush()
    db.add(AuditLog(action="knowledge.created", resource_type="knowledge_item", resource_id=item.id,
                    outcome="success", details=json.dumps({"kind": item.kind, "ai_context": item.ai_context})))
    db.commit()
    db.refresh(item)
    return _out(item)


@router.get("")
def list_knowledge(
    q: str | None = Query(default=None, max_length=200),
    kind: str | None = Query(default=None, pattern="^(note|decision|runbook|architecture|incident|reference)$"),
    category: str | None = Query(default=None, pattern="^(general|project|engineering|operations|security|research)$"),
    status: str = Query(default="active", pattern="^(active|archived|all)$"),
    limit: int = Query(default=50, ge=1, le=100),
    owner: Owner = Depends(owner_required), db: Session = Depends(get_db),
):
    stmt = select(KnowledgeItem).where(KnowledgeItem.owner_id == owner.id)
    if status != "all":
        stmt = stmt.where(KnowledgeItem.status == status)
    if kind:
        stmt = stmt.where(KnowledgeItem.kind == kind)
    if category:
        stmt = stmt.where(KnowledgeItem.category == category)
    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where((KnowledgeItem.title.ilike(term)) | (KnowledgeItem.content.ilike(term)) | (KnowledgeItem.tags_json.ilike(term)))
    rows = db.scalars(stmt.order_by(KnowledgeItem.updated_at.desc()).limit(limit)).all()
    return [_out(item) for item in rows]


@router.get("/{item_id}")
def get_knowledge(item_id: str, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    item = db.scalar(select(KnowledgeItem).where(KnowledgeItem.id == item_id, KnowledgeItem.owner_id == owner.id))
    if not item:
        raise HTTPException(404, "Knowledge item not found")
    return _out(item)


@router.patch("/{item_id}")
def update_knowledge(item_id: str, data: KnowledgeUpdate, owner: Owner = Depends(owner_required), db: Session = Depends(get_db)):
    item = db.scalar(select(KnowledgeItem).where(KnowledgeItem.id == item_id, KnowledgeItem.owner_id == owner.id))
    if not item:
        raise HTTPException(404, "Knowledge item not found")
    changes = data.model_dump(exclude_unset=True)
    if "project_id" in changes or "plan_id" in changes:
        _validate_links(db, owner, changes.get("project_id", item.project_id), changes.get("plan_id", item.plan_id))
    for key, value in changes.items():
        if key == "tags":
            item.tags_json = json.dumps(value, ensure_ascii=False)
        elif key == "title" and value is not None:
            item.title = value.strip()
        else:
            setattr(item, key, value)
    item.updated_at = now()
    db.add(AuditLog(action="knowledge.updated", resource_type="knowledge_item", resource_id=item.id,
                    outcome="success", details=json.dumps({"fields": sorted(changes)})))
    db.commit()
    db.refresh(item)
    return _out(item)
