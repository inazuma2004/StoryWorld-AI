"""Tests du provider image « gemini-svg » (client et renderer injectés)."""

from unittest.mock import MagicMock

import pytest

from storyworld.providers.base import ProviderError
from storyworld.providers.gemini_svg import GeminiSvgImageProvider

_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'


def _client(text: str = _SVG) -> MagicMock:
    client = MagicMock()
    client.models.generate_content.return_value = MagicMock(text=text)
    return client


def test_gemini_svg_rend_le_png():
    client = _client()
    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0, fallback_models=(), client=client, renderer=lambda s, size: b"PNG"
    )

    data = provider.generate("un robot jardinier", size=(512, 512))

    assert data == b"PNG"
    prompt = client.models.generate_content.call_args.kwargs["contents"]
    assert "SVG" in prompt
    assert "un robot jardinier" in prompt
    assert "Aucun texte" in prompt


def test_gemini_svg_bascule_sur_le_modele_de_secours():
    client = MagicMock()
    client.models.generate_content.side_effect = [
        Exception("503 high demand"),
        MagicMock(text=_SVG),
    ]
    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0,
        model="principal",
        quota_retries=0,

        fallback_models=("secours",),
        client=client,
        renderer=lambda s, size: b"PNG",
    )

    data = provider.generate("un robot")

    assert data == b"PNG"
    assert [
        call.kwargs["model"] for call in client.models.generate_content.call_args_list
    ] == ["principal", "secours"]


def test_gemini_svg_sans_svg_leve_provider_error():
    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0,
        fallback_models=(),
        client=_client("pas de svg"),
        renderer=lambda s, size: b"PNG",
    )

    with pytest.raises(ProviderError):
        provider.generate("un robot")


def test_gemini_svg_erreur_de_rendu_leve_provider_error():
    def _boom(_svg, _size):
        raise ProviderError("rendu impossible")

    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0,
        fallback_models=(),
        client=_client(),
        renderer=_boom,
    )

    with pytest.raises(ProviderError):
        provider.generate("un robot")


def test_gemini_svg_reessaie_apres_un_rendu_invalide():
    client = MagicMock()
    client.models.generate_content.side_effect = [
        MagicMock(text=_SVG),
        MagicMock(text=_SVG),
    ]
    appels = {"n": 0}

    def _renderer(_svg, _size):
        appels["n"] += 1
        if appels["n"] == 1:
            raise ProviderError("SVG invalide")
        return b"PNG"

    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0,
        fallback_models=(),
        attempts=2,
        client=client,
        renderer=_renderer,
    )

    assert provider.generate("un robot") == b"PNG"
    assert client.models.generate_content.call_count == 2
    second = client.models.generate_content.call_args_list[1].kwargs
    assert "ATTENTION" in second["contents"]
    assert second["config"].temperature == 0.4


def test_gemini_svg_joint_les_portraits_de_reference():
    client = _client()
    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0, fallback_models=(), client=client, renderer=lambda s, size: b"PNG"
    )

    provider.generate("case 2", reference=[b"\x89PNG-a", b"\x89PNG-b"])

    contents = client.models.generate_content.call_args.kwargs["contents"]
    assert isinstance(contents, list) and len(contents) == 3
    assert "IMAGES DE RÉFÉRENCE" in contents[0]


def test_gemini_svg_redessine_quand_le_critique_note_bas():
    client = MagicMock()
    client.models.generate_content.side_effect = [
        MagicMock(text=_SVG),
        MagicMock(text='{"score": 4, "defauts": ["ligne parasite"]}'),
        MagicMock(text=_SVG),
        MagicMock(text='{"score": 8, "defauts": []}'),
    ]
    renders = iter([b"PNG-1", b"PNG-2"])
    provider = GeminiSvgImageProvider(
        api_key="test-key", fallback_models=(), client=client,
        renderer=lambda s, size: next(renders),
    )

    assert provider.generate("une case") == b"PNG-2"
    assert provider.last_scores == [4, 8]
    second_draw = client.models.generate_content.call_args_list[2].kwargs["contents"]
    assert "ligne parasite" in second_draw


def test_gemini_svg_garde_la_meilleure_version():
    client = MagicMock()
    client.models.generate_content.side_effect = [
        MagicMock(text=_SVG),
        MagicMock(text='{"score": 6, "defauts": ["flou"]}'),
        MagicMock(text=_SVG),
        MagicMock(text='{"score": 3, "defauts": []}'),
    ]
    renders = iter([b"PNG-1", b"PNG-2"])
    provider = GeminiSvgImageProvider(
        api_key="test-key", fallback_models=(), client=client,
        renderer=lambda s, size: next(renders),
    )
    assert provider.generate("une case") == b"PNG-1"



def test_gemini_svg_attend_et_relance_sur_quota():
    client = MagicMock()
    client.models.generate_content.side_effect = [
        Exception("429 RESOURCE_EXHAUSTED"),
        MagicMock(text=_SVG),
    ]
    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0, fallback_models=(),
        client=client, renderer=lambda s, size: b"PNG",
    )
    assert provider.generate("une case") == b"PNG"
    assert client.models.generate_content.call_count == 2


def test_delai_de_relance_lu_dans_l_erreur_429():
    from storyworld.providers.rate_limit import retry_delay

    assert retry_delay(Exception("429 RESOURCE_EXHAUSTED ... Please retry in 19.8s.")) == 20.8
    assert retry_delay(Exception("400 INVALID_ARGUMENT")) is None



def test_quota_journalier_bascule_sans_attendre(monkeypatch):
    from storyworld.providers import rate_limit

    monkeypatch.setattr(rate_limit, "_exhausted", set())
    client = MagicMock()
    client.models.generate_content.side_effect = [
        Exception("429 RESOURCE_EXHAUSTED Generate content requests per day limit exceeded"),
        MagicMock(text=_SVG),
    ]
    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=0, model="principal", fallback_models=("secours",),
        client=client, renderer=lambda s, size: b"PNG",
    )
    assert provider.generate("une case") == b"PNG"
    assert provider.models() == ["secours"]



def test_image_trop_faible_est_refusee():
    client = MagicMock()
    client.models.generate_content.side_effect = [
        MagicMock(text=_SVG), MagicMock(text='{"score": 2, "defauts": ["cassé"]}'),
        MagicMock(text=_SVG), MagicMock(text='{"score": 3, "defauts": []}'),
        MagicMock(text=_SVG), MagicMock(text='{"score": 2, "defauts": []}'),
    ]
    provider = GeminiSvgImageProvider(
        api_key="test-key", critic_retries=2, fallback_models=(), client=client,
        renderer=lambda s, size: b"PNG",
    )
    with pytest.raises(ProviderError, match="refusée"):
        provider.generate("une case")
