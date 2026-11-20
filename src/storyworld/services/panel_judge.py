"""Juge visuel : un modèle de vision (Cloudflare, puis Gemini) contrôle chaque image avant qu'elle n'atteigne la planche.

Il compare l'image aux portraits de référence et à la description de la case,
et signale ce que le modèle de diffusion rate parfois : personnage différent,
faux texte, image vide ou hors sujet. ``StoryGenerator`` réimprime alors la case
avec une autre graine et garde la meilleure image.
"""

from __future__ import annotations

import base64
import io
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

from storyworld.providers import quota
from storyworld.providers.rate_limit import available, call_with_quota

logger = logging.getLogger(__name__)

PANEL_PROMPT = """You are the art director of a comic book. The FIRST image is a newly
drawn panel. The next images, if any, are the official reference portraits of the
characters who must appear in it.

Panel request: {request}
Characters expected in the panel: {cast}

Check strictly:
1. same_characters: every expected character is present ONCE and matches the reference
   (face, hair, skin tone, outfit, colors), with correct anatomy. FALSE if two characters
   are merged into one, if an animal has a human body or wears another character's
   clothes, or if a character is duplicated. true if no character is expected.
2. has_text: any letters, words, fake writing, speech balloon or caption drawn in the image.
3. is_empty: the image is blank, almost uniform, mostly black, has no real subject, or is
   split into several small panels or frames instead of ONE single scene.
4. matches_request: the action and place correspond to the request.
5. similarity: for EACH expected character, how much it looks like its reference portrait
   (same species, face, hair, skin, outfit, colors), from 0 to 100. Give the LOWEST value.
   100 if no character is expected.
6. score: overall quality 1-10 (9-10 publishable, 7-8 good, 5-6 visible defect, 1-4 unusable).
7. counts: how many times EACH expected character is visible (count carefully: two girls
   or two parrots = 2), plus "extra" for unexpected additional characters.
8. merged: true if any character shows a feature that belongs to ANOTHER character (e.g. an
   animal wearing the boy's cap, hair or clothes, or a human with an animal's shell or skin).

Answer ONLY with JSON:
{{"score": 8, "similarity": 85, "same_characters": true, "has_text": false, "is_empty": false,
"matches_request": true, "counts": {{"Name": 1, "extra": 0}}, "merged": false,
"defects": ["short precise defect"]}}"""

PORTRAIT_PROMPT = """You are the art director of a comic book. This image is the official
reference portrait of a character: {sheet}

Check strictly:
1. same_characters: exactly ONE character, full body visible, matching the description.
2. has_text: any letters, words or captions in the image.
3. is_empty: blank or no character.
4. matches_request: plain simple background, no extra objects or stray body parts floating
   around the character.
5. score: 1-10.

Answer ONLY with JSON:
{{"score": 8, "same_characters": true, "has_text": false, "is_empty": false,
"matches_request": true, "defects": ["short precise defect"]}}"""


@dataclass
class Verdict:
    score: int = 10
    same_characters: bool = True
    has_text: bool = False
    is_empty: bool = False
    matches_request: bool = True
    defects: list[str] = field(default_factory=list)
    similarity: int = 100  # ressemblance aux portraits, 0-100 (la plus faible)
    available: bool = True  # False : le juge n'a pas pu répondre (image acceptée)

    def passes(self, threshold: int) -> bool:
        return (
            self.score >= threshold
            and self.same_characters
            and not self.has_text
            and not self.is_empty
        )


class PanelJudge:
    """Contrôle qualité par une chaîne de juges vision ; jamais bloquant s'ils sont absents.

    ``askers`` : liste de (nom, fonction(prompt, images) -> texte JSON), essayés dans l'ordre.
    """

    def __init__(self, askers: list[tuple[str, Callable[[str, list[bytes]], str]]]):
        self.askers = askers

    def review_panel(self, image: bytes, refs: list[bytes], request: str, cast: list[str]) -> Verdict:
        prompt = PANEL_PROMPT.format(request=request, cast=", ".join(cast) or "none")
        return self._ask(prompt, [image, *refs])

    def review_portrait(self, image: bytes, sheet: str) -> Verdict:
        return self._ask(PORTRAIT_PROMPT.format(sheet=sheet), [image])

    def _ask(self, prompt: str, images: list[bytes]) -> Verdict:
        for name, ask in self.askers:
            if quota.is_paused(f"juge-{name}"):
                continue
            try:
                verdict = parse_verdict(ask(prompt, images))
            except Exception as exc:  # noqa: BLE001 — juge suivant, puis image acceptée
                logger.warning("Juge %s indisponible : %s", name, exc)
                quota.penalize(f"juge-{name}", exc)
                continue
            if verdict.available:
                return verdict
        return Verdict(available=False)


