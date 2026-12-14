"""Pytest fixtures with isolated temporary SQLite database and storage directory."""
import os
import shutil
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app modules
_TEST_TMP = Path(tempfile.mkdtemp(prefix="sentinel_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_TMP / 'test_sentinel.db'}"
os.environ["DATA_STORAGE_DIR"] = str(_TEST_TMP / "storage")
os.environ["SECRET_KEY"] = "test-secret-key-for-sentinel-automated-pytest-suite-123456"
os.environ["LLM_PROVIDER"] = "none"

from backend.app.db.base import Base, engine  # noqa: E402
from backend.app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_env():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    shutil.rmtree(_TEST_TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin_auth(client):
    r = client.post(
        "/api/auth/register",
        json={
            "email": "admin@sentinel.test",
            "full_name": "Admin User",
            "password": "password123",
            "role": "analyst",
        },
    )
    if r.status_code == 201:
        data = r.json()
        assert data["user"]["role"] == "admin"
        return data
    r_login = client.post(
        "/api/auth/login",
        json={"email": "admin@sentinel.test", "password": "password123"},
    )
    assert r_login.status_code == 200
    return r_login.json()
