"""Tests du provider image Gemini (client injectable, aucun appel réseau)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from storyworld.providers.base import ProviderError
from storyworld.providers.gemini_image import GeminiImageProvider, _aspect_ratio


def _response(data: bytes) -> SimpleNamespace:
    part = SimpleNamespace(inline_data=SimpleNamespace(data=data, mime_type="image/png"))
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))]
    )


def test_aspect_ratio_depuis_la_taille():
    assert _aspect_ratio((1024, 1024)) == "1:1"
    assert _aspect_ratio((1024, 768)) == "4:3"
    assert _aspect_ratio((768, 1024)) == "3:4"
    assert _aspect_ratio((1280, 720)) == "16:9"
    assert _aspect_ratio((720, 1280)) == "9:16"


def test_gemini_image_retourne_les_octets():
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = _response(b"image-bytes")
    provider = GeminiImageProvider(api_key="test-key", client=mock_client)

    data = provider.generate("un robot jardinier", size=(1024, 1024))

    assert data == b"image-bytes"
    call = mock_client.models.generate_content.call_args
    assert call.kwargs["model"] == "gemini-3.1-flash-image"
    assert call.kwargs["config"].response_modalities == ["IMAGE"]
    assert call.kwargs["config"].image_config.aspect_ratio == "1:1"


def test_gemini_image_bascule_sur_le_modele_de_secours():
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        Exception("429 quota"),
        _response(b"fallback"),
    ]
    provider = GeminiImageProvider(
        api_key="test-key",
        model="principal",
        quota_retries=0,
        fallback_models=("secours",),
        client=mock_client,
    )

    data = provider.generate("un robot")

    assert data == b"fallback"
    assert provider.models() == ["principal", "secours"]


def test_gemini_image_sans_image_leve_provider_error():
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[]))]
    )
    provider = GeminiImageProvider(
        api_key="test-key", fallback_models=(), client=mock_client
    )

    with pytest.raises(ProviderError):
        provider.generate("un robot")
