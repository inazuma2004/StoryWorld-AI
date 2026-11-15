"""Relecture automatique du scénario : acceptée si la structure est conservée."""

from storyworld.config import Settings
from storyworld.domain.models import StoryBrief, StoryDraft
from storyworld.providers.mock import MockImageProvider, MockTextProvider
from storyworld.services.story_generator import StoryGenerator
from storyworld.storage import Repository, create_session_factory

BRIEF = StoryBrief(
    idea="un robot jardinier", genre="aventure", style="manga",
    audience="enfant", language="fr", panel_count=4,
)


class RevisingText(MockTextProvider):
    """Premier appel : storyboard ; second appel : relecture modifiée."""

    def __init__(self, drop_panel: bool):
        self.calls = 0
        self.drop_panel = drop_panel

    def generate_json(self, prompt, schema, *, timeout=60.0):
        self.calls += 1
        data = super().generate_json(prompt, schema)
        if self.calls == 2:
            data["scenes"][0]["panels"][0]["dialogue"] = "Réplique relue et améliorée."
            if self.drop_panel:
                data["scenes"].pop()
        return data


def _generator(tmp_path, text):
    settings = Settings(_env_file=None, text_provider="mock", image_provider="mock", data_dir=tmp_path)
    repo = Repository(create_session_factory(tmp_path / "db.sqlite"))
    return StoryGenerator(text, MockImageProvider(), repo, settings)


def test_relecture_acceptee_si_structure_identique(tmp_path):
    story = _generator(tmp_path, RevisingText(drop_panel=False)).generate(BRIEF, with_images=False)
    assert isinstance(story, StoryDraft)
    assert story.scenes[0].panels[0].dialogue == "Réplique relue et améliorée."


def test_relecture_rejetee_si_une_case_disparait(tmp_path):
    story = _generator(tmp_path, RevisingText(drop_panel=True)).generate(BRIEF, with_images=False)
    assert len(story.panels()) == 4
    assert story.scenes[0].panels[0].dialogue != "Réplique relue et améliorée."
