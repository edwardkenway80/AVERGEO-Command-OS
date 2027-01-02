from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import Base, engine
from app import models, identity, agent_gateway, agent_jobs, agent_plans, agent_workflows, knowledge  # noqa: F401
from app.routes import router
from app.identity import router as identity_router
from app.agent_gateway import router as agent_gateway_router
from app.agent_jobs import router as agent_jobs_router
from app.agent_plans import router as agent_plans_router
from app.agent_workflows import router as agent_workflows_router
from app.knowledge import router as knowledge_router
from app.github_intelligence import router as github_intelligence_router
from app.ai_orchestrator import router as ai_orchestrator_router

@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title=settings.app_name, version="0.4.0", description="Private Business & Intelligence Operating System", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Content-Type", "X-API-Key", "X-Agent-Device", "X-Agent-Timestamp", "X-Agent-Nonce", "X-Agent-Signature"])

@app.get("/api/v1/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "avergeo-command-os-api", "version": "0.4.0"}

app.include_router(identity_router)
app.include_router(agent_gateway_router)
app.include_router(agent_jobs_router)
app.include_router(agent_plans_router)
app.include_router(agent_workflows_router)
app.include_router(knowledge_router)
app.include_router(github_intelligence_router)
app.include_router(ai_orchestrator_router)
app.include_router(router)
