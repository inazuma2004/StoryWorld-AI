import pytest
from pydantic import ValidationError

from storyworld.config import Settings


def test_defaults_use_mock_providers(monkeypatch):
    monkeypatch.delenv("STORYWORLD_TEXT_PROVIDER", raising=False)
    monkeypatch.delenv("STORYWORLD_IMAGE_PROVIDER", raising=False)
    settings = Settings(_env_file=None)
    assert settings.text_provider == "mock"
    assert settings.image_provider == "mock"


def test_gemini_requires_api_key(monkeypatch):
    monkeypatch.delenv("STORYWORLD_GEMINI_API_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, text_provider="gemini")


def test_gemini_image_requires_api_key(monkeypatch):
    monkeypatch.delenv("STORYWORLD_GEMINI_API_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, image_provider="gemini")


def test_hf_requires_token(monkeypatch):
    monkeypatch.delenv("STORYWORLD_HF_TOKEN", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, image_provider="hf")
