"""Exportar e importar vigilancias en un archivo JSON, para pasárselas a otra persona.

Solo viaja la configuración de la búsqueda: ni Telegram, ni anuncios, ni historial.
"""
from __future__ import annotations

import json
import re

from .db import Watch
from .filters import MAX_KEYWORDS

FORMAT = "marketplace-vigia"
VERSION = 1
MAX_PRICE = 10_000_000
FIELDS = ("name", "keywords", "excludes", "must_include", "min_price", "max_price", "new_price", "location", "radius_km",
          "interval_hours", "notify_windows", "notify_telegram")


class ShareError(ValueError):
    """El archivo no sirve; el mensaje se enseña tal cual al usuario."""


def dump_watches(watches: list[Watch]) -> str:
    items = [{f: getattr(w, f) for f in FIELDS} for w in watches]
    return json.dumps({"formato": FORMAT, "version": VERSION, "vigilancias": items}, ensure_ascii=False, indent=2)


def load_watches(text: str) -> list[Watch]:
    """Lee y valida el archivo entero: o vale todo, o no se importa nada."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise ShareError("El archivo no es un JSON válido.") from None
    if not isinstance(data, dict) or data.get("formato") != FORMAT:
        raise ShareError("El archivo no es una exportación de Marketplace Vigía.")
    if data.get("version") != VERSION:
        raise ShareError("El archivo es de otra versión de la app. Actualízala y vuelve a probar.")
    items = data.get("vigilancias")
    if not isinstance(items, list) or not items:
        raise ShareError("El archivo no contiene ninguna vigilancia.")
    return [_parse(it, i) for i, it in enumerate(items, 1)]


def _parse(item, pos: int) -> Watch:
    def bad(what: str) -> ShareError:
        return ShareError(f"Vigilancia {pos}: {what}.")

    if not isinstance(item, dict):
        raise bad("no tiene el formato esperado")
    base = Watch()
    d = {f: item.get(f, getattr(base, f)) for f in FIELDS}

    for f, label in (("name", "el nombre"), ("location", "la ubicación")):
        if not isinstance(d[f], str) or not d[f].strip():
            raise bad(f"falta {label}")
        d[f] = d[f].strip()
    for f, label in (("keywords", "las palabras a buscar"), ("excludes", "las exclusiones"),
                     ("must_include", "las palabras obligatorias")):
        if not isinstance(d[f], list) or not all(isinstance(x, str) for x in d[f]):
            raise bad(f"{label} deben ser una lista de textos")
        d[f] = [x.strip() for x in d[f] if x.strip()]
    if not 1 <= len(d["keywords"]) <= MAX_KEYWORDS:
        raise bad(f"debe tener entre 1 y {MAX_KEYWORDS} palabras a buscar")

    def number(f: str, types, low, high, label: str) -> None:
        v = d[f]
        if isinstance(v, bool) or not isinstance(v, types) or not low <= v <= high:
            raise bad(f"{label} no es válido")

    for f, label in (("min_price", "el precio mínimo"), ("max_price", "el precio máximo"),
                     ("new_price", "el precio nuevo")):
        if d[f] is not None:
            number(f, int, 0, MAX_PRICE, label)
            d[f] = d[f] or None
    if d["min_price"] and d["max_price"] and d["min_price"] > d["max_price"]:
        raise bad("el precio mínimo es mayor que el máximo")
    number("radius_km", int, 1, 500, "el radio")
    number("interval_hours", (int, float), 1, 72, "el intervalo")
    for f in ("notify_windows", "notify_telegram"):
        if not isinstance(d[f], bool):
            raise bad("los avisos deben ser true o false")
    return Watch(**d)


def unique_name(name: str, taken: set[str]) -> str:
    out, n = name, 2
    while out in taken:
        out, n = f"{name} ({n})", n + 1
    return out


def file_name(name: str) -> str:
    clean = re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)).strip(" .")
    return f"{clean or 'vigilancia'}.json"
