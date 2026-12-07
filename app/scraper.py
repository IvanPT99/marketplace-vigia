"""Lectura de Marketplace sin iniciar sesión, con un navegador Chromium invisible (Playwright).

No se hace scroll: se piden los resultados ordenados por "más recientes" y solo se lee la
primera tanda, que es lo que Facebook muestra antes de pedir que inicies sesión.
"""
from __future__ import annotations

import json
import random
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import quote, urlencode, urlparse

BASE = "https://www.facebook.com/marketplace"
_SCRIPT_RE = re.compile(r'<script type="application/json"[^>]*>(.*?)</script>', re.S)


class BlockedError(Exception):
    """Facebook ha redirigido a login/checkpoint: hay que parar un buen rato."""


@dataclass
class Listing:
    id: str
    title: str
    price: str
    price_amount: float | None
    city: str
    photo_url: str
    posted_at: float | None
    description: str = ""

    @property
    def url(self) -> str:
        return f"https://www.facebook.com/marketplace/item/{self.id}/"


# ---------------------------------------------------------------- parsing (sin navegador)

def _iter_json(html: str):
    for m in _SCRIPT_RE.finditer(html):
        try:
            yield json.loads(m.group(1))
        except ValueError:
            continue


def _walk(obj):
    stack = [obj]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            yield x
            stack.extend(reversed(list(x.values())))
        elif isinstance(x, list):
            stack.extend(reversed(x))


def _get(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def parse_search(html: str) -> list[Listing]:
    """Saca los anuncios del JSON incrustado en la página de resultados."""
    found: dict[str, Listing] = {}
    for data in _iter_json(html):
        for d in _walk(data):
            if "marketplace_listing_title" not in d or "listing_price" not in d or "id" not in d:
                continue
            if d.get("is_sold") or d.get("is_hidden") or d.get("is_pending"):
                continue
            lid = str(d["id"])
            if lid in found:
                continue
            amount = _get(d, "listing_price", "amount")
            try:
                amount = float(amount) if amount is not None else None
            except ValueError:
                amount = None
            found[lid] = Listing(
                id=lid,
                title=(d.get("marketplace_listing_title") or d.get("custom_title") or "").replace("​", "").strip(),
                price=(_get(d, "listing_price", "formatted_amount") or "").replace("\xa0", " "),
                price_amount=amount,
                city=_get(d, "location", "reverse_geocode", "city") or "",
                photo_url=_get(d, "primary_listing_photo", "image", "uri") or "",
                posted_at=d.get("creation_time"),
            )
    return list(found.values())


def parse_description(html: str, item_id: str) -> str:
    fallback = ""
    for data in _iter_json(html):
        for d in _walk(data):
            desc = d.get("redacted_description")
            if isinstance(desc, dict) and isinstance(desc.get("text"), str):
                if str(d.get("id")) == str(item_id):
                    return desc["text"]
                fallback = fallback or desc["text"]
    return fallback


def is_blocked_url(url: str) -> bool:
    path = urlparse(url).path.lower()
    return any(part in path for part in ("/login", "/checkpoint", "/recover"))


def normalize_location(text: str) -> str:
    """Acepta 'Madrid', 'Alcalá de Henares' o una URL de Marketplace y devuelve el trozo de la URL."""
    text = text.strip()
    m = re.search(r"facebook\.com/marketplace/([^/?#]+)", text)
    if m:
        return m.group(1)
    no_accents = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", no_accents.lower())


def build_search_url(location: str, query: str, min_price=None, max_price=None, radius_km=None) -> str:
    params = {"query": query, "sortBy": "creation_time_descend", "exact": "false"}
    if min_price:
        params["minPrice"] = int(min_price)
    if max_price:
        params["maxPrice"] = int(max_price)
    if radius_km:
        params["radius"] = int(radius_km)
    return f"{BASE}/{location}/search?{urlencode(params, quote_via=quote)}"


# ---------------------------------------------------------------- navegador

class Browser:
    """Navegador invisible. `persistent=True` reutiliza cookies (parece un visitante habitual)."""

    def __init__(self, profile_dir=None, persistent: bool = True, headless: bool = True):
        self.profile_dir = str(profile_dir) if profile_dir else None
        self.persistent = persistent and profile_dir is not None
        self.headless = headless
        self._pw = None
        self._browser = None
        self._ctx = None
        self.page = None

    def __enter__(self) -> "Browser":
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        opts = dict(locale="es-ES", timezone_id="Europe/Madrid", viewport={"width": 1366, "height": 900})
        if self.persistent:
            self._ctx = self._pw.chromium.launch_persistent_context(self.profile_dir, headless=self.headless, **opts)
        else:
            self._browser = self._pw.chromium.launch(headless=self.headless)
            self._ctx = self._browser.new_context(**opts)
        self.page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        return self

    def __exit__(self, *exc) -> None:
        for closer in (self._ctx, self._browser):
            try:
                if closer:
                    closer.close()
            except Exception:
                pass
        if self._pw:
            self._pw.stop()

    def _load(self, url: str) -> str:
        self.page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        self.page.wait_for_timeout(random.randint(3500, 6500))
        if is_blocked_url(self.page.url):
            raise BlockedError(f"Facebook ha redirigido a {self.page.url}")
        return self.page.content()

    def search(self, location: str, query: str, min_price=None, max_price=None, radius_km=None) -> list[Listing]:
        return parse_search(self._load(build_search_url(location, query, min_price, max_price, radius_km)))

    def description(self, item_id: str) -> str:
        return parse_description(self._load(f"{BASE}/item/{item_id}/"), item_id)

    def check_location(self, location: str) -> tuple[bool, str, int]:
        """Prueba una ubicación. Devuelve (vale, ciudad más repetida, nº de anuncios)."""
        html = self._load(build_search_url(location, "venta"))
        if f"/marketplace/{location}".lower() not in self.page.url.lower():
            return False, "", 0
        items = parse_search(html)
        cities: dict[str, int] = {}
        for it in items:
            if it.city:
                cities[it.city] = cities.get(it.city, 0) + 1
        top = max(cities, key=cities.get) if cities else ""
        return bool(items), top, len(items)
