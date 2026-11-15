"""Provider de diffusion FLUX (Spaces Hugging Face) : protocole Gradio simulé."""

from __future__ import annotations

import io
import json

import httpx
import pytest
from PIL import Image

from storyworld.providers.base import ProviderError
from storyworld.providers.flux_space import (
    KONTEXT_SPACE,
    SCHNELL_SPACE,
    FluxSpaceImageProvider,
    compose_references,
    parse_result_url,
)


def _png(color="red", size=(64, 64)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


def _sse(url: str) -> str:
    return f'event: heartbeat\ndata: null\n\nevent: complete\ndata: [{{"url": "{url}"}}, 1]\n'


def _client(calls: list, kontext_error: bool = False) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append((request.method, url, request.headers.get("authorization")))
        if url.endswith("/gradio_api/upload"):
            return httpx.Response(200, json=["/tmp/ref.png"])
        if request.method == "POST" and "/gradio_api/call/infer" in url:
            calls.append(("data", json.loads(request.content)["data"]))
            return httpx.Response(200, json={"event_id": "abc"})
        if url.startswith(KONTEXT_SPACE) and url.endswith("/abc"):
            if kontext_error:
                return httpx.Response(200, text='event: error\ndata: "GPU quota exceeded"\n')
            return httpx.Response(200, text=_sse(f"{KONTEXT_SPACE}/file=k.webp"))
        if url.endswith("/abc"):
            return httpx.Response(200, text=_sse(f"{SCHNELL_SPACE}/file=s.webp"))
        if "file=" in url:
            return httpx.Response(200, content=_png())
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_sans_reference_utilise_schnell_avec_le_token():
    calls: list = []
    provider = FluxSpaceImageProvider(token="hf_x", client=_client(calls))

    image = provider.generate("a comic panel", size=(768, 512), seed=7)

    assert image.startswith(b"\x89PNG")
    posted = next(c for c in calls if c[0] == "data")[1]
    assert posted == ["a comic panel", 7, False, 768, 512, 4]
    assert all(c[2] == "Bearer hf_x" for c in calls if c[0] in ("GET", "POST"))
    assert provider.last_meta["model"] == "FLUX.1-schnell"


def test_avec_reference_utilise_kontext_image_vers_image():
    calls: list = []
    provider = FluxSpaceImageProvider(client=_client(calls))

    provider.generate("same girl running", seed=3, reference=[_png()])

    assert any(c[0] == "POST" and c[1].endswith("/gradio_api/upload") for c in calls)
    posted = next(c for c in calls if c[0] == "data")[1]
    assert posted[0]["path"] == "/tmp/ref.png"
    assert posted[1:4] == ["same girl running", 3, False]
    assert provider.last_meta["model"] == "FLUX.1-Kontext-dev"


def test_kontext_epuise_bascule_sur_schnell():
    calls: list = []
    provider = FluxSpaceImageProvider(client=_client(calls, kontext_error=True))

    provider.generate("same girl running", reference=[_png()])

    assert provider.last_meta["model"] == "FLUX.1-schnell"
    assert "quota" in provider.last_meta["kontext_error"]


def test_parse_result_url_erreur_du_space():
    with pytest.raises(ProviderError, match="quota"):
        parse_result_url('event: error\ndata: {"error": "GPU quota exceeded"}\n')
    with pytest.raises(ProviderError):
        parse_result_url("event: heartbeat\ndata: null\n")


def test_compose_references_deux_portraits_cote_a_cote():
    sheet = Image.open(io.BytesIO(compose_references([_png("red"), _png("blue")])))

    assert sheet.size == (1024, 1024)
    assert sheet.getpixel((256, 512))[0] > 200  # portrait rouge à gauche
    assert sheet.getpixel((768, 512))[2] > 200  # portrait bleu à droite


def test_quota_du_token_epuise_relance_en_anonyme(monkeypatch):
    from storyworld.providers import flux_space

    monkeypatch.setattr(flux_space, "_token_exhausted_on", None)
    calls: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization")
        url = str(request.url)
        calls.append(auth)
        if request.method == "POST":
            return httpx.Response(200, json={"event_id": "abc"})
        if url.endswith("/abc"):
            if auth:
                return httpx.Response(200, text="event: error\ndata: null\n")
            return httpx.Response(200, text=_sse(f"{SCHNELL_SPACE}/file=s.webp"))
        return httpx.Response(200, content=_png())

    provider = FluxSpaceImageProvider(
        token="hf_x", client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    assert provider.generate("a cat").startswith(b"\x89PNG")
    assert provider.use_token is False
    assert calls[-1] is None
    # Les requêtes suivantes de la journée partent directement en anonyme.
    assert FluxSpaceImageProvider(token="hf_x").use_token is False
