"""Configuration pytest : client de test isolé (base, médias et providers)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from storyworld.api.main import app, get_base_repository, get_settings
from storyworld.config import Settings
from storyworld.storage import Repository, create_session_factory


@pytest.fixture
def client(tmp_path: Path):
    """Fournit un TestClient avec base SQLite, médias et providers mock isolés."""
    db_path = tmp_path / "api_test.db"
    session_factory = create_session_factory(db_path)
    repo = Repository(session_factory)
    settings = Settings(
        _env_file=None,
        text_provider="mock",
        image_provider="mock",
        data_dir=tmp_path,
    )

    def _get_repo():
        return repo

    def _get_settings():
        return settings

    app.dependency_overrides[get_base_repository] = _get_repo
    app.dependency_overrides[get_settings] = _get_settings
    test_client = TestClient(app)
    # Toutes les routes de projets exigent un compte : le client de test est connecté.
    token = test_client.post(
        "/api/v1/auth/register", json={"email": "test@example.com", "password": "motdepasse1"}
    ).json()["token"]
    test_client.headers["Authorization"] = f"Bearer {token}"
    yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _no_quota_wait(monkeypatch):
    """Les tests ne doivent jamais attendre la régulation de quota Gemini."""
    from storyworld.providers import rate_limit

    monkeypatch.setattr(rate_limit.time, "sleep", lambda _seconds: None)


@pytest.fixture(autouse=True)
def _quota_vierge():
    """Chaque test démarre sans moteur en pause (mémoire des quotas partagée)."""
    from storyworld.providers import quota

    quota.reset()
    yield
    quota.reset()
