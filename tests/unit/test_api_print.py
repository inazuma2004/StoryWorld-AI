"""Impression en arrière-plan : toutes les cases, cases en attente seules, quotas levés."""

from __future__ import annotations

import time

from storyworld.providers import quota
from storyworld.providers.base import ProviderError


def _wait(client, project_id: str, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/v1/projects/{project_id}/print").json()
        if not data["job"]["active"]:
            return data
        time.sleep(0.1)
    raise AssertionError("impression toujours en cours")


def _story(client) -> str:
    body = {"idea": "Un robot jardinier à Casablanca", "genre": "aventure", "style": "comics",
            "audience": "enfant", "language": "fr", "panel_count": 4, "with_images": False}
    return client.post("/api/v1/generate", json=body).json()["project_id"]


def test_impression_serveur_de_toute_la_planche(client):
    project_id = _story(client)

    started = client.post(f"/api/v1/projects/{project_id}/print", json={}).json()
    assert started["job"]["active"] and started["job"]["total"] == 4

    data = _wait(client, project_id)
    panels = [p for scene in data["story"]["scenes"] for p in scene["panels"]]
    assert data["job"]["done"] == 4 and data["job"]["error"] is None
    assert all(p["status"] == "generated" and p["image_url"] for p in panels)
    assert all(c["portrait_url"] for c in data["story"]["characters"])


def test_seules_les_cases_en_attente_sont_reimprimees(client, monkeypatch):
    from storyworld.providers.mock import MockImageProvider

    project_id = _story(client)
    real = MockImageProvider.generate
    calls = {"n": 0}

    def flaky(self, prompt, **kwargs):
        calls["n"] += 1
        if calls["n"] in (4, 5):  # 2 portraits OK, case 1 OK, puis 2 cases en panne
            raise ProviderError("quota épuisé")
        return real(self, prompt, **kwargs)

    monkeypatch.setattr(MockImageProvider, "generate", flaky)
    client.post(f"/api/v1/projects/{project_id}/print", json={})
    first = _wait(client, project_id)
    waiting = [p["numero"] for s in first["story"]["scenes"] for p in s["panels"] if p["status"] == "error"]
    assert len(waiting) == 2

    again = client.post(f"/api/v1/projects/{project_id}/print", json={"only_pending": True}).json()
    assert again["job"]["total"] == 2
    final = _wait(client, project_id)
    assert all(p["status"] == "generated" for s in final["story"]["scenes"] for p in s["panels"])


def test_lever_les_pauses_de_quota(client):
    quota.penalize("pollinations", ProviderError("daily quota exhausted"))
    assert "pollinations" in client.get("/api/v1/engines").json()["paused"]

    assert client.post("/api/v1/engines/resume").json()["paused"] == {}
