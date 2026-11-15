"""Provider image « gemini-svg » : illustration vectorielle dessinée par le LLM.

Le modèle de texte Gemini produit un SVG, nettoyé puis rendu en PNG. Cette
voie ne consomme pas de quota de génération d'images et reste utilisable avec
une clé free tier.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from typing import Any

from google import genai
from google.genai import types

from storyworld.providers.base import ProviderError
from storyworld.providers.rate_limit import available, call_with_quota
from storyworld.services.prompt_builder import build_svg_prompt
from storyworld.services.svg_renderer import extract_svg, render_svg_to_png

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACKS = ("gemini-3.1-flash-lite", "gemini-flash-lite-latest")

REFERENCE_NOTE = (
    "\n\nIMAGES DE RÉFÉRENCE JOINTES : ce sont les portraits officiels des "
    "personnages de cette case. Reproduis-les à l'identique (genre, forme du visage, "
    "coiffure, couleur de peau, tenue, couleurs, accessoires), seule la pose change."
)

CRITIC_PROMPT = """Tu es directeur artistique de bande dessinée. La première image est
une illustration ; les suivantes, s'il y en a, sont les portraits de référence.

DEMANDE ILLUSTRÉE :
{prompt}

Critères :
- fidélité à la demande (action, lieu, cadrage) et présence des SEULS personnages demandés ;
- personnages conformes aux fiches et aux portraits (genre, visage, coiffure, peau, tenue, couleurs) ;
- qualité du dessin (proportions, visage complet et expressif, décor détaillé) ;
- défauts : formes parasites, traits fins qui traversent l'image, membres manquants,
  personnage tronqué par erreur, lettres ou texte.

Échelle (sois juste, ni complaisant ni sévère sans raison) :
- 9-10 : excellente case, digne d'une BD publiée ;
- 7-8 : bonne case publiable, au plus un défaut mineur ;
- 5-6 : un défaut visible (personnage non conforme, élément parasite, cadrage faux) ;
- 1-4 : case inutilisable (personnage méconnaissable ou absent, dessin cassé).
Réponds UNIQUEMENT en JSON : {{"score": 7, "defauts": ["défaut précis à corriger"]}}"""


class GeminiSvgImageProvider:
    """Génère une illustration en dessinant un SVG avec un modèle de texte."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        fallback_models: Iterable[str] | None = None,
        timeout: float = 120.0,
        attempts: int = 2,
        critic_retries: int = 1,
        critic_threshold: int = 7,
        min_score: int = 4,
        quota_retries: int = 3,
        client: Any = None,
        renderer: Callable[[str, tuple[int, int]], bytes] | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.fallback_models = list(
            DEFAULT_FALLBACKS if fallback_models is None else fallback_models
        )
        self.timeout = timeout
        self.attempts = max(1, attempts)
        # Auto-critique par vision : nombre de redessins autorisés sous le seuil.
        self.critic_retries = max(0, critic_retries)
        self.critic_threshold = critic_threshold
        self.min_score = min_score if critic_retries > 0 else 0
        self.last_scores: list[int] = []
        self.quota_retries = quota_retries
        self._client = client or genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        self._renderer = renderer or render_svg_to_png

    def models(self) -> list[str]:
        candidates: list[str] = []
        for model in [self.model, *self.fallback_models]:
            if model and model not in candidates:
                candidates.append(model)
        return available(candidates)

    def generate(
        self,
        prompt: str,
        *,
        size: tuple[int, int] = (1024, 1024),
        seed: int | None = None,
        reference: bytes | list[bytes] | None = None,
    ) -> bytes:
        """Dessine, fait relire l'image par le modèle (vision) et redessine si besoin.

        La meilleure version selon la note du critique est conservée.
        """
        del seed  # le dessin est déterministe par le prompt
        svg_prompt = build_svg_prompt(prompt, size)
        # Le modèle est multimodal : les portraits sont joints en images.
        references = [reference] if isinstance(reference, bytes) else list(reference or [])
        parts = [types.Part.from_bytes(data=ref, mime_type="image/png") for ref in references]
        if parts:
            svg_prompt += REFERENCE_NOTE

        best: tuple[int, bytes] | None = None
        feedback = ""
        for _round in range(1 + self.critic_retries):
            png = self._draw(svg_prompt + feedback, parts, size)
            score, defects = self._critique(prompt, png, parts)
            self.last_scores.append(score)
            if best is None or score > best[0]:
                best = (score, png)
            if score >= self.critic_threshold:
                break
            feedback = (
                "\n\nVERSION PRÉCÉDENTE NOTÉE "
                f"{score}/10 PAR LE DIRECTEUR ARTISTIQUE. CORRIGE : "
                + "; ".join(defects or ["fidélité à la demande", "qualité du dessin"])
            )
        # Une image ratée ne s'affiche jamais : la case passe « à réimprimer ».
        if best[0] < self.min_score:
            raise ProviderError(
                f"Illustration refusée par l'auto-critique ({best[0]}/10, minimum "
                f"{self.min_score}). Réimprimez la case plus tard."
            )
        return best[1]

    def _draw(self, svg_prompt: str, parts: list, size: tuple[int, int]) -> bytes:
        retry_note = (
            "\n\nATTENTION : le SVG précédent était invalide ou tronqué. "
            "Produis un SVG strictement valide et plus court (moins de 6000 "
            "caractères), en refermant toutes les balises."
        )
        errors: list[str] = []

        for model in self.models():
            for attempt in range(self.attempts):
                text = svg_prompt if attempt == 0 else svg_prompt + retry_note
                contents = [text, *parts] if parts else text
                try:
                    response = self._call(
                        model,
                        contents,
                        types.GenerateContentConfig(
                            max_output_tokens=16384,
                            temperature=0.7 if attempt == 0 else 0.4,
                        ),
                    )
                except Exception as exc:  # noqa: BLE001 — tout échec passe au modèle suivant
                    errors.append(f"{model} : {exc}")
                    break

                svg = extract_svg(response.text or "")
                if not svg:
                    errors.append(f"{model} : aucun SVG dans la réponse")
                    continue

                try:
                    return self._renderer(svg, size)
                except ProviderError as exc:
                    errors.append(f"{model} : {exc}")

        raise ProviderError(
            "Erreur Gemini SVG (aucun modèle disponible) : " + " | ".join(errors[-3:])
        )

    def _call(self, model: str, contents, config):
        """Appel Gemini sous régulation de quota, relancé sur 429 / 503."""
        return call_with_quota(
            model,
            lambda: self._client.models.generate_content(
                model=model, contents=contents, config=config
            ),
            retries=self.quota_retries,
        )

    def _critique(self, prompt: str, png: bytes, parts: list) -> tuple[int, list[str]]:
        """Note l'image de 1 à 10 ; un critique indisponible n'empêche rien (10)."""
        if self.critic_retries <= 0:
            return 10, []
        contents = [
            CRITIC_PROMPT.format(prompt=prompt),
            types.Part.from_bytes(data=png, mime_type="image/png"),
            *parts,
        ]
        try:
            response = self._call(
                self.models()[0],
                contents,
                types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2),
            )
            data = json.loads(response.text or "{}")
            score = int(data.get("score", 10))
            defects = [str(item) for item in data.get("defauts", [])][:4]
        except Exception:  # noqa: BLE001 — la critique est un bonus, jamais bloquante
            return 10, []
        return max(1, min(score, 10)), defects
