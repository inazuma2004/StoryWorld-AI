"""Provider Cloudflare Workers AI (FLUX.1 schnell, FLUX.2 klein) : HTTP simulé."""

from __future__ import annotations

import base64
import io
import json

import httpx
import pytest
from PIL import Image

from storyworld.config import Settings
from storyworld.providers.base import ProviderError
from storyworld.providers.cloudflare_flux import CloudflareFluxImageProvider
from storyworld.providers.registry import build_image_provider


def _png(size=(900, 900)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, format="PNG")
    return out.getvalue()


def _provider(calls, status=200):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if status != 200:
            return httpx.Response(status, json={"errors": [{"message": "daily limit"}]})
        return httpx.Response(200, json={"result": {"image": base64.b64encode(_png()).decode()}})

    return CloudflareFluxImageProvider(
        "acc", "tok", client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_portrait_par_schnell_en_json():
    calls: list = []
    image = _provider(calls).generate("a girl", seed=7)

    assert image.startswith(b"\x89PNG")
    request = calls[0]
    assert str(request.url).endswith("/accounts/acc/ai/run/@cf/black-forest-labs/flux-1-schnell")
    assert request.headers["authorization"] == "Bearer tok"
    assert json.loads(request.content) == {"prompt": "a girl", "steps": 8}


def test_case_par_klein_avec_references_reduites():
    calls: list = []
    provider = _provider(calls)

    provider.generate("same girl", reference=[_png(), _png()], seed=3)

    body = calls[0].content
    assert "flux-2-klein" in str(calls[0].url)
    assert b'name="input_image_0"' in body and b'name="input_image_1"' in body
    assert b'name="prompt"' in body
    # 2 portraits en pied + leurs 2 gros plans de visage.
    assert b'name="input_image_3"' in body
    assert provider.last_meta["references"] == 4

    provider.generate("three friends", reference=[_png(), _png(), _png()], seed=3)
    assert provider.last_meta["references"] == 3  # pas de place pour les gros plans


def test_quota_epuise_devient_provider_error():
    with pytest.raises(ProviderError, match="429"):
        _provider([], status=429).generate("a girl")


def test_mode_auto_met_cloudflare_en_tete_quand_configure():
    settings = Settings(
        _env_file=None, image_provider="auto", cloudflare_account_id="acc",
        cloudflare_api_token="tok",
    )

    names = [name for name, _ in build_image_provider(settings).providers]

    assert names == ["cloudflare", "flux"]


def test_texte_cloudflare_json_sans_null_et_chaine_auto():
    from storyworld.providers.cloudflare_text import CloudflareTextProvider
    from storyworld.providers.registry import build_text_provider

    calls: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        content = 'Voici : {"title": "T", "status": null, "scenes": [{"numero": 1, "favori": null}]}'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    provider = CloudflareTextProvider(
        "acc", "tok", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    data = provider.generate_json("prompt", dict)

    assert data == {"title": "T", "scenes": [{"numero": 1}]}
    assert calls[0]["model"] == "@cf/openai/gpt-oss-120b"
    assert calls[0]["reasoning_effort"] == "low"

    settings = Settings(
        _env_file=None, text_provider="auto", cloudflare_account_id="acc",
        cloudflare_api_token="tok", gemini_api_key="cle",
    )
    names = [name for name, _ in build_text_provider(settings).providers]
    assert names == ["cloudflare", "gemini", "ollama", "secours"]
