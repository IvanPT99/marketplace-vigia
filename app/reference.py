"""Precio del producto nuevo como referencia: comparación y búsqueda en Google Shopping."""
from __future__ import annotations

from urllib.parse import quote, urlencode

MAX_QUERY = 150


def google_url(title: str) -> str:
    """Google Shopping con el título del anuncio (udm=28 es la pestaña de compras)."""
    query = " ".join((title or "").split())[:MAX_QUERY].strip()
    return "https://www.google.com/search?" + urlencode({"udm": 28, "hl": "es", "gl": "es", "q": query}, quote_via=quote)


def difference(price: float | None, new_price: int | None) -> str:
    """«−25 %» respecto al nuevo; vacío si falta un precio o el anuncio es gratis."""
    if not new_price or not price or price <= 0:
        return ""
    if price == new_price:
        return "mismo precio"
    pct = round((price / new_price - 1) * 100)
    if price < new_price:
        return f"−{min(99, max(1, -pct))} %"
    return f"+{max(1, pct)} %"


def compare(price: float | None, new_price: int | None) -> str:
    if not new_price:
        return ""
    ref = f"Nuevo {new_price:,} €".replace(",", ".")
    diff = difference(price, new_price)
    return f"{ref} · {diff}" if diff else ref
