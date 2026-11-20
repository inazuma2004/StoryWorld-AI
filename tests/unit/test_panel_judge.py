"""Juge visuel : réimpression des images ratées, meilleure image gardée."""

from __future__ import annotations

from PIL import Image

from storyworld.config import Settings
from storyworld.domain.models import StoryBrief
from storyworld.providers.mock import MockImageProvider, MockTextProvider
from storyworld.services.panel_judge import Verdict, build_judge, parse_verdict
from storyworld.services.story_generator import StoryGenerator
from storyworld.storage import Repository, create_session_factory


class _ScriptedJudge:
    """Rend les verdicts prévus, dans l'ordre, pour les cases comme pour les portraits."""

    def __init__(self, verdicts: list[Verdict]):
        self.verdicts = list(verdicts)
        self.calls = 0

    def _next(self) -> Verdict:
        self.calls += 1
        return self.verdicts.pop(0) if self.verdicts else Verdict(score=9)

    def review_panel(self, image, refs, request, cast):
        return self._next()

    def review_portrait(self, image, sheet):
        return Verdict(score=9)  # les portraits passent ; les verdicts prévus visent les cases


def _generator(tmp_path, judge, retries=2):
    settings = Settings(
        _env_file=None, text_provider="mock", image_provider="mock", data_dir=tmp_path,
        panel_judge_retries=retries,
    )
    repo = Repository(create_session_factory(tmp_path / "db.sqlite"))
    provider = MockImageProvider()
    return StoryGenerator(MockTextProvider(), provider, repo, settings, judge=judge), provider


def _story(generator):
    brief = StoryBrief(idea="un robot jardinier", genre="aventure", style="manga",
                       audience="enfant", language="fr", panel_count=4)
    story = generator.generate(brief, with_images=False)
    generator.generate_portraits(story)
    return story


def test_case_avec_faux_texte_reimprimee_puis_acceptee(tmp_path):
    judge = _ScriptedJudge([Verdict(score=9, has_text=True), Verdict(score=8)])
    generator, provider = _generator(tmp_path, judge)
    story = _story(generator)
    before = provider.call_count

    panel = generator.generate_panel(story, 1, new_version=False)

    assert provider.call_count - before == 2  # premier dessin rejeté, second accepté
    assert panel.status == "generated" and panel.note_ia == 8


def test_toutes_les_tentatives_ratees_garde_la_meilleure(tmp_path):
    # Personnages conformes, mise en scène faible : une seule relance, meilleure gardée.
    judge = _ScriptedJudge([Verdict(score=3), Verdict(score=6), Verdict(score=5)])
    generator, provider = _generator(tmp_path, judge, retries=2)
    story = _story(generator)
    before = provider.call_count

    panel = generator.generate_panel(story, 1, new_version=False)

    assert provider.call_count - before == 2
    assert panel.status == "generated" and panel.note_ia == 6


def test_juge_indisponible_une_seule_image(tmp_path):
    judge = _ScriptedJudge([Verdict(available=False)])
    generator, provider = _generator(tmp_path, judge)
    story = _story(generator)
    before = provider.call_count

    generator.generate_panel(story, 1, new_version=False)

    assert provider.call_count - before == 1


def test_lecture_robuste_du_verdict():
    assert parse_verdict("pas du json").available is False
    verdict = parse_verdict('{"score": 15, "has_text": true, "defects": ["lettres"]}')
    assert verdict.score == 10 and verdict.has_text and not verdict.passes(7)
    assert parse_verdict('{"score": 8}').passes(7)


def test_pas_de_juge_sans_cle_ni_en_mode_mock():
    assert build_judge(Settings(_env_file=None, image_provider="mock")) is None
    assert build_judge(Settings(_env_file=None, image_provider="auto")) is None


def test_chaine_de_juges_relais_et_json_entoure():
    from storyworld.services.panel_judge import PanelJudge

    def broken(prompt, images):
        raise RuntimeError("503")

    def wrapped(prompt, images):
        return 'Voici : ```json\n{"score": 3, "has_text": true}\n```'

    verdict = PanelJudge([("cloudflare", broken), ("gemini", wrapped)]).review_portrait(b"x", "sheet")
    assert verdict.available and verdict.score == 3 and verdict.has_text
    assert PanelJudge([("cloudflare", broken)]).review_portrait(b"x", "s").available is False


def test_juge_cloudflare_avant_gemini():
    settings = Settings(
        _env_file=None, image_provider="auto", cloudflare_account_id="acc",
        cloudflare_api_token="tok", gemini_api_key="cle",
    )
    assert [name for name, _ in build_judge(settings).askers] == ["cloudflare", "gemini"]


