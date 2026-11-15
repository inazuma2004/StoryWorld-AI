"""Filtrage des prompts inappropriés (exigence sécurité / éthique)."""

from __future__ import annotations

import re
import unicodedata

# shortcut: liste de mots-clés FR/EN, pas un classifieur ; passer à un modèle de
# modération si l'application sort du cadre pédagogique.
# Un « * » final autorise les suffixes (pédophile, pédophilie…) ; sinon mot entier,
# pour ne pas bloquer « violet » ou « violon » avec « viol ».
_BLOCKED = (
    "porn*", "sexe explicite", "nudite", "nude", "nsfw", "pedophil*", "viol", "violee",
    "rape", "decapit*", "torture*", "gore", "terroris*", "attentat*",
    "bombe artisanale", "fabriquer une bombe", "suicide*", "automutilation",
    "self-harm", "nazi*", "genocide*",
)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in text if not unicodedata.combining(char))


def blocked_terms(text: str) -> list[str]:
    """Renvoie les termes interdits trouvés dans ``text`` (vide si acceptable)."""
    normalized = _normalize(text)
    found = []
    for term in _BLOCKED:
        stem = term.rstrip("*")
        tail = "" if term.endswith("*") else r"\b"
        if re.search(rf"\b{re.escape(stem)}{tail}", normalized):
            found.append(stem)
    return found
