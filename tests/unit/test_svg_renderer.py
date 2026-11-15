"""Tests du rendu SVG (nettoyage, extraction et réparation)."""

import pytest

from storyworld.providers.base import ProviderError
from storyworld.services.svg_renderer import extract_svg, repair_svg, sanitize_svg

_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
    '<rect width="100" height="100" fill="#eee"/>'
    '<script>alert(1)</script>'
    '<image href="https://example.com/a.png"/>'
    '<circle cx="50" cy="50" r="20" fill="red" onclick="alert(2)"/>'
    "</svg>"
)


def test_extract_svg_depuis_un_bloc_markdown():
    text = "Voici le dessin :\n```svg\n<svg viewBox='0 0 10 10'></svg>\n```\nMerci"
    assert extract_svg(text) == "<svg viewBox='0 0 10 10'></svg>"


def test_extract_svg_retourne_none_sans_svg():
    assert extract_svg("pas de dessin ici") is None


def test_extract_svg_repare_un_svg_tronque():
    tronque = '<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10"/>'
    svg = extract_svg(tronque)

    assert svg is not None
    assert svg.startswith("<svg")
    assert svg.endswith("</svg>")
    assert sanitize_svg(svg, (100, 100)).count("<rect") == 1


def test_repair_svg_referme_les_elements_ouverts():
    svg = repair_svg('<svg viewBox="0 0 10 10"><g><circle cx="5" cy="5" r="2"/>')

    assert svg.endswith("</g></svg>")


def test_sanitize_svg_supprime_les_elements_actifs_et_externes():
    clean = sanitize_svg(_SVG, (200, 200))

    assert "<script" not in clean
    assert "alert" not in clean
    assert "example.com" not in clean
    assert "onclick" not in clean
    assert "<rect" in clean
    assert "<circle" in clean


def test_sanitize_svg_force_la_taille_demandee():
    clean = sanitize_svg(_SVG, (320, 240))

    assert 'width="320"' in clean
    assert 'height="240"' in clean
    assert 'viewBox="0 0 100 100"' in clean


def test_sanitize_svg_illisible_leve_provider_error():
    with pytest.raises(ProviderError):
        sanitize_svg("<svg><rect></svg>", (100, 100))
