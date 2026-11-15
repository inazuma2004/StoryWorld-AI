"""Tests de l'éditeur : édition, régénération ciblée, versions, révision, démo."""

from storyworld.domain.models import StoryDraft
from storyworld.domain.safety import blocked_terms
from storyworld.domain.validation import repair_story
from storyworld.providers.mock import MockTextProvider

BRIEF = {
    "idea": "un robot jardinier",
    "genre": "aventure",
    "style": "manga",
    "audience": "enfant",
    "language": "fr",
    "panel_count": 4,
}


def _text_only(client, **extra):
    response = client.post("/api/v1/generate", json={**BRIEF, "with_images": False, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def test_generation_texte_seul_puis_case_par_case(client):
    story = _text_only(client, mood="mysterieuse", mode="educatif", author="Binôme")
    assert story["brief"]["mood"] == "mysterieuse"
    assert story["debut"] and story["conclusion"]
    assert all(p["image_url"] is None for s in story["scenes"] for p in s["panels"])

    pid = story["project_id"]
    portraits = client.post(f"/api/v1/projects/{pid}/portraits").json()
    assert all(c["portrait_url"] for c in portraits["characters"])

    first = client.post(f"/api/v1/projects/{pid}/panels/1/generate?new_version=false").json()
    assert first["panel"]["status"] == "generated"
    assert client.get(first["panel"]["image_url"]).status_code == 200


def test_regenerer_une_case_garde_les_autres(client):
    story = client.post("/api/v1/generate", json=BRIEF).json()
    pid = story["project_id"]
    before = {p["numero"]: p["image_url"] for s in story["scenes"] for p in s["panels"]}

    after = client.post(f"/api/v1/projects/{pid}/panels/3/generate").json()
    urls = {p["numero"]: p["image_url"] for s in after["scenes"] for p in s["panels"]}
    assert after["panel"]["version"] == 2
    assert urls[3] != before[3]
    assert {k: v for k, v in urls.items() if k != 3} == {
        k: v for k, v in before.items() if k != 3
    }


def test_modifier_dialogue_puis_restaurer_version(client):
    story = client.post("/api/v1/generate", json=BRIEF).json()
    pid = story["project_id"]
    story["scenes"][0]["panels"][0]["dialogue"] = "Nouveau dialogue."
    story["favori"] = True

    saved = client.put(f"/api/v1/projects/{pid}", json={"story": story}).json()
    assert saved["scenes"][0]["panels"][0]["dialogue"] == "Nouveau dialogue."
    # L'image survit à l'aller-retour URL -> chemin disque.
    assert saved["scenes"][0]["panels"][0]["image_url"] == story["scenes"][0]["panels"][0]["image_url"]
    assert client.get("/api/v1/projects").json()[0]["favori"] is True

    versions = client.get(f"/api/v1/projects/{pid}/versions").json()
    restored = client.post(f"/api/v1/projects/{pid}/versions/{versions[0]['id']}/restore").json()
    assert restored["scenes"][0]["panels"][0]["dialogue"] != "Nouveau dialogue."


def test_dupliquer_et_supprimer(client):
    pid = _text_only(client)["project_id"]
    copy = client.post(f"/api/v1/projects/{pid}/duplicate").json()
    assert copy["id"] != pid and "copie" in copy["title"]
    assert client.delete(f"/api/v1/projects/{copy['id']}").status_code == 204
    assert client.get(f"/api/v1/projects/{copy['id']}").status_code == 404


def test_revision_propose_des_suggestions(client):
    pid = _text_only(client)["project_id"]
    review = client.post(f"/api/v1/projects/{pid}/review").json()
    assert review["suggestions"][0]["champ"] == "dialogue"


def test_demo_prechargee(client):
    demo = client.post("/api/v1/demo").json()
    assert demo["project_id"]
    for panel in (p for s in demo["scenes"] for p in s["panels"]):
        assert client.get(panel["image_url"]).status_code == 200


def test_filtre_de_securite(client):
    response = client.post("/api/v1/generate", json={**BRIEF, "idea": "un attentat terroriste"})
    assert response.status_code == 400
    assert blocked_terms("un violon violet") == []


def test_quota_images(client):
    from storyworld.api.main import app, get_settings

    settings = app.dependency_overrides[get_settings]()
    settings.max_images_per_project = 1
    pid = _text_only(client)["project_id"]
    assert client.post(f"/api/v1/projects/{pid}/panels/1/generate").status_code == 200
    assert client.post(f"/api/v1/projects/{pid}/panels/2/generate").status_code == 429


def test_export_pdf_apres_edition(client):
    story = client.post("/api/v1/generate", json=BRIEF).json()
    pdf = client.get(f"/api/v1/projects/{story['project_id']}/export/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get("/api/v1/stats").json()["panel"]["count"] >= 4


def test_repair_story_coupe_et_renumerote():
    story = StoryDraft.model_validate(MockTextProvider().generate_json("", StoryDraft))
    story.scenes[0].panels[0].dialogue = "x" * 300
    story.scenes[1].panels[0].numero = 9
    repair_story(story)
    assert len(story.scenes[0].panels[0].dialogue) == 120
    assert [p.numero for p in story.panels()] == [1, 2, 3, 4]


def test_impression_parallele_ne_perd_aucune_case(client):
    from concurrent.futures import ThreadPoolExecutor

    pid = _text_only(client)["project_id"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(
            lambda n: client.post(f"/api/v1/projects/{pid}/panels/{n}/generate?new_version=false"),
            [1, 2, 3, 4],
        ))
    story = client.get(f"/api/v1/projects/{pid}").json()
    assert all(p["image_url"] for s in story["scenes"] for p in s["panels"])


def test_message_quota_compréhensible():
    from storyworld.api.main import _provider_message

    assert "Quota gratuit Gemini" in _provider_message(Exception("429 RESOURCE_EXHAUSTED"))
    assert "surchargé" in _provider_message(Exception("503 UNAVAILABLE"))
