import os

os.environ.setdefault("DB_TYPE", "sqlite")
os.environ.setdefault("SQLITE_URL", "sqlite:///./test_infrawatch.db")
os.environ.setdefault("DEFAULT_ADMIN_PASSWORD", "test-admin-password")

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_liveness():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness():
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
