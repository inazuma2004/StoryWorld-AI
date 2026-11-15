"""Comptes utilisateurs : inscription, connexion, isolation des bibliothèques."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from storyworld.api.main import app
from storyworld.domain.models import StoryDraft
from storyworld.providers.mock import MockTextProvider
from storyworld.storage import Repository, create_session_factory
from storyworld.storage.passwords import hash_password, verify_password


def _register(client: TestClient, email: str) -> dict:
    response = client.post("/api/v1/auth/register", json={"email": email, "password": "secret123"})
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_mot_de_passe_hache_et_verifie():
    stored = hash_password("secret123")
    assert "secret123" not in stored
    assert verify_password("secret123", stored)
    assert not verify_password("autre-mot", stored)


def test_routes_projets_exigent_une_connexion(client):
    anonymous = TestClient(app)
    assert anonymous.get("/api/v1/projects").status_code == 401
    assert anonymous.post("/api/v1/demo").status_code == 401
    assert anonymous.get("/health").status_code == 200


def test_connexion_et_erreurs(client):
    anonymous = TestClient(app)
    ok = anonymous.post(
        "/api/v1/auth/login", json={"email": "TEST@example.com ", "password": "motdepasse1"}
    )
    assert ok.status_code == 200
    token = ok.json()["token"]
    me = anonymous.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == "test@example.com"

    bad = anonymous.post(
        "/api/v1/auth/login", json={"email": "test@example.com", "password": "mauvais00"}
    )
    assert bad.status_code == 401
    dup = anonymous.post(
        "/api/v1/auth/register", json={"email": "test@example.com", "password": "motdepasse1"}
    )
    assert dup.status_code == 409
    short = anonymous.post("/api/v1/auth/register", json={"email": "a@b.co", "password": "court"})
    assert short.status_code == 422

    anonymous.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    after = anonymous.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401


def test_chaque_compte_ne_voit_que_ses_bd(client):
    project_id = client.post("/api/v1/demo").json()["project_id"]
    other = _register(client, "autre@example.com")

    assert client.get("/api/v1/projects").json()[0]["id"] == project_id
    assert client.get("/api/v1/projects", headers=other).json() == []
    assert client.get(f"/api/v1/projects/{project_id}", headers=other).status_code == 404
    deleted = client.delete(f"/api/v1/projects/{project_id}", headers=other)
    assert deleted.status_code == 404
    assert client.get(f"/api/v1/projects/{project_id}").status_code == 200


def test_jeton_en_parametre_pour_les_liens_pdf(client):
    project_id = client.post("/api/v1/demo").json()["project_id"]
    token = client.headers["Authorization"].removeprefix("Bearer ")
    anonymous = TestClient(app)

    url = f"/api/v1/projects/{project_id}/export/pdf"
    assert anonymous.get(url).status_code == 401
    assert anonymous.get(f"{url}?access_token={token}").status_code == 200


def test_premier_compte_recupere_les_bd_existantes_et_migration(tmp_path):
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as conn:  # base d'avant les comptes : pas de colonne owner_id
        conn.execute(
            "CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY, title VARCHAR(255) NOT NULL,"
            " status VARCHAR(50), story_json TEXT NOT NULL, created_at DATETIME,"
            " updated_at DATETIME)"
        )
    repo = Repository(create_session_factory(db))
    story = StoryDraft.model_validate(MockTextProvider().generate_json("", StoryDraft))
    old_id = repo.save_project(story)

    first = repo.create_user("a@example.com", hash_password("secret123"))
    second = repo.create_user("b@example.com", hash_password("secret123"))

    assert [p["id"] for p in repo.for_owner(first).list_projects()] == [old_id]
    assert repo.for_owner(second).list_projects() == []
