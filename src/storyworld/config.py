from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic.types import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STORYWORLD_", env_file=".env")

    # « auto » = chaîne de secours : texte Gemini → Ollama → scénario de secours ;
    # images diffusion FLUX → Gemini SVG. L'application démarre même sans clé.
    text_provider: Literal["mock", "gemini", "ollama", "auto"] = "mock"
    image_provider: Literal[
        "mock", "hf", "pollinations", "gemini", "gemini-svg", "flux", "cloudflare", "auto"
    ] = "mock"
    gemini_api_key: SecretStr | None = None
    gemini_text_model: str = "gemini-3.5-flash-lite"
    gemini_image_model: str = "gemini-3.1-flash-image"
    gemini_svg_model: str = "gemini-3.5-flash-lite"
    gemini_timeout: float = 60.0
    gemini_image_timeout: float = 120.0
    hf_token: SecretStr | None = None
    # Diffusion FLUX : étapes de débruitage de Kontext (image→image) et guidage.
    flux_kontext_steps: int = 16
    flux_kontext_guidance: float = 2.5
    # Cloudflare Workers AI (FLUX.1 schnell + FLUX.2 klein), 10 000 neurons/jour gratuits.
    cloudflare_account_id: str | None = None
    cloudflare_api_token: SecretStr | None = None
    cloudflare_text_model: str = "@cf/openai/gpt-oss-120b"
    pollinations_token: SecretStr | None = None
    nvidia_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    modelscope_api_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:1b"
    ollama_timeout: float = 180.0
    data_dir: Path = Path("data")
    max_panels: int = 12
    max_dialogue_chars: int = 120
    max_images_per_project: int = 60
    # gemini-svg : redessins autorisés après auto-critique (0 = désactivé) et note minimale.
    gemini_svg_critic_retries: int = 2
    gemini_svg_critic_threshold: int = 7
    # Sous cette note, l'image est rejetée et la case passe « à réimprimer ».
    gemini_svg_min_score: int = 4
    # Seconde passe du LLM qui relit et améliore le scénario avant illustration.
    story_revision: bool = True
    # Juge visuel (Gemini vision) : réimprime une image ratée avec une autre graine.
    panel_judge: bool = True
    panel_judge_model: str = "gemini-3.5-flash-lite"
    panel_judge_cloudflare_model: str = "@cf/mistralai/mistral-small-3.1-24b-instruct"
    panel_judge_retries: int = 2
    panel_judge_threshold: int = 7
    # Seuil de ressemblance (0-100) entre chaque personnage d'une case et son portrait.
    panel_similarity_threshold: int = 70
    # Second contrôle : similarité DINOv2 personnage/portrait (AUC 0,878). Plancher 0,55 :
    # 96 % des bonnes cases acceptées (0,64 en refusait 1 sur 5 à deux personnages).
    identity_check: bool = True
    identity_threshold: float = 0.55

    @model_validator(mode="after")
    def _check_provider_credentials(self) -> "Settings":
        if self.text_provider == "gemini" and not self.gemini_api_key:
            raise ValueError("GEMINI_API_KEY est requis quand text_provider=gemini")
        if self.image_provider == "gemini" and not self.gemini_api_key:
            raise ValueError("GEMINI_API_KEY est requis quand image_provider=gemini")
        if self.image_provider == "gemini-svg" and not self.gemini_api_key:
            raise ValueError("GEMINI_API_KEY est requis quand image_provider=gemini-svg")
        if self.image_provider == "hf" and not self.hf_token:
            raise ValueError("HF_TOKEN est requis quand image_provider=hf")
        return self


def get_settings() -> Settings:
    return Settings()
