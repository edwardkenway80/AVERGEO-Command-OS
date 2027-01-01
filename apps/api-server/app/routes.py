from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, Project, Task
from app.schemas import AuditOut, ProjectCreate, ProjectOut, ProjectUpdate, TaskCreate, TaskOut, TaskUpdate
from app.security import require_api_key
from app.agent_policy import PolicyEvaluation, evaluate_action, list_policies

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_api_key)])


@router.get("/agent/policies")
def get_agent_policies():
    return [policy.model_dump() for policy in list_policies()]


@router.post("/agent/policies/evaluate")
def evaluate_agent_policy(payload: PolicyEvaluation):
    return evaluate_action(payload.action).model_dump()


def audit(db: Session, action: str, resource_type: str, resource_id: str | None) -> None:
    db.add(AuditLog(action=action, resource_type=resource_type, resource_id=resource_id))


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db), status_filter: str | None = Query(default=None, alias="status")):
    stmt = select(Project).order_by(Project.updated_at.desc())
    if status_filter:
        stmt = stmt.where(Project.status == status_filter)
    return db.scalars(stmt).all()


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Project).where(Project.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="Project slug already exists")
    project = Project(**payload.model_dump())
    db.add(project)
    db.flush()
    audit(db, "project.created", "project", project.id)
    db.commit()
    db.refresh(project)
    return project


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, key, value)
    audit(db, "project.updated", "project", project.id)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project.status = "archived"
    audit(db, "project.archived", "project", project.id)
    db.commit()


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(db: Session = Depends(get_db), project_id: str | None = None):
    stmt = select(Task).order_by(Task.updated_at.desc())
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    return db.scalars(stmt).all()


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    if not db.get(Project, payload.project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    task = Task(**payload.model_dump())
    db.add(task)
    db.flush()
    audit(db, "task.created", "task", task.id)
    db.commit()
    db.refresh(task)
    return task


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: str, payload: TaskUpdate, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(task, key, value)
    audit(db, "task.updated", "task", task.id)
    db.commit()
    db.refresh(task)
    return task


@router.get("/audit", response_model=list[AuditOut])
def list_audit(db: Session = Depends(get_db), limit: int = Query(default=30, ge=1, le=100)):
    return db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
