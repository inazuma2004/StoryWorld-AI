"""Vérification avant démonstration : chaque moteur est-il prêt ? (appels quasi gratuits)

Usage : ``python -m storyworld.preflight``. Lit ``.env`` ; aucune image n'est générée,
sauf un appel Cloudflare d'une étape (~15 neurons) pour connaître l'état de son quota.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

from storyworld.config import Settings


def _secret(value) -> str:
    return value.get_secret_value() if value else ""


def _get(url: str, token: str = "", **kwargs) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.get(url, headers=headers, timeout=20, **kwargs)


def checks(settings: Settings) -> list[tuple[str, bool | None, str]]:
    """(moteur, prêt ?, détail) ; None = non configuré."""
    results: list[tuple[str, bool | None, str]] = []

    def run(name: str, configured: bool, probe) -> None:
        if not configured:
            results.append((name, None, "non configuré"))
            return
        try:
            ok, detail = probe()
        except httpx.HTTPError as exc:
            ok, detail = False, f"réseau : {exc}"
        results.append((name, ok, detail))

    def groq():
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {_secret(settings.groq_api_key)}"}, timeout=30,
            json={"model": "openai/gpt-oss-120b", "messages": [{"role": "user", "content": "ok"}],
                  "max_tokens": 5},
        )
        left = r.headers.get("x-ratelimit-remaining-requests", "?")
        return r.status_code == 200, f"HTTP {r.status_code}, requêtes restantes aujourd'hui : {left}"

    def nvidia():
        r = _get("https://integrate.api.nvidia.com/v1/models", _secret(settings.nvidia_api_key))
        return r.status_code == 200, f"HTTP {r.status_code}"

    def pollinations():
        token = _secret(settings.pollinations_token)
        r = _get("https://gen.pollinations.ai/account/key", token)
        valid = r.status_code == 200 and r.json().get("valid")
        if not valid:
            return False, f"HTTP {r.status_code}, clé refusée"
        balance = _get("https://gen.pollinations.ai/account/balance", token)
        if balance.status_code == 200:
            return True, f"clé valide, solde : {balance.text[:80]}"
        # Lecture du solde non autorisée : Pollinations renvoie le lien d'autorisation.
        link = next((w for w in balance.text.split('"') if w.startswith("https://enter.")), "")
        return True, f"clé valide ; solde illisible (autoriser « usage » : {link or 'enter.pollinations.ai'})"

    def cloudflare():
        r = httpx.post(
            f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}"
            "/ai/run/@cf/black-forest-labs/flux-1-schnell",
            headers={"Authorization": f"Bearer {_secret(settings.cloudflare_api_token)}"},
            json={"prompt": "dot", "steps": 1}, timeout=60,
        )
        if r.status_code == 429:
            return False, "quota du jour épuisé (remise à zéro à minuit UTC)"
        return r.status_code == 200, f"HTTP {r.status_code}"

    def gemini():
        r = httpx.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": _secret(settings.gemini_api_key)}, timeout=20,
        )
        return r.status_code == 200, f"HTTP {r.status_code}"

    def ollama():
        r = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=5)
        names = [m["name"] for m in r.json().get("models", [])]
        return settings.ollama_model in names, f"modèles : {', '.join(names) or 'aucun'}"

    def dinov2():
        weights = Path.home() / ".cache/torch/hub/checkpoints/dinov2_vits14_pretrain.pth"
        return weights.exists(), "poids en cache" if weights.exists() else "téléchargé au 1er usage"

    run("Texte · Groq gpt-oss-120b", bool(settings.groq_api_key), groq)
    run("Images + juge · NVIDIA NIM", bool(settings.nvidia_api_key), nvidia)
    run("Cases · Pollinations klein", bool(settings.pollinations_token), pollinations)
    run("Images + texte · Cloudflare", bool(settings.cloudflare_api_token), cloudflare)
    run("Texte + juge · Gemini", bool(settings.gemini_api_key), gemini)
    run("Texte local · Ollama", True, ollama)
    run("Ressemblance · DINOv2", settings.identity_check, dinov2)
    results.append(("Images · Hugging Face", True if settings.hf_token else None,
                    "jeton présent (quota ZeroGPU non testé pour l'économiser)"))
    return results


def main() -> int:
    results = checks(Settings())
    for name, ok, detail in results:
        mark = "OK " if ok else ("-- " if ok is None else "KO ")
        print(f"{mark} {name:32} {detail}")
    # Prêt pour une BD cohérente : un texte et un moteur de cases avec portraits.
    ready = {name for name, ok, _ in results if ok}
    text = any(n.startswith("Texte") or "texte" in n for n in ready)
    panels = any("Pollinations" in n or "Cloudflare" in n for n in ready)
    print("\nPrêt pour une démonstration :", "OUI" if text and panels else "NON (voir les KO)")
    return 0 if text and panels else 1


if __name__ == "__main__":
    sys.exit(main())
