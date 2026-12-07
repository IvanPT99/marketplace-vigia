import json
import time

import pytest

from app import checker
from app.db import Database, Watch
from app.filters import evaluate, split_words
from app.scraper import Listing, build_search_url, is_blocked_url, normalize_location, parse_description, parse_search


def _script(obj) -> str:
    return f'<script type="application/json" data-sjs>{json.dumps(obj)}</script>'


def _node(lid, title, price="100", city="Madrid", t=1000, **extra):
    return {
        "id": lid, "marketplace_listing_title": title, "creation_time": t,
        "listing_price": {"formatted_amount": f"{price} €", "amount": f"{price}.00"},
        "location": {"reverse_geocode": {"city": city}},
        "primary_listing_photo": {"image": {"uri": f"https://img/{lid}.jpg"}},
        **extra,
    }


# ---------------------------------------------------------------- parser

def test_parse_search_extracts_listings_and_skips_sold():
    html = _script({"edges": [{"node": {"listing": _node("1", "Casa contenedor​")}},
                              {"node": {"listing": _node("2", "Vendida", is_sold=True)}},
                              {"node": {"listing": _node("1", "duplicado")}}]})
    items = parse_search("<html>" + html + "<script type='text/javascript'>x</script>")
    assert [i.id for i in items] == ["1"]
    it = items[0]
    assert it.title == "Casa contenedor"
    assert it.price == "100 €" and it.price_amount == 100.0
    assert it.city == "Madrid" and it.photo_url == "https://img/1.jpg" and it.posted_at == 1000


def test_parse_description_prefers_matching_id():
    html = _script({"a": {"id": "9", "redacted_description": {"text": "otro"}},
                    "b": {"id": "5", "redacted_description": {"text": "la buena"}}})
    assert parse_description(html, "5") == "la buena"
    assert parse_description(html, "404") in ("otro", "la buena")


def test_location_and_urls():
    assert normalize_location(" Alcalá de Henares ") == "alcaladehenares"
    assert normalize_location("https://www.facebook.com/marketplace/106504859386230/search?query=x") == "106504859386230"
    url = build_search_url("madrid", "casa contenedor", 1000, 5000, 80)
    assert url.startswith("https://www.facebook.com/marketplace/madrid/search?query=casa%20contenedor")
    assert "sortBy=creation_time_descend" in url and "minPrice=1000" in url and "maxPrice=5000" in url and "radius=80" in url
    assert is_blocked_url("https://www.facebook.com/login/?next=x")
    assert not is_blocked_url("https://www.facebook.com/marketplace/madrid/search?query=login")


# ---------------------------------------------------------------- filtros

def test_split_words_dedupes_and_accepts_commas():
    assert split_words("casa, Casa\n módulo \n\nmodulo") == ["casa", "módulo"]


def test_evaluate_rules():
    assert evaluate("Casa contenedor", "", 9000, ["alquiler"], [], None, None) == (True, None)
    ok, why = evaluate("Casa", "Se ALQUÍLA... no, alquiler mensual", 9000, ["alquiler"], [], None, None)
    assert not ok and "alquiler" in why
    # palabra completa: "busco" no descarta "buscon"
    assert evaluate("Buscon", "", 1, ["busco"], [], None, None)[0]
    assert not evaluate("Moto", "", 1, [], ["yamaha"], None, None)[0]
    assert evaluate("Moto", "una Yamaha preciosa", 1, [], ["yamaha"], None, None)[0]
    assert not evaluate("Moto", "", 50, [], [], 100, None)[0]
    assert not evaluate("Moto", "", 500, [], [], None, 100)[0]


# ---------------------------------------------------------------- base de datos

@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "t.sqlite3")


def test_watch_roundtrip_and_due(db):
    wid = db.save_watch(Watch(name="Casas", keywords=["casa"], location="madrid", interval_hours=2))
    w = db.get_watch(wid)
    assert w.keywords == ["casa"] and w.is_due(time.time())  # nunca comprobada -> toca ya
    db.mark_checked(wid, now=1000.0)
    w = db.get_watch(wid)
    assert w.last_check == 1000.0
    assert 1000 + 2 * 3600 * 0.9 < w.next_check_at < 1000 + 2 * 3600 * 1.15
    assert not w.is_due(1000 + 3600) and w.is_due(1000 + 3 * 3600)
    db.set_enabled(wid, False)
    assert not db.get_watch(wid).is_due(10**12)


def test_error_retries_within_an_hour(db):
    wid = db.save_watch(Watch(name="x", keywords=["a"], location="m", interval_hours=6))
    db.mark_checked(wid, now=1000.0, error="boom")
    w = db.get_watch(wid)
    assert w.last_check is None and w.next_check_at == 1000 + 3600 and w.last_error == "boom"