def cloudflare_asker(account_id: str, api_token: str, model: str, client=None):
    """Juge vision Workers AI (images en JPEG ≤ 512 px)."""
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions"
    return chat_asker(url, api_token, model, client=client)


def chat_asker(url: str, api_token: str, model: str, max_tokens: int = 300, client=None):
    """Juge vision sur toute API compatible OpenAI (NVIDIA, Groq, Cloudflare)."""
    import httpx

    http = client or httpx.Client(timeout=60)

    def ask(prompt: str, images: list[bytes]) -> str:
        content = [{"type": "text", "text": prompt}]
        content += [{"type": "image_url", "image_url": {"url": _jpeg_data_url(img)}} for img in images]
        response = http.post(
            url,
            headers={"Authorization": f"Bearer {api_token}"},
            json={"model": model, "messages": [{"role": "user", "content": content}],
                  "max_tokens": max_tokens, "temperature": 0.1},
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"] or ""

    return ask


def gemini_asker(api_key: str, models: list[str], client: Any = None):
    """Juge vision Gemini (relais), sous régulation de quota."""
    from google import genai
    from google.genai import types

    gemini = client or genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=45_000, retry_options=types.HttpRetryOptions(attempts=1)),
    )
    config = types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1)

    def ask(prompt: str, images: list[bytes]) -> str:
        contents = [prompt, *[types.Part.from_bytes(data=img, mime_type="image/png") for img in images]]
        model = (available(models) or models)[0]
        response = call_with_quota(
            model, lambda: gemini.models.generate_content(model=model, contents=contents, config=config),
            retries=0,
        )
        return response.text or "{}"

    return ask


def _jpeg_data_url(raw: bytes, side: int = 512) -> str:
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    image.thumbnail((side, side))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def parse_verdict(raw: str) -> Verdict:
    """Lit la réponse JSON du juge ; un champ absent garde sa valeur favorable."""
    raw = raw or ""
    # Certains modèles entourent le JSON de texte ou de ```json : on prend l'objet.
    if "{" in raw:
        raw = raw[raw.find("{") : raw.rfind("}") + 1]
    try:
        data = json.loads(raw)
    except ValueError:
        return Verdict(available=False)
    if not isinstance(data, dict):
        return Verdict(available=False)
    try:
        score = max(1, min(int(data.get("score", 10)), 10))
    except (TypeError, ValueError):
        score = 10
    # Un personnage attendu vu 2 fois, ou un personnage en trop : dédoublement.
    counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
    duplicated = any(
        isinstance(n, int | float) and (n > 1 if key != "extra" else n > 0)
        for key, n in counts.items()
    )
    return Verdict(
        score=score,
        same_characters=(
            bool(data.get("same_characters", True)) and not duplicated and not data.get("merged")
        ),
        has_text=bool(data.get("has_text", False)),
        is_empty=bool(data.get("is_empty", False)),
        matches_request=bool(data.get("matches_request", True)),
        defects=[str(item) for item in data.get("defects", [])][:4],
        similarity=_percent(data.get("similarity", 100)),
    )


def _percent(value) -> int:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 100
    if 0 < number <= 1:  # certains modèles répondent 0.85 au lieu de 85
        number *= 100
    return int(max(0, min(number, 100)))


def build_judge(settings) -> PanelJudge | None:
    """Juges disponibles : Cloudflare (rapide) puis Gemini ; aucun en mode mock."""
    if not settings.panel_judge or settings.image_provider == "mock":
        return None
    askers = []
    # NVIDIA Nemotron VL (raisonne : ~15 s, gros budget de tokens), puis Groq Qwen (rapide,
    # mais 8 000 tokens/min), Cloudflare, Gemini.
    if settings.nvidia_api_key:
        askers.append(("nvidia", chat_asker(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            settings.nvidia_api_key.get_secret_value(),
            "nvidia/nemotron-3.5-super-vl-120b-a12b", max_tokens=3500,
        )))
    if settings.groq_api_key:
        askers.append(("groq", chat_asker(
            "https://api.groq.com/openai/v1/chat/completions",
            settings.groq_api_key.get_secret_value(), "qwen/qwen3.8-27b", max_tokens=600,
        )))
    if settings.cloudflare_account_id and settings.cloudflare_api_token:
        askers.append(("cloudflare", cloudflare_asker(
            settings.cloudflare_account_id,
            settings.cloudflare_api_token.get_secret_value(),
            settings.panel_judge_cloudflare_model,
        )))
    if settings.gemini_api_key:
        askers.append(("gemini", gemini_asker(
            settings.gemini_api_key.get_secret_value(),
            [settings.panel_judge_model, "gemini-3.1-flash-lite", "gemini-flash-lite-latest"],
        )))
    return PanelJudge(askers) if askers else None
