from fastapi.testclient import TestClient
from app.config import settings
from app.database import Base, engine
from app.identity import password_hash, password_valid
from app.main import app

def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

def test_password_hash_is_salted_and_verifiable():
    first = password_hash("a-strong-test-password")
    assert first != password_hash("a-strong-test-password")
    assert password_valid("a-strong-test-password", first)
    assert not password_valid("wrong-password", first)

def test_bootstrap_login_and_logout(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "test-bootstrap-secret")
    with TestClient(app) as client:
        data = {"bootstrap_key":"test-bootstrap-secret","username":"owner","password":"long-test-password-123"}
        response = client.post("/api/v1/auth/bootstrap", json=data)
        assert response.status_code == 201
        assert "httponly" in response.headers["set-cookie"].lower()
        assert client.get("/api/v1/auth/me").status_code == 200
        assert client.post("/api/v1/auth/bootstrap", json=data).status_code == 409
        assert client.post("/api/v1/auth/logout").status_code == 204
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.post("/api/v1/auth/login", json={"username":"owner","password":data["password"]}).status_code == 200

def test_device_enrollment_token_is_single_use(monkeypatch):
    monkeypatch.setattr(settings, "owner_bootstrap_key", "test-bootstrap-secret")
    with TestClient(app) as client:
        client.post("/api/v1/auth/bootstrap", json={"bootstrap_key":"test-bootstrap-secret","username":"owner","password":"long-test-password-123"})
        issued = client.post("/api/v1/devices/enrollment-tokens", json={"device_name":"Windows workstation"})
        assert issued.status_code == 201
        token = issued.json()["token"]
        enrolled = client.post("/api/v1/devices/enroll", json={"token":token,"name":"Windows workstation","public_key":"A"*64})
        assert enrolled.status_code == 201
        assert client.post("/api/v1/devices/enroll", json={"token":token,"name":"duplicate","public_key":"B"*64}).status_code == 401
        assert len(client.get("/api/v1/devices").json()) == 1
