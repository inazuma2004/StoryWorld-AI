"""Cohérence visuelle : apparence, côté du locuteur et portraits transmis."""

from pathlib import Path

from storyworld.domain.models import CharacterDraft, PanelDraft, SceneDraft
from storyworld.services.image_generator import ImageGenerator
from storyworld.services.prompt_builder import build_image_prompt, build_portrait_prompt

LEILA = CharacterDraft(
    name="Leila",
    apparence="fille de 12 ans, peau mate, cheveux noirs bouclés",
    role="héroïne",
    personnalite="curieuse",
    vetements="salopette bleue",
    couleurs="bleu et jaune",
    attributs_distinctifs="lunettes rondes",
)


def _scene(bulle="droite", dialogue="Bonjour !"):
    panel = PanelDraft(
        numero=1,
        description_visuelle="Leila dans un jardin",
        cadrage="gros plan",
        dialogue=dialogue,
        personnages=["Leila"],
        bulle=bulle,
    )
    return SceneDraft(numero=1, description="Jardin", panels=[panel]), panel


def test_prompt_image_reprend_apparence_cadrage_et_cote_du_locuteur():
    scene, panel = _scene()
    prompt = build_image_prompt(scene, [LEILA], "manga", 1, panel=panel)
    assert "cheveux noirs bouclés" in prompt
    assert "gros plan" in prompt
    assert "côté droite" in prompt


def test_prompt_image_sans_dialogue_ne_reserve_pas_de_bulle():
    scene, panel = _scene(dialogue="")
    assert "Pas de dialogue" in build_image_prompt(scene, [LEILA], "manga", 1, panel=panel)


def test_portrait_est_une_fiche_en_pied():
    prompt = build_portrait_prompt(LEILA, "comics")
    assert "en pied" in prompt and "cheveux noirs bouclés" in prompt


class _RefProvider:
    def __init__(self):
        self.reference = None

    def generate(self, prompt, *, size=(1024, 1024), seed=None, reference=None):
        self.reference = reference
        from io import BytesIO

        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (8, 8)).save(buffer, format="PNG")
        return buffer.getvalue()


def test_image_generator_transmet_tous_les_portraits(tmp_path: Path):
    portraits = []
    for name in ("a", "b"):
        path = tmp_path / f"{name}.png"
        path.write_bytes(b"portrait-" + name.encode())
        portraits.append(path)
    provider = _RefProvider()
    scene, panel = _scene()
    ImageGenerator(provider, tmp_path / "out").generate_panel_image(
        scene, [LEILA], "manga", 1, panel=panel, reference=portraits
    )
    assert provider.reference == [b"portrait-a", b"portrait-b"]
