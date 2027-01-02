import os
import sqlite3
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from app import notifier, share
from app.db import SCHEMA, Database, Watch
from app.reference import compare, google_url
from app.scraper import Listing

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.mark.parametrize("price,new,expected", [
    (300.0, 399, "Nuevo 399 € · −25 %"),
    (8500, 7995, "Nuevo 7.995 € · +6 %"),
    (399, 399, "Nuevo 399 € · mismo precio"),
    (1, 7995, "Nuevo 7.995 € · −99 %"),   # nunca «−100 %» si cuesta algo
    (None, 399, "Nuevo 399 €"), (0, 399, "Nuevo 399 €"),
    (300, None, ""), (300, 0, ""),
])
def test_compare(price, new, expected):
    assert compare(price, new) == expected


def test_google_url_keeps_symbols_and_trims():
    url = urlparse(google_url("  Cámara 50% & más\n #1 + extras "))
    q = parse_qs(url.query)
    assert url.netloc == "www.google.com" and q["udm"] == ["28"]
    assert q["q"] == ["Cámara 50% & más #1 + extras"]
    assert len(parse_qs(urlparse(google_url("x" * 900)).query)["q"][0]) <= 150


def _listing(lid="1", amount=300.0):
    return Listing(lid, "Osmo Action", "300 €", amount, "Arona", "", 1.0)


def test_new_price_reaches_listings_and_favorites(tmp_path):
    db = Database(tmp_path / "a.db")
    w = Watch(name="Cam", keywords=["a"], location="x", new_price=399)
    db.save_watch(w)
    db.save_listing(w.id, _listing(), "new")
    [it] = db.listings_for(w.id)
    assert it.new_price == 399
    db.add_favorite(it, w.name)
    assert db.list_favorites()[0].new_price == 399
    w.new_price = None
    db.save_watch(w)
    assert db.get_watch(w.id).new_price is None
    assert db.listings_for(w.id)[0].new_price is None


def test_old_database_is_migrated_without_losing_data(tmp_path):
    path = tmp_path / "old.db"
    old = "\n".join(line for line in SCHEMA.splitlines() if "new_price" not in line)
    con = sqlite3.connect(path)
    con.executescript(old)
    con.execute("INSERT INTO watches(name, keywords, created_at) VALUES('Vieja', '[\"a\"]', 1)")
    con.commit()
    con.close()
    for _ in range(2):  # abrir dos veces no debe fallar
        [w] = Database(path).list_watches()
    assert w.name == "Vieja" and w.new_price is None


def test_share_new_price():
    w = Watch(name="C", keywords=["a"], location="x", new_price=399)
    assert share.load_watches(share.dump_watches([w]))[0].new_price == 399
    with pytest.raises(share.ShareError):
        share.load_watches(share.dump_watches([Watch(name="C", keywords=["a"], location="x", new_price="399")]))


def test_notifications_include_comparison(monkeypatch):
    toasts, sent = [], []
    monkeypatch.setattr(notifier, "windows_toast", lambda *a: toasts.append(a))
    monkeypatch.setattr(notifier, "telegram_config", lambda db: ("t", "c"))
    monkeypatch.setattr(notifier.telegram, "send_message", lambda t, c, text: sent.append(text))
    w = Watch(name="C", new_price=399)
    notifier.notify_matches(None, w, [_listing(str(i)) for i in range(9)], lambda m: None)
    assert "Nuevo 399 € · −25 %" in toasts[0][1]
    assert len(sent) == 9 and all("Nuevo 399 € · −25 %" in s for s in sent)


def test_google_button_click_does_not_open_the_listing():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QStandardItem, QStandardItemModel
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from app.ui.widgets import LISTING_ROLE, ListingGrid

    app = QApplication.instance() or QApplication([])
    grid, model = ListingGrid(), QStandardItemModel()
    row = QStandardItem()
    row.setData(SimpleNamespace(title="Osmo", price="300 €", price_amount=300.0, new_price=399, status="new", seen=True,
                                thumb_path=None, favorite=False, origin=None, city="Arona", posted_at=None), LISTING_ROLE)
    model.appendRow(row)
    grid.setModel(model)
    grid.resize(600, 500)
    grid.show()
    app.processEvents()
    google, opened = [], []
    grid.google_clicked.connect(google.append)
    grid.activated.connect(opened.append)
    pos = grid.card_delegate.google_rect(grid.visualRect(model.index(0, 0))).center()
    QTest.mouseClick(grid.viewport(), Qt.LeftButton, pos=pos)
    QTest.mouseDClick(grid.viewport(), Qt.LeftButton, pos=pos)
    assert len(google) >= 1 and not opened
    grid.close()
