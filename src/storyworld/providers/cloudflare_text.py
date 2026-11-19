"""Provider texte Cloudflare Workers AI (gpt-oss-120b) : scénario rapide et stable.

Passe par l'API compatible OpenAI de Workers AI. Le modèle raisonne avant
d'écrire (effort réglable) ; la réponse JSON est lue puis réparée si besoin.
"""

from __future__ import annotations

from typing import Any

import httpx

from storyworld.providers.base import ProviderError
from storyworld.services.json_repair import parse_json_object, repair_json_object

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"


class CloudflareTextProvider:
    def __init__(
        self,
        account_id: str,
        api_token: str,
        model: str = "@cf/openai/gpt-oss-120b",
        reasoning_effort: str = "low",
        timeout: float = 150.0,
        client: httpx.Client | None = None,
    ):
        self.account_id = account_id
        self.api_token = api_token
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.timeout = timeout
        self._client = client or httpx.Client(timeout=timeout)

    def generate_json(self, prompt: str, schema: type, *, timeout: float | None = None) -> dict:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 6000,
            "reasoning_effort": self.reasoning_effort,
        }
        try:
            response = self._client.post(
                API.format(account=self.account_id),
                headers={"Authorization": f"Bearer {self.api_token}"},
                json=payload,
                timeout=timeout or self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Timeout Cloudflare (texte) : {exc}") from exc
        except httpx.RequestError as exc:
            raise ProviderError(f"Erreur réseau Cloudflare (texte) : {exc}") from exc
        if response.status_code != 200:
            raise ProviderError(
                f"Cloudflare texte HTTP {response.status_code} : {response.text[:200]}"
            )
        try:
            text = response.json()["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Réponse Cloudflare (texte) illisible") from exc
        try:
            data = parse_json_object(text)
        except ValueError:
            data = repair_json_object(text)
        if data is None:
            raise ProviderError(f"Réponse Cloudflare non JSON : {text[:200]}")
        return _drop_nulls(data)


def _drop_nulls(value: Any) -> Any:
    """Supprime les ``null`` : les champs internes (statut, moteur…) gardent leur défaut."""
    if isinstance(value, dict):
        return {k: _drop_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_drop_nulls(v) for v in value]
    return value
