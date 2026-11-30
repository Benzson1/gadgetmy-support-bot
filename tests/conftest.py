import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app

ADMIN_EMAIL = "admin@gadgetmy.test"
ADMIN_PASSWORD = "correct-horse-battery-staple"


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")  # tests never call the real API
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN_PASSWORD)
    return get_settings()


@pytest.fixture
def make_client(settings):
    """Build a TestClient, optionally overriding settings fields."""
    def _make(**overrides):
        return TestClient(create_app(dataclasses.replace(settings, **overrides)))
    return _make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


@pytest.fixture
def db(client):
    with client.app.state.SessionLocal() as session:
        yield session


def login(client, email=ADMIN_EMAIL, password=ADMIN_PASSWORD):
    return client.post("/api/admin/login", json={"email": email, "password": password})


@pytest.fixture
def admin(client):
    """A client that is logged in as the seeded admin."""
    assert login(client).status_code == 200
    return client
