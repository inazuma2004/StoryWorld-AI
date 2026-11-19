"""Arabe (formes liées, droite à gauche) et répartition des cases en planches."""

from __future__ import annotations

from storyworld.domain.models import StoryBrief, StoryDraft
from storyworld.providers.mock import MockTextProvider
from storyworld.services.arabic import is_rtl, visual
from storyworld.services.composer import Composer
from storyworld.services.exporter import LABELS, Exporter


def test_lettres_arabes_liees_et_ordre_visuel():
    # مرحبا : initiale, finale, initiale, médiane, finale ; puis ordre inversé.
    assert visual("مرحبا") == "ﺎﺒﺣﺮﻣ"
    assert visual("لا") == "ﻻ"  # ligature lam-alef
    assert visual("Bonjour !") == "Bonjour !"
    assert is_rtl("مرحبا") and not is_rtl("Bonjour")


def test_texte_mixte_garde_les_passages_latins_et_les_parentheses():
    assert visual("لينا (Héroïne) : douce").startswith("douce : (Héroïne) ")
    assert visual("المؤلف : Lamzouri Ishak & Amrani Ismail").startswith(
        "Lamzouri Ishak & Amrani Ismail : "
    )


def test_planches_equilibrees_sans_case_isolee():
    composer = Composer()
    sizes = {n: [len(page) for page in composer._split_pages(list(range(n)))] for n in range(1, 13)}

    assert sizes[1] == [1] and sizes[4] == [4]
    assert sizes[5] == [3, 2] and sizes[9] == [3, 3, 3] and sizes[12] == [4, 4, 4]
    assert all(min(pages) >= 2 for n, pages in sizes.items() if n >= 2)


def _story(language: str) -> StoryDraft:
    story = StoryDraft.model_validate(MockTextProvider().generate_json("", StoryDraft))
    story.brief = StoryBrief(
        idea="Un robot jardinier", genre="aventure", style="comics", audience="enfant",
        language=language, panel_count=4, author="Test",
    )
    if language == "ar":
        story.title, story.synopsis = "حارس الحدائق", "روبوت يحمي الحدائق."
        for panel in story.panels():
            panel.dialogue = "مرحبا يا صديقتي!"
    return story


def test_export_pdf_arabe_et_anglais(tmp_path):
    for language in ("ar", "en"):
        story = _story(language)
        pages = Composer().compose_story(story, {}, tmp_path / language)
        pdf = Exporter().export_pdf(story, pages, tmp_path / f"{language}.pdf")
        assert pdf.stat().st_size > 1000
    assert LABELS["en"][1] == "Characters"


def test_prompt_de_diffusion_sans_francais():
    from storyworld.domain.models import SceneDraft
    from storyworld.services.prompt_builder import build_diffusion_prompt, shot_en

    story = StoryDraft.model_validate(MockTextProvider().generate_json("", StoryDraft))
    scene = SceneDraft.model_validate({**story.scenes[0].model_dump(),
                                       "description": "l'alerte d'oxygène retentit"})
    panel = scene.panels[0]
    panel.visual_en, panel.cadrage = "Wide view of a dark space station", "plan large"
    prompt = build_diffusion_prompt(scene, story.characters, "comics", panel)

    assert "retentit" not in prompt and "plan large" not in prompt
    assert "wide shot" in prompt and "nothing written" in prompt
    assert "speech" not in prompt and "speaking" not in prompt
    assert shot_en("Très gros plan sur le visage") == "extreme close-up"


def test_caracteres_typographiques_normalises():
    assert visual("R‑2 arrive !") == "R-2 arrive !"
