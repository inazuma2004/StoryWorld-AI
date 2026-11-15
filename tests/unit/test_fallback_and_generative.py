"""Chaînes de secours, VAE de palettes et DCGAN de trames dans l'application."""

from __future__ import annotations

import re

import pytest

from storyworld.config import Settings
from storyworld.generative import palette_vae, screentone_gan
from storyworld.providers.base import ProviderError
from storyworld.providers.fallback import FallbackImageProvider, FallbackTextProvider
from storyworld.providers.registry import build_image_provider, build_text_provider


class _Broken:
    def generate_json(self, prompt, schema, *, timeout=60.0):
        raise ProviderError("quota")

    def generate(self, prompt, *, size=(1024, 1024), seed=None):
        raise ProviderError("quota")


class _Text:
    def generate_json(self, prompt, schema, *, timeout=60.0):
        return {"ok": True}


class _Diffusion:
    prompt_format = "diffusion"

    def __init__(self):
        self.prompts = []

    def generate(self, prompt, *, size=(1024, 1024), seed=None, reference=None):
        self.prompts.append((prompt, reference))
        return b"img"


def test_texte_passe_au_moteur_suivant_et_signale_le_mode_degrade():
    chain = FallbackTextProvider([("gemini", _Broken()), ("ollama", _Text())])

    assert chain.generate_json("p", dict) == {"ok": True}
    assert chain.last_engine == "ollama"
    assert chain.degraded


def test_image_donne_le_prompt_de_diffusion_au_modele_de_diffusion():
    flux = _Diffusion()
    chain = FallbackImageProvider([("svg", _Broken()), ("flux", flux)])

    chain.generate("prompt svg", reference=[b"ref"], diffusion_prompt="diffusion prompt")

    assert flux.prompts == [("diffusion prompt", [b"ref"])]
    assert chain.last_engine == "flux"


def test_tous_les_moteurs_en_echec_leve_une_erreur_claire():
    with pytest.raises(ProviderError, match="Tous les moteurs"):
        FallbackImageProvider([("a", _Broken())]).generate("p")


def test_mode_auto_demarre_sans_aucune_cle():
    settings = Settings(_env_file=None, text_provider="auto", image_provider="auto")

    text = build_text_provider(settings)
    image = build_image_provider(settings)

    assert [name for name, _ in text.providers] == ["ollama", "secours"]
    assert [name for name, _ in image.providers] == ["flux"]


def test_vae_palettes_decode_cinq_couleurs_et_separe_les_ambiances():
    palette = palette_vae.decode([0.0, 0.0])
    anchors = {mood: palette_vae.anchor(mood) for mood in palette_vae.MOODS}

    assert len(palette) == 5 and all(re.fullmatch(r"#[0-9a-f]{6}", c) for c in palette)
    points = list(anchors.values())
    distances = [
        sum((a - b) ** 2 for a, b in zip(p, q)) ** 0.5
        for i, p in enumerate(points) for q in points[i + 1 :]
    ]
    assert min(distances) > 0.5  # chaque ambiance a sa région du plan latent


def test_vae_palettes_ambiance_sombre_plus_sombre_que_joyeuse():
    def brightness(palette):
        return sum(int(c[i : i + 2], 16) for c in palette for i in (1, 3, 5))

    dark = palette_vae.decode(palette_vae.anchor("mysterieuse"))
    bright = palette_vae.decode(palette_vae.anchor("joyeuse"))
    assert brightness(dark) < brightness(bright)


def test_palette_for_est_deterministe():
    assert palette_vae.palette_for("epique", 42) == palette_vae.palette_for("epique", 42)


@pytest.mark.skipif(not screentone_gan.WEIGHTS.exists(), reason="poids du DCGAN absents")
def test_dcgan_produit_une_texture_teintee_differente_par_graine():
    a = screentone_gan.texture(1, size=(200, 120), ink="#000000", paper="#ffffff")
    b = screentone_gan.texture(2, size=(200, 120), ink="#000000", paper="#ffffff")

    assert a.size == (200, 120)
    assert a.tobytes() != b.tobytes()


def test_api_moteurs_et_carte_latente(client):
    engines = client.get("/api/v1/engines").json()
    assert engines["image"] == ["mock"]

    data = client.get("/api/v1/generative/palette-map").json()
    assert len(data["grid"]) == 9 and len(data["grid"][0]) == 9
    assert set(data["anchors"]) == set(palette_vae.MOODS)


def test_api_bd_generee_a_une_palette_que_l_on_peut_deplacer(client):
    story = client.post(
        "/api/v1/generate",
        json={"idea": "un phare", "genre": "aventure", "style": "comics",
              "audience": "enfant", "language": "fr", "panel_count": 2,
              "mood": "mysterieuse", "with_images": False},
    ).json()
    assert len(story["palette"]) == 5 and story["trame_seed"] is not None

    moved = client.post(
        f"/api/v1/projects/{story['project_id']}/palette", json={"z": [2.0, 2.0]}
    ).json()
    assert moved["palette_z"] == [2.0, 2.0]
    assert moved["palette"] == palette_vae.decode([2.0, 2.0])

    if screentone_gan.WEIGHTS.exists():
        png = client.get(f"/api/v1/projects/{story['project_id']}/trame.png?w=128&h=64")
        assert png.status_code == 200 and png.content.startswith(b"\x89PNG")


def test_laboratoire_ne_montre_que_les_cases_de_diffusion(client):
    story = client.post(
        "/api/v1/generate",
        json={"idea": "un phare", "genre": "aventure", "style": "comics",
              "audience": "enfant", "language": "fr", "panel_count": 2},
    ).json()
    assert client.get("/api/v1/lab/status").json()["diffusion"]["samples"] == []

    story["scenes"][0]["panels"][0]["moteur"] = "FLUX.1-Kontext-dev"
    client.put(f"/api/v1/projects/{story['project_id']}", json={"story": story})

    samples = client.get("/api/v1/lab/status").json()["diffusion"]["samples"]
    assert samples == [story["scenes"][0]["panels"][0]["image_url"]]


def test_scenario_de_secours_est_signale(client, tmp_path):
    from storyworld.api.main import app, get_settings

    # Pas de clé Gemini, Ollama injoignable : le scénario de secours répond.
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, text_provider="auto", image_provider="mock",
        ollama_base_url="http://127.0.0.1:9", data_dir=tmp_path,
    )
    data = client.post(
        "/api/v1/generate",
        json={"idea": "un phare", "genre": "aventure", "style": "comics",
              "audience": "enfant", "language": "fr", "panel_count": 2, "with_images": False},
    ).json()

    assert data["warnings"][0]["code"] == "moteur_secours"


def test_auto_images_sans_secours_svg_meme_avec_cle_gemini():
    settings = Settings(_env_file=None, image_provider="auto", gemini_api_key="cle")

    assert [name for name, _ in build_image_provider(settings).providers] == ["flux"]


def test_message_de_case_en_attente_selon_l_erreur():
    from storyworld.services.story_generator import _panel_error

    assert "Quota FLUX" in _panel_error(ProviderError("quota GPU gratuit (ZeroGPU) épuisé"))
    assert "indisponible" in _panel_error(ProviderError("timeout"))