def test_ressemblance_sous_le_seuil_reimprime(tmp_path):
    judge = _ScriptedJudge([Verdict(score=9, similarity=40), Verdict(score=8, similarity=88)])
    generator, provider = _generator(tmp_path, judge)
    story = _story(generator)
    before = provider.call_count

    panel = generator.generate_panel(story, 1, new_version=False)

    assert provider.call_count - before == 2
    assert panel.ressemblance == 88
    assert parse_verdict('{"similarity": 0.85}').similarity == 85


def test_case_sans_portrait_cree_d_abord_les_portraits(tmp_path):
    generator, _ = _generator(tmp_path, None)
    brief = StoryBrief(idea="un robot jardinier", genre="aventure", style="manga",
                       audience="enfant", language="fr", panel_count=4)
    story = generator.generate(brief, with_images=False)
    panel = next(p for p in story.panels() if p.personnages)

    generator.generate_panel(story, panel.numero, new_version=False)

    present = [c for c in story.characters if c.name in panel.personnages]
    assert all(c.portrait_path for c in present) and panel.status == "generated"


def test_portrait_impossible_la_case_attend(tmp_path):
    from storyworld.providers.base import ProviderError

    generator, provider = _generator(tmp_path, None)
    brief = StoryBrief(idea="un robot jardinier", genre="aventure", style="manga",
                       audience="enfant", language="fr", panel_count=4)
    story = generator.generate(brief, with_images=False)
    panel = next(p for p in story.panels() if p.personnages)

    def broken(*args, **kwargs):
        raise ProviderError("quota")

    provider.generate = broken
    generator.generate_panel(story, panel.numero, new_version=False)

    assert panel.status == "error" and "Portrait de référence" in panel.erreur
    assert not panel.image_path


def test_dinov2_sous_le_seuil_reimprime(tmp_path):
    values = iter([0.41, 0.78])
    settings = Settings(_env_file=None, text_provider="mock", image_provider="mock", data_dir=tmp_path)
    repo = Repository(create_session_factory(tmp_path / "db.sqlite"))
    provider = MockImageProvider()
    generator = StoryGenerator(
        MockTextProvider(), provider, repo, settings,
        judge=_ScriptedJudge([]), identity=lambda image, refs: next(values),
    )
    story = _story(generator)
    panel = next(p for p in story.panels() if p.personnages)
    before = provider.call_count

    generator.generate_panel(story, panel.numero, new_version=False)

    assert provider.call_count - before == 2  # 0,41 < 0,55 : réimprimée ; 0,78 acceptée
    assert panel.identite == 0.78


def test_dinov2_jamais_charge_en_mode_mock():
    from storyworld.services.identity import build_identity, windows

    assert build_identity(Settings(_env_file=None, image_provider="mock")) is None
    assert len(windows(Image.new("RGB", (1024, 1024)))) >= 30


def test_personnage_toujours_different_la_case_attend(tmp_path):
    judge = _ScriptedJudge([Verdict(score=9, similarity=30)] * 3)
    generator, _ = _generator(tmp_path, judge)
    story = _story(generator)
    panel = next(p for p in story.panels() if p.personnages)

    generator.generate_panel(story, panel.numero, new_version=False)

    assert panel.status == "error" and "ressemblance" in panel.erreur
    assert panel.ressemblance == 30  # la mesure reste visible pour comprendre le refus


def test_portrait_imparfait_garde_comme_reference(tmp_path):
    class TextPortraitJudge(_ScriptedJudge):
        def review_portrait(self, image, sheet):
            return Verdict(score=6, has_text=True)

    generator, _ = _generator(tmp_path, TextPortraitJudge([]))
    story = generator.generate(StoryBrief(idea="un robot jardinier", genre="aventure",
                                          style="manga", audience="enfant", language="fr",
                                          panel_count=4), with_images=False)
    generator.generate_portraits(story)

    assert all(c.portrait_path for c in story.characters)


def test_comptage_detecte_un_personnage_dedouble():
    assert not parse_verdict('{"score": 9, "counts": {"Lina": 2, "Pico": 1, "extra": 0}}').same_characters
    assert not parse_verdict('{"score": 9, "counts": {"Lina": 1, "extra": 1}}').same_characters
    assert parse_verdict('{"score": 9, "counts": {"Lina": 1, "Pico": 1, "extra": 0}}').same_characters


def test_note_inutilisable_jamais_acceptee(tmp_path):
    judge = _ScriptedJudge([Verdict(score=3), Verdict(score=2), Verdict(score=4)])
    generator, _ = _generator(tmp_path, judge)
    story = _story(generator)

    panel = generator.generate_panel(story, 1, new_version=False)

    assert panel.status == "error"  # personnages fusionnés notés 2-4 : la case attend
    # Personnages fusionnés (tortue avec la casquette du garçon) : non conforme.
    assert not parse_verdict('{"score": 6, "merged": true}').same_characters
