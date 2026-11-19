"""Mise en forme de l'arabe pour Pillow et ReportLab (sans moteur de rendu complexe).

Pillow sans libraqm et ReportLab dessinent les caractères un par un, de gauche à
droite : l'arabe sortirait en lettres détachées et inversées. On applique donc
nous-mêmes les formes contextuelles (table officielle Unicode via ``unicodedata``)
puis l'ordre visuel de droite à gauche.
"""

from __future__ import annotations

import re
import unicodedata

_ARABIC = re.compile(r"[؀-ۿ]")
_FORM = re.compile(r"<(isolated|final|initial|medial)> ([0-9A-F]{4})(?: ([0-9A-F]{4}))?")
_ALEFS = {"آ", "أ", "إ", "ا"}
_LAM = "ل"

_FORMS: dict[str, dict[str, str]] = {}
_LAM_ALEF: dict[str, dict[str, str]] = {}
# Formes de présentation B d'abord (lettres de base), puis A (lettres étendues).
for _cp in [*range(0xFE70, 0xFEFF), *range(0xFB50, 0xFDFF)]:
    _match = _FORM.fullmatch(unicodedata.decomposition(chr(_cp)))
    if not _match:
        continue
    _kind, _first, _second = _match.groups()
    if _second is None:
        _FORMS.setdefault(chr(int(_first, 16)), {}).setdefault(_kind, chr(_cp))
    elif chr(int(_first, 16)) == _LAM and chr(int(_second, 16)) in _ALEFS:
        _LAM_ALEF.setdefault(chr(int(_second, 16)), {}).setdefault(_kind, chr(_cp))

_MIRROR = str.maketrans("()[]{}«»", ")(][}{»«")
# Passages latins ou chiffrés gardés dans leur ordre (ex. « StoryWorld AI », « 2026 »).
_LATIN = r"0-9A-Za-zÀ-ɏ"
# Sans parenthèses : elles restent hors des passages et sont déjà mises en miroir.
_LTR_RUN = re.compile(rf"[{_LATIN}][{_LATIN} .,:;%&/'’-]*[{_LATIN}]|[{_LATIN}]")


def is_rtl(text: str) -> bool:
    return bool(_ARABIC.search(text or ""))


def _links_forward(char: str) -> bool:
    """La lettre peut se lier à la suivante (elle a une forme initiale ou médiane)."""
    forms = _FORMS.get(char, {})
    return "initial" in forms or "medial" in forms


def _shape(text: str) -> str:
    """Remplace chaque lettre par sa forme contextuelle (ordre logique conservé)."""
    # shortcut: les signes diacritiques (harakat) coupent la liaison ; rares dans les bulles.
    out: list[str] = []
    previous = ""
    index = 0
    while index < len(text):
        char = text[index]
        after = text[index + 1] if index + 1 < len(text) else ""
        joined_before = bool(previous) and _links_forward(previous)
        if char == _LAM and after in _LAM_ALEF:
            forms = _LAM_ALEF[after]
            out.append(forms.get("final" if joined_before else "isolated", char + after))
            previous = after  # l'alef ne se lie jamais à la lettre suivante
            index += 2
            continue
        forms = _FORMS.get(char)
        if not forms:
            out.append(char)
            previous = ""
            index += 1
            continue
        joins_after = _links_forward(char) and "final" in _FORMS.get(after, {})
        if joined_before and joins_after:
            kind = "medial"
        elif joined_before:
            kind = "final"
        elif joins_after:
            kind = "initial"
        else:
            kind = "isolated"
        out.append(forms.get(kind) or forms.get("isolated", char))
        previous = char
        index += 1
    return "".join(out)


# Caractères typographiques absents des polices système (dessinés en carré « R□2 »).
_TYPO = str.maketrans({"\u2011": "-", "\u2010": "-", "\u202f": " ", "\u2009": " ", "\u200b": ""})


def visual(text: str) -> str:
    """Texte prêt à dessiner de gauche à droite ; inchangé s'il n'y a pas d'arabe."""
    text = (text or "").translate(_TYPO)
    if not is_rtl(text):
        return text
    reversed_text = _shape(text)[::-1].translate(_MIRROR)
    return _LTR_RUN.sub(lambda run: run.group()[::-1], reversed_text)
