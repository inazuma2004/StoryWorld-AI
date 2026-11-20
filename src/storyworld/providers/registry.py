"""Registre des providers texte et image."""

from __future__ import annotations

from storyworld.providers.base import ImageProvider, ProviderError, TextProvider


def build_text_provider(settings) -> TextProvider:  # type: ignore[valid-type]
    if settings.text_provider == "auto":
        from storyworld.providers.fallback import FallbackTextProvider
        from storyworld.providers.mock import MockTextProvider

        chain: list = []
        # Groq d'abord (secondes), puis Cloudflare (~40 s) ; Gemini gratuit varie de 10 à 150 s.
        if settings.groq_api_key:
            from storyworld.providers.cloudflare_text import ChatTextProvider

            chain.append(("groq", ChatTextProvider(
                "https://api.groq.com/openai/v1/chat/completions",
                settings.groq_api_key.get_secret_value(), "openai/gpt-oss-120b",
                max_tokens=4500, name="Groq",
            )))
        if settings.cloudflare_account_id and settings.cloudflare_api_token:
            from storyworld.providers.cloudflare_text import CloudflareTextProvider

            chain.append(("cloudflare", CloudflareTextProvider(
                settings.cloudflare_account_id,
                settings.cloudflare_api_token.get_secret_value(),
                model=settings.cloudflare_text_model,
            )))
        if settings.gemini_api_key:
            chain.append(("gemini", _gemini_text(settings)))
        from storyworld.providers.ollama import OllamaTextProvider

        chain.append(("ollama", OllamaTextProvider(
            base_url=settings.ollama_base_url, model=settings.ollama_model,
            timeout=settings.ollama_timeout,
        )))
        chain.append(("secours", MockTextProvider()))
        return FallbackTextProvider(chain)

    if settings.text_provider == "mock":
        from storyworld.providers.mock import MockTextProvider

        return MockTextProvider()

    if settings.text_provider == "gemini":
        if not settings.gemini_api_key:
            raise ProviderError(
                "GEMINI_API_KEY est requis pour utiliser text_provider=gemini"
            )
        return _gemini_text(settings)

    if settings.text_provider == "ollama":
        from storyworld.providers.ollama import OllamaTextProvider

        return OllamaTextProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout=settings.ollama_timeout,
        )

    raise ProviderError(
        f"Provider texte non implémenté : {settings.text_provider}"
    )


def _gemini_text(settings):
    from storyworld.providers.gemini import GeminiTextProvider

    return GeminiTextProvider(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_text_model,
        timeout=settings.gemini_timeout,
    )


def _flux(settings):
    from storyworld.providers.flux_space import FluxSpaceImageProvider

    return FluxSpaceImageProvider(
        token=settings.hf_token.get_secret_value() if settings.hf_token else None,
        kontext_steps=settings.flux_kontext_steps,
        kontext_guidance=settings.flux_kontext_guidance,
    )


def _cloudflare(settings):
    from storyworld.providers.cloudflare_flux import CloudflareFluxImageProvider

    if not (settings.cloudflare_account_id and settings.cloudflare_api_token):
        raise ProviderError(
            "STORYWORLD_CLOUDFLARE_ACCOUNT_ID et STORYWORLD_CLOUDFLARE_API_TOKEN sont requis"
        )
    return CloudflareFluxImageProvider(
        account_id=settings.cloudflare_account_id,
        api_token=settings.cloudflare_api_token.get_secret_value(),
    )


def _gemini_svg(settings):
    from storyworld.providers.gemini_svg import GeminiSvgImageProvider

    return GeminiSvgImageProvider(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_svg_model,
        timeout=settings.gemini_image_timeout,
        critic_retries=settings.gemini_svg_critic_retries,
        critic_threshold=settings.gemini_svg_critic_threshold,
        min_score=settings.gemini_svg_min_score,
    )


def build_image_provider(settings) -> ImageProvider:  # type: ignore[valid-type]
    if settings.image_provider == "auto":
        from storyworld.providers.fallback import FallbackImageProvider

        chain: list = []
        # NVIDIA : portraits et cases sans personnage (il refuse les portraits de référence).
        if settings.nvidia_api_key:
            from storyworld.providers.nvidia_flux import NvidiaFluxImageProvider

            chain.append(("nvidia", NvidiaFluxImageProvider(settings.nvidia_api_key.get_secret_value())))
        # Pollinations : cases avec les portraits en référence (FLUX.2 klein).
        if settings.pollinations_token:
            from storyworld.providers.pollinations_flux import PollinationsFluxImageProvider

            chain.append(("pollinations", PollinationsFluxImageProvider(
                settings.pollinations_token.get_secret_value()
            )))
        if settings.cloudflare_account_id and settings.cloudflare_api_token:
            chain.append(("cloudflare", _cloudflare(settings)))
        # Pas de secours SVG : qualité trop faible. Sans quota FLUX, la case attend
        # (« Réimprimer ») au lieu d'être dessinée en vectoriel.
        chain.append(("flux", _flux(settings)))
        return FallbackImageProvider(chain)

    if settings.image_provider == "flux":
        return _flux(settings)

    if settings.image_provider == "cloudflare":
        return _cloudflare(settings)

    if settings.image_provider == "mock":
        from storyworld.providers.mock import MockImageProvider

        return MockImageProvider()

    if settings.image_provider == "hf":
        if not settings.hf_token:
            raise ProviderError(
                "HF_TOKEN est requis pour utiliser image_provider=hf"
            )
        from storyworld.providers.hf import HuggingFaceImageProvider

        return HuggingFaceImageProvider(
            token=settings.hf_token.get_secret_value()
        )

    if settings.image_provider == "gemini":
        if not settings.gemini_api_key:
            raise ProviderError(
                "GEMINI_API_KEY est requis pour utiliser image_provider=gemini"
            )
        from storyworld.providers.gemini_image import GeminiImageProvider

        return GeminiImageProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.gemini_image_model,
            timeout=settings.gemini_image_timeout,
        )

    if settings.image_provider == "gemini-svg":
        if not settings.gemini_api_key:
            raise ProviderError(
                "GEMINI_API_KEY est requis pour utiliser image_provider=gemini-svg"
            )
        return _gemini_svg(settings)

    if settings.image_provider == "pollinations":
        from storyworld.providers.pollinations import PollinationsImageProvider

        return PollinationsImageProvider(
            token=(
                settings.pollinations_token.get_secret_value()
                if settings.pollinations_token
                else None
            )
        )

    raise ProviderError(
        f"Provider image non implémenté : {settings.image_provider}"
    )
