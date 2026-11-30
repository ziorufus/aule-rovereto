"""Elaborazione degli SVG caricati dall'admin.

- parsing sicuro (defusedxml: niente DTD/entità esterne)
- sanificazione: niente script, eventi on*, link esterni, elementi di altri namespace
- le classi CSS (es. `.cls-1` di Illustrator) ricevono un prefisso univoco, perché lo
  <style> di un SVG inline vale per tutta la pagina
- estrazione dei livelli: i <g id="..."> figli diretti di <svg>
"""

import re
import secrets
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"

BACKGROUND_LAYER = "sfondo"
LABELS_LAYER = "scritte"
RESERVED_LAYERS = {BACKGROUND_LAYER, LABELS_LAYER}

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

FORBIDDEN_TAGS = {
    "script", "foreignObject", "iframe", "embed", "object", "audio", "video",
    "animate", "animateMotion", "animateTransform", "set", "handler", "listener",
}
CLASS_SELECTOR_RE = re.compile(r"(?<![\w-])\.(-?[A-Za-z_][\w-]*)")
EXTERNAL_URL_RE = re.compile(r"url\(\s*['\"]?(?!#)[^)]*\)", re.I)


class SvgError(ValueError):
    pass


@dataclass
class ProcessedSvg:
    svg: str
    layers: list[str]
    warnings: list[str] = field(default_factory=list)


def _split(tag: str) -> tuple[str | None, str]:
    if tag.startswith("{"):
        ns, local = tag[1:].split("}", 1)
        return ns, local
    return None, tag


def _safe_href(value: str) -> bool:
    v = value.strip().lower()
    return v.startswith("#") or v.startswith("data:image/png") or v.startswith("data:image/jpeg")


def _clean_css(css: str, prefix: str) -> str:
    css = re.sub(r"@import[^;]*;?", "", css, flags=re.I)
    css = EXTERNAL_URL_RE.sub("none", css)
    css = re.sub(r"expression\s*\(", "(", css, flags=re.I)
    return CLASS_SELECTOR_RE.sub(lambda m: f".{prefix}{m.group(1)}", css)


def _sanitize(el: ET.Element, prefix: str) -> None:
    for child in list(el):
        if not isinstance(child.tag, str):  # commenti / processing instruction
            el.remove(child)
            continue
        ns, local = _split(child.tag)
        if ns not in (SVG_NS, None) or local in FORBIDDEN_TAGS:
            el.remove(child)
            continue
        _sanitize(child, prefix)

    for name in list(el.attrib):
        ns, local = _split(name)
        value = el.attrib[name]
        if ns not in (None, XLINK_NS, XML_NS) or local.lower().startswith("on"):
            del el.attrib[name]
        elif local == "href" and not _safe_href(value):
            del el.attrib[name]
        elif local == "style":
            el.attrib[name] = _clean_css(value, prefix)
        elif local == "class":
            el.attrib[name] = " ".join(prefix + c for c in value.split())

    if _split(el.tag)[1] == "style" and el.text:
        el.text = _clean_css(el.text, prefix)


def process_svg(data: bytes) -> ProcessedSvg:
    try:
        root = fromstring(data)
    except (ET.ParseError, DefusedXmlException, ValueError) as e:
        raise SvgError(f"File SVG non valido: {e}") from e

    ns, local = _split(root.tag)
    if local != "svg" or ns not in (SVG_NS, None):
        raise SvgError("Il file non è un SVG")

    prefix = f"m{secrets.token_hex(3)}-"
    _sanitize(root, prefix)
    for attr in ("width", "height"):
        root.attrib.pop(attr, None)
    if "viewBox" not in root.attrib:
        raise SvgError("L'SVG deve avere un attributo viewBox")

    ids = [g.get("id") for g in root if _split(g.tag)[1] == "g" and g.get("id")]
    layers = [i for i in ids if i not in RESERVED_LAYERS]

    warnings = []
    for reserved in (BACKGROUND_LAYER, LABELS_LAYER):
        if reserved not in ids:
            warnings.append(f"Livello '{reserved}' non trovato")
    if not layers:
        warnings.append("Nessun livello-aula trovato")

    return ProcessedSvg(svg=ET.tostring(root, encoding="unicode"), layers=layers, warnings=warnings)
