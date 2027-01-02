"""Memoria interna de la app (SQLite): ajustes, vigilancias y anuncios vistos."""
from __future__ import annotations

import json
import random
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS watches (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    keywords        TEXT NOT NULL DEFAULT '[]',
    excludes        TEXT NOT NULL DEFAULT '[]',
    must_include    TEXT NOT NULL DEFAULT '[]',
    min_price       INTEGER,
    max_price       INTEGER,
    new_price       INTEGER,
    location        TEXT NOT NULL DEFAULT '',
    radius_km       INTEGER NOT NULL DEFAULT 60,
    interval_hours  REAL NOT NULL DEFAULT 3,
    enabled         INTEGER NOT NULL DEFAULT 1,
    notify_windows  INTEGER NOT NULL DEFAULT 1,
    notify_telegram INTEGER NOT NULL DEFAULT 1,
    last_check      REAL,
    next_check_at   REAL,
    last_error      TEXT,
    created_at      REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS listings (
    watch_id     INTEGER NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    listing_id   TEXT NOT NULL,
    title        TEXT,
    price        TEXT,
    price_amount REAL,
    city         TEXT,
    photo_url    TEXT,
    thumb_path   TEXT,
    description  TEXT,
    posted_at    REAL,
    found_at     REAL NOT NULL,
    status       TEXT NOT NULL,      -- baseline | new | filtered
    reason       TEXT,
    seen         INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (watch_id, listing_id)
);
CREATE TABLE IF NOT EXISTS favorites (
    listing_id   TEXT PRIMARY KEY,
    title        TEXT,
    price        TEXT,
    price_amount REAL,
    city         TEXT,
    photo_url    TEXT,
    thumb_path   TEXT,
    description  TEXT,
    posted_at    REAL,
    watch_name   TEXT,
    added_at     REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS log (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    ts    REAL NOT NULL,
    level TEXT NOT NULL,
    msg   TEXT NOT NULL
);
"""


@dataclass
class Watch:
    id: int | None = None
    name: str = ""
    keywords: list[str] = field(default_factory=list)
    excludes: list[str] = field(default_factory=list)
    must_include: list[str] = field(default_factory=list)
    min_price: int | None = None
    max_price: int | None = None
    new_price: int | None = None  # lo que cuesta nuevo, como referencia
    location: str = ""
    radius_km: int = 60
    interval_hours: float = 3.0
    enabled: bool = True
    notify_windows: bool = True
    notify_telegram: bool = True
    last_check: float | None = None
    next_check_at: float | None = None
    last_error: str | None = None
    created_at: float = 0.0

    def is_due(self, now: float) -> bool:
        if not self.enabled:
            return False
        return self.next_check_at is None or self.next_check_at <= now


@dataclass
class StoredListing:
    watch_id: int
    listing_id: str
    title: str
    price: str
    price_amount: float | None
    city: str
    photo_url: str
    thumb_path: str | None
    description: str
    posted_at: float | None
    found_at: float
    status: str
    reason: str | None
    seen: bool
    favorite: bool = False
    origin: str | None = None   # nombre de la vigilancia (en favoritos)
    new_price: int | None = None  # el de su vigilancia

    @property
    def url(self) -> str:
        return f"https://www.facebook.com/marketplace/item/{self.listing_id}/"


_JSON_FIELDS = ("keywords", "excludes", "must_include")
_BOOL_FIELDS = ("enabled", "notify_windows", "notify_telegram")


def _row_to_watch(row: sqlite3.Row) -> Watch:
    data = dict(row)
    for f in _JSON_FIELDS:
        data[f] = json.loads(data[f] or "[]")
    for f in _BOOL_FIELDS:
        data[f] = bool(data[f])
    return Watch(**data)


def jittered_interval(hours: float) -> float:
    """Intervalo en segundos con algo de azar para no buscar siempre a la misma hora exacta."""
    return hours * 3600 * random.uniform(0.92, 1.12)


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        with closing(self._connect()) as con:
            con.executescript(SCHEMA)
            # Bases de datos creadas antes de existir el precio nuevo.
            if "new_price" not in {r["name"] for r in con.execute("PRAGMA table_info(watches)")}:
                con.execute("ALTER TABLE watches ADD COLUMN new_price INTEGER")
            con.execute("PRAGMA journal_mode=WAL")
            con.commit()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with closing(self._connect()) as con:
            cur = con.execute(sql, params)
            con.commit()
            return cur

    def _query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with closing(self._connect()) as con:
            return con.execute(sql, params).fetchall()

    # ---------- ajustes ----------
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        rows = self._query("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0]["value"] if rows else default

    def set_setting(self, key: str, value) -> None:
        self._exec(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, None if value is None else str(value)),
        )

    # ---------- vigilancias ----------
    def list_watches(self) -> list[Watch]:
        return [_row_to_watch(r) for r in self._query("SELECT * FROM watches ORDER BY id")]

    def get_watch(self, watch_id: int) -> Watch | None:
        rows = self._query("SELECT * FROM watches WHERE id=?", (watch_id,))
        return _row_to_watch(rows[0]) if rows else None

    def save_watch(self, w: Watch) -> int:
        values = (
            w.name, json.dumps(w.keywords, ensure_ascii=False), json.dumps(w.excludes, ensure_ascii=False),
            json.dumps(w.must_include, ensure_ascii=False), w.min_price, w.max_price, w.location,
            w.radius_km, w.interval_hours, int(w.enabled), int(w.notify_windows), int(w.notify_telegram),
            w.new_price,
        )
        if w.id is None:
            cur = self._exec(
                "INSERT INTO watches(name, keywords, excludes, must_include, min_price, max_price, location, "
                "radius_km, interval_hours, enabled, notify_windows, notify_telegram, new_price, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                values + (time.time(),),
            )
            w.id = cur.lastrowid
            return w.id
        old = self.get_watch(w.id)
        next_check = old.next_check_at if old else None
        if old and old.last_check and old.interval_hours != w.interval_hours:
            next_check = old.last_check + w.interval_hours * 3600
        self._exec(
            "UPDATE watches SET name=?, keywords=?, excludes=?, must_include=?, min_price=?, max_price=?, "
            "location=?, radius_km=?, interval_hours=?, enabled=?, notify_windows=?, notify_telegram=?, "
            "new_price=?, next_check_at=? WHERE id=?",
            values + (next_check, w.id),
        )
        return w.id

    def delete_watch(self, watch_id: int) -> None:
        self._exec("DELETE FROM listings WHERE watch_id=?", (watch_id,))
        self._exec("DELETE FROM watches WHERE id=?", (watch_id,))

    def set_enabled(self, watch_id: int, enabled: bool) -> None:
        self._exec("UPDATE watches SET enabled=? WHERE id=?", (int(enabled), watch_id))

    def mark_checked(self, watch_id: int, now: float | None = None, error: str | None = None) -> None:
        now = now or time.time()
        w = self.get_watch(watch_id)
        if w is None:
            return
        if error:
            # Reintento prudente: como mucho en 1 hora, nunca antes de lo normal si el intervalo es menor.
            next_at = now + min(w.interval_hours * 3600, 3600)
            self._exec(
                "UPDATE watches SET next_check_at=?, last_error=? WHERE id=?", (next_at, error[:500], watch_id)
            )
        else:
            next_at = now + jittered_interval(w.interval_hours)
            self._exec(
                "UPDATE watches SET last_check=?, next_check_at=?, last_error=NULL WHERE id=?",
                (now, next_at, watch_id),
            )

    # ---------- anuncios ----------
    def known_listing_ids(self, watch_id: int) -> set[str]:
        return {r["listing_id"] for r in self._query("SELECT listing_id FROM listings WHERE watch_id=?", (watch_id,))}

    def save_listing(self, watch_id: int, listing, status: str, reason: str | None = None) -> None:
        self._exec(
            "INSERT OR IGNORE INTO listings(watch_id, listing_id, title, price, price_amount, city, photo_url, "
            "description, posted_at, found_at, status, reason, seen) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                watch_id, listing.id, listing.title, listing.price, listing.price_amount, listing.city,
                listing.photo_url, listing.description, listing.posted_at, time.time(), status, reason,
                0 if status == "new" else 1,
            ),
        )

    def set_thumb(self, watch_id: int, listing_id: str, path: str) -> None:
        self._exec(
            "UPDATE listings SET thumb_path=? WHERE watch_id=? AND listing_id=?", (path, watch_id, listing_id)
        )

    def listings_for(self, watch_id: int, show_all: bool = False, limit: int = 300) -> list[StoredListing]:
        where = "" if show_all else "AND l.status='new'"
        rows = self._query(
            f"SELECT l.*, (f.listing_id IS NOT NULL) AS favorite, w.new_price FROM listings l "
            "JOIN watches w ON w.id = l.watch_id "
            f"LEFT JOIN favorites f ON f.listing_id = l.listing_id WHERE l.watch_id=? {where} "
            "ORDER BY l.found_at DESC, COALESCE(l.posted_at, 0) DESC LIMIT ?",
            (watch_id, limit),
        )
        return [StoredListing(**{**dict(r), "seen": bool(r["seen"]), "favorite": bool(r["favorite"])}) for r in rows]

    # ---------- favoritos (copia aparte: sobreviven aunque se borre la vigilancia) ----------
    def add_favorite(self, it: StoredListing, watch_name: str | None) -> None:
        self._exec(
            "INSERT OR REPLACE INTO favorites(listing_id, title, price, price_amount, city, photo_url, thumb_path, "
            "description, posted_at, watch_name, added_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (it.listing_id, it.title, it.price, it.price_amount, it.city, it.photo_url, it.thumb_path,
             it.description, it.posted_at, watch_name, time.time()),
        )

    def set_thumb_everywhere(self, listing_id: str, path: str) -> None:
        """Mismo anuncio puede estar en varias vigilancias y en favoritos."""
        self._exec("UPDATE listings SET thumb_path=? WHERE listing_id=?", (path, listing_id))
        self._exec("UPDATE favorites SET thumb_path=? WHERE listing_id=?", (path, listing_id))

    def set_favorite_thumb(self, listing_id: str, path: str) -> None:
        self._exec("UPDATE favorites SET thumb_path=? WHERE listing_id=?", (path, listing_id))

    def remove_favorite(self, listing_id: str) -> None:
        self._exec("DELETE FROM favorites WHERE listing_id=?", (listing_id,))

    def favorites_count(self) -> int:
        return self._query("SELECT COUNT(*) AS n FROM favorites")[0]["n"]

    def list_favorites(self) -> list[StoredListing]:
        rows = self._query(
            "SELECT f.*, (SELECT w.new_price FROM watches w WHERE w.name = f.watch_name LIMIT 1) AS new_price "
            "FROM favorites f ORDER BY added_at DESC"
        )
        return [
            StoredListing(
                watch_id=0, listing_id=r["listing_id"], title=r["title"], price=r["price"],
                price_amount=r["price_amount"], city=r["city"], photo_url=r["photo_url"],
                thumb_path=r["thumb_path"], description=r["description"], posted_at=r["posted_at"],
                found_at=r["added_at"], status="new", reason=None, seen=True, favorite=True,
                origin=r["watch_name"], new_price=r["new_price"],
            )
            for r in rows
        ]

    def unseen_counts(self) -> dict[int, int]:
        rows = self._query(
            "SELECT watch_id, COUNT(*) AS n FROM listings WHERE status='new' AND seen=0 GROUP BY watch_id"
        )
        return {r["watch_id"]: r["n"] for r in rows}

    def mark_seen(self, watch_id: int) -> None:
        self._exec("UPDATE listings SET seen=1 WHERE watch_id=? AND seen=0", (watch_id,))

    # ---------- registro ----------
    def add_log(self, level: str, msg: str) -> None:
        self._exec("INSERT INTO log(ts, level, msg) VALUES(?,?,?)", (time.time(), level, msg))
        self._exec("DELETE FROM log WHERE id <= (SELECT MAX(id) - 2000 FROM log)")

    def recent_logs(self, limit: int = 300) -> list[sqlite3.Row]:
        return list(reversed(self._query("SELECT * FROM log ORDER BY id DESC LIMIT ?", (limit,))))
