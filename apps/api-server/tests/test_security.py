from fastapi.testclient import TestClient
from app.main import app
from app.config import settings

def test_business_routes_require_api_key():
    with TestClient(app) as client:
        response = client.get("/api/v1/projects")
    assert response.status_code == 401

def test_business_routes_accept_configured_api_key():
    with TestClient(app) as client:
        response = client.get("/api/v1/projects", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