def test_changing_interval_recomputes_next_check(db):
    wid = db.save_watch(Watch(name="x", keywords=["a"], location="m", interval_hours=6))
    db.mark_checked(wid, now=1000.0)
    w = db.get_watch(wid)
    w.interval_hours = 1
    db.save_watch(w)
    assert db.get_watch(wid).next_check_at == 1000 + 3600


# ---------------------------------------------------------------- comprobación completa

class FakeBrowser:
    def __init__(self, results: dict, descriptions: dict | None = None):
        self.results = results
        self.descriptions = descriptions or {}
        self.searches, self.opened = [], []

    def search(self, location, query, *a):
        self.searches.append(query)
        return [Listing(**vars(x)) for x in self.results.get(query, [])]

    def description(self, item_id):
        self.opened.append(item_id)
        return self.descriptions.get(item_id, "")


def L(lid, title, price=1000.0, t=0):
    return Listing(lid, title, f"{price:g} €", price, "Madrid", "", t)


def test_first_run_is_baseline_then_only_new_items_notify(db, monkeypatch):
    monkeypatch.setattr(checker, "MAX_DETAILS_PER_RUN", 8)
    wid = db.save_watch(Watch(name="Casas", keywords=["casa contenedor", "casa prefabricada"],
                              excludes=["alquiler"], location="madrid"))
    br = FakeBrowser({"casa contenedor": [L("1", "Casa A"), L("2", "Casa B")],
                      "casa prefabricada": [L("2", "Casa B"), L("3", "Casa C")]})
    sleeps = []
    res = checker.run_watch(db, br, db.get_watch(wid), sleeps.append, lambda m: None)
    assert res.baseline and res.found == 3 and res.matches == []
    assert br.opened == []  # la primera vez no abre anuncios
    assert len(sleeps) == 1  # una pausa entre las dos palabras
    db.mark_checked(wid)

    br = FakeBrowser(
        {"casa contenedor": [L("1", "Casa A"), L("4", "Casa D", t=5), L("5", "Casa en ALQUILER")],
         "casa prefabricada": [L("6", "Modulo", t=9)]},
        {"6": "Se alquiler por meses"},
    )
    res = checker.run_watch(db, br, db.get_watch(wid), lambda s: None, lambda m: None)
    assert not res.baseline
    assert [m.id for m in res.matches] == ["4"]
    assert res.filtered == 2
    assert "5" not in br.opened  # descartado por el título: no se abre
    assert set(br.opened) == {"4", "6"}
    shown = {x.listing_id: x.status for x in db.listings_for(wid, show_all=True)}
    assert shown == {"1": "baseline", "2": "baseline", "3": "baseline", "4": "new", "5": "filtered", "6": "filtered"}
    assert db.unseen_counts() == {wid: 1}
    db.mark_seen(wid)
    assert db.unseen_counts() == {}


def test_progress_reports_keywords_and_reaches_the_end(db):
    wid = db.save_watch(Watch(name="M", keywords=["a", "b"], location="madrid"))
    db.mark_checked(wid)
    steps = []
    br = FakeBrowser({"a": [L("1", "uno")], "b": [L("2", "dos")]})
    checker.run_watch(db, br, db.get_watch(wid), lambda s: None, lambda m: None, lambda t, f: steps.append((t, f)))
    texts = [t for t, _ in steps]
    assert texts[0] == "Buscando «a» (1 de 2)" and "Buscando «b» (2 de 2)" in texts
    assert any(t.startswith("Leyendo anuncio nuevo") for t in texts)
    fractions = [f for _, f in steps]
    assert fractions == sorted(fractions) and fractions[-1] == 1.0


def test_favorites_survive_deleting_the_watch(db):
    wid = db.save_watch(Watch(name="Casas", keywords=["casa"], location="madrid"))
    db.save_listing(wid, L("9", "Casa bonita"), "new")
    item = db.listings_for(wid)[0]
    assert not item.favorite
    db.add_favorite(item, "Casas")
    assert db.listings_for(wid)[0].favorite
    db.delete_watch(wid)
    favs = db.list_favorites()
    assert [f.listing_id for f in favs] == ["9"] and favs[0].origin == "Casas" and favs[0].favorite
    db.set_favorite_thumb("9", "x.jpg")
    assert db.list_favorites()[0].thumb_path == "x.jpg"
    db.remove_favorite("9")
    assert db.favorites_count() == 0


def test_detail_cap_limits_pages_opened(db, monkeypatch):
    monkeypatch.setattr(checker, "MAX_DETAILS_PER_RUN", 2)
    wid = db.save_watch(Watch(name="M", keywords=["moto"], location="madrid"))
    db.mark_checked(wid)  # ya tenía línea base
    br = FakeBrowser({"moto": [L(str(i), f"Moto {i}", t=i) for i in range(5)]})
    res = checker.run_watch(db, br, db.get_watch(wid), lambda s: None, lambda m: None)
    assert len(br.opened) == 2 and len(res.matches) == 5
