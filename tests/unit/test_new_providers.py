"""NVIDIA FLUX, Pollinations FLUX.2 klein, Groq, mémoire des quotas : HTTP simulé."""

from __future__ import annotations

import base64
import io
import json

import httpx
import pytest
from PIL import Image

from storyworld.config import Settings
from storyworld.providers import quota
from storyworld.providers.base import ProviderError
from storyworld.providers.fallback import FallbackImageProvider
from storyworld.providers.nvidia_flux import NvidiaFluxImageProvider
from storyworld.providers.pollinations_flux import PollinationsFluxImageProvider
from storyworld.providers.registry import build_image_provider, build_text_provider
from storyworld.services.panel_judge import build_judge


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(out, format="PNG")
    return out.getvalue()


def test_nvidia_texte_vers_image_sans_seed_et_refuse_les_references():
    calls: list = []

    def handler(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={"artifacts": [{"base64": base64.b64encode(_png()).decode(),
                                                        "finishReason": "SUCCESS"}]})

    provider = NvidiaFluxImageProvider("k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert provider.generate("robot", size=(768, 1000), seed=4).startswith(b"\x89PNG")
    assert "seed" not in calls[0] and (calls[0]["width"], calls[0]["height"]) == (768, 1024)
    with pytest.raises(ProviderError, match="pas de portrait"):
        provider.generate("robot", reference=[_png()])


def test_pollinations_envoie_les_portraits_une_seule_fois():
    uploads, generations = [], []

    def handler(request):
        if request.url.host == "media.pollinations.ai":
            uploads.append(request)
            return httpx.Response(200, json={"url": f"https://media.pollinations.ai/{len(uploads)}"})
        generations.append(request)
        return httpx.Response(200, content=_png(), headers={"content-type": "image/png"})

    provider = PollinationsFluxImageProvider("sk_x", client=httpx.Client(transport=httpx.MockTransport(handler)))
    a, b = _png(), _png() + b"different"
    provider.generate("cat and monkey", reference=[a, b], seed=2)
    provider.generate("cat again", reference=[a], seed=3)

    assert len(uploads) == 2  # le premier portrait est réutilisé depuis le cache
    params = generations[0].url.params
    assert params["model"] == "klein" and params["image"].count(",") == 1
    assert generations[0].headers["authorization"] == "Bearer sk_x"
    assert provider.last_meta["references"] == 1


def test_quota_journalier_met_en_pause_et_la_chaine_passe_au_suivant():
    class Exhausted:
        prompt_format = "diffusion"
        calls = 0

        def generate(self, prompt, *, size=(1024, 1024), seed=None, reference=None):
            Exhausted.calls += 1
            raise ProviderError("HTTP 429 : you have used up your daily free allocation")

    class Working:
        prompt_format = "diffusion"

        def generate(self, prompt, *, size=(1024, 1024), seed=None, reference=None):
            return _png()

    chain = FallbackImageProvider([("cloudflare", Exhausted()), ("flux", Working())])
    chain.generate("a")
    chain.generate("b")

    assert Exhausted.calls == 1  # en pause après le premier refus
    assert "cloudflare" in quota.status()


def test_limite_par_minute_pause_courte_et_panne_sans_pause():
    quota.penalize("groq", ProviderError("429 Rate limit reached: tokens per minute (TPM)"))
    quota.penalize("nvidia", ProviderError("HTTP 500 : erreur interne"))
    assert quota.is_paused("groq") and not quota.is_paused("nvidia")


def test_chaines_completes_avec_toutes_les_cles():
    settings = Settings(
        _env_file=None, text_provider="auto", image_provider="auto", gemini_api_key="g",
        cloudflare_account_id="acc", cloudflare_api_token="cf", groq_api_key="gq",
        nvidia_api_key="nv", pollinations_token="sk",
    )
    assert [n for n, _ in build_text_provider(settings).providers] == [
        "groq", "cloudflare", "gemini", "ollama", "secours"]
    assert [n for n, _ in build_image_provider(settings).providers] == [
        "nvidia", "pollinations", "cloudflare", "flux"]
    assert [n for n, _ in build_judge(settings).askers] == ["nvidia", "groq", "cloudflare", "gemini"]


def test_preflight_sans_cle_et_sans_reseau(monkeypatch):
    from storyworld import preflight

    def offline(*args, **kwargs):
        raise httpx.ConnectError("hors ligne")

    monkeypatch.setattr(preflight.httpx, "get", offline)
    monkeypatch.setattr(preflight.httpx, "post", offline)
    results = {name: ok for name, ok, _ in preflight.checks(Settings(_env_file=None, identity_check=False))}

    assert results["Texte · Groq gpt-oss-120b"] is None  # non configuré
    assert results["Texte local · Ollama"] is False  # erreur réseau signalée, pas d'exception
