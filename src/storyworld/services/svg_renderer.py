"""Rendu d'illustrations SVG générées par le LLM vers PNG.

Le SVG produit par le modèle est réparé si nécessaire (réponse tronquée ou
entourée de markdown), nettoyé (scripts, ressources externes, gestionnaires
d'événements supprimés) puis rendu par Chromium via Playwright, avec
JavaScript désactivé et réseau bloqué.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from playwright.sync_api import sync_playwright

from storyworld.providers.base import ProviderError

_SVG_NAMESPACE = "http://www.w3.org/2000/svg"
_SVG_BLOCK = re.compile(r"<svg\b.*?</svg\s*>", re.IGNORECASE | re.DOTALL)
_MARKDOWN_FENCE = re.compile(r"```(?:svg|xml)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<\s*(/?)\s*([a-zA-Z][\w:.-]*)([^>]*?)(/?)\s*>", re.DOTALL)
_BANNED_TAGS = {
    "script",
    "style",
    "foreignobject",
    "iframe",
    "object",
    "embed",
    "audio",
    "video",
    "image",
    "use",
    "a",
}
_BANNED_ATTRIBUTES = {"href", "xlink:href", "src"}

ET.register_namespace("", _SVG_NAMESPACE)


def extract_svg(text: str) -> str | None:
    """Extrait le premier bloc ``<svg>...</svg>`` d'une réponse LLM.

    Si le bloc est incomplet (réponse tronquée), le SVG est réparé au mieux :
    on coupe après la dernière balise complète puis on referme les éléments
    encore ouverts.
    """
    if not text:
        return None
    fenced = _MARKDOWN_FENCE.search(text)
    candidate = fenced.group(1) if fenced else text
    match = _SVG_BLOCK.search(candidate) or _SVG_BLOCK.search(text)
    if match:
        return match.group(0)

    start = candidate.lower().find("<svg")
    if start == -1:
        return None
    repaired = repair_svg(candidate[start:])
    return repaired if repaired.lower().startswith("<svg") else None


def repair_svg(svg: str) -> str:
    """Répare un SVG tronqué ou entouré de texte parasite.

    - supprime la déclaration XML, le doctype et les blocs markdown ;
    - coupe après la dernière balise complète ;
    - referme dans l'ordre inverse les éléments restés ouverts.
    """
    svg = svg.strip()
    start = svg.lower().find("<svg")
    if start == -1:
        return svg
    svg = svg[start:]

    end = svg.lower().find("</svg>")
    if end != -1:
        return svg[: end + len("</svg>")]

    last_tag = svg.rfind(">")
    if last_tag == -1:
        return svg
    svg = svg[: last_tag + 1]

    stack: list[str] = []
    for match in _TAG.finditer(svg):
        closing, name, _attributes, self_closing = match.groups()
        name = name.lower()
        if closing:
            if name in stack:
                while stack and stack.pop() != name:
                    pass
        elif not self_closing:
            stack.append(name)

    for name in reversed(stack):
        svg += f"</{name}>"
    return svg


def sanitize_svg(svg: str, size: tuple[int, int]) -> str:
    """Nettoie un SVG et fixe sa taille de rendu.

    Supprime les balises actives ou externes, les attributs d'événement et les
    références réseau. Lève ``ProviderError`` si le SVG reste illisible.
    """
    try:
        root = ET.fromstring(svg)
    except ET.ParseError:
        try:
            root = ET.fromstring(repair_svg(svg))
        except ET.ParseError as exc:
            raise ProviderError(f"SVG invalide : {exc}") from exc

    if _local_name(root.tag) != "svg":
        raise ProviderError("SVG invalide : racine <svg> absente")

    _clean_element(root)
    root.set("width", str(size[0]))
    root.set("height", str(size[1]))
    if not root.get("viewBox"):
        root.set("viewBox", f"0 0 {size[0]} {size[1]}")
    if not root.tag.startswith("{"):
        root.set("xmlns", _SVG_NAMESPACE)
    return ET.tostring(root, encoding="unicode")


def _clean_element(element: ET.Element) -> None:
    for child in list(element):
        tag = _local_name(child.tag)
        if tag in _BANNED_TAGS:
            element.remove(child)
            continue
        _clean_element(child)

    for attribute in list(element.attrib):
        name = _local_name(attribute)
        value = element.attrib[attribute]
        if (
            name.startswith("on")
            or name in _BANNED_ATTRIBUTES
            or "javascript:" in value.lower()
            or "http://" in value.lower()
            or "https://" in value.lower()
        ):
            del element.attrib[attribute]


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def render_svg_to_png(svg: str, size: tuple[int, int]) -> bytes:
    """Rend un SVG en PNG de la taille demandée (fond blanc)."""
    width, height = size
    clean = sanitize_svg(svg, size)
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<style>html,body{margin:0;padding:0;background:#fff}"
        "svg{display:block}</style></head><body>"
        f"{clean}</body></html>"
    )

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": width, "height": height},
                java_script_enabled=False,
            )
            page = context.new_page()
            page.route("**/*", lambda route: route.abort())
            page.set_content(html)
            png = page.screenshot(
                clip={"x": 0, "y": 0, "width": width, "height": height}
            )
            browser.close()
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(f"Rendu SVG impossible : {exc}") from exc

    if not png:
        raise ProviderError("Rendu SVG vide")
    return png
