"""Reglas propias sobre título + descripción (sin depender de los campos que rellena el vendedor)."""
from __future__ import annotations

import re
import unicodedata

MAX_KEYWORDS = 8  # búsquedas por vigilancia, para no hacer demasiadas peticiones


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text.lower()).strip()


def split_words(text: str) -> list[str]:
    """Una palabra o frase por línea (también vale separar con comas)."""
    parts = re.split(r"[\n,;]", text or "")
    seen, out = set(), []
    for p in parts:
        p = p.strip()
        if p and norm(p) not in seen:
            seen.add(norm(p))
            out.append(p)
    return out


def _contains(haystack: str, phrase: str) -> bool:
    p = norm(phrase)
    if not p:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", haystack) is not None


def first_match(text: str, phrases: list[str]) -> str | None:
    hay = norm(text)
    for ph in phrases:
        if _contains(hay, ph):
            return ph
    return None


def evaluate(title: str, description: str, price_amount, excludes, must_include, min_price, max_price):
    """Devuelve (pasa, motivo_si_no_pasa)."""
    text = f"{title}\n{description}"
    bad = first_match(text, excludes)
    if bad:
        return False, f"contiene «{bad}»"
    if must_include and not first_match(text, must_include):
        return False, "no contiene ninguna palabra obligatoria"
    if price_amount is not None:
        if min_price and price_amount < min_price:
            return False, "precio por debajo del mínimo"
        if max_price and price_amount > max_price:
            return False, "precio por encima del máximo"
    return True, None
