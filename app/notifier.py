"""Avisos: notificación de Windows (resumen) y Telegram (un mensaje por anuncio)."""
from __future__ import annotations

import requests

from . import paths, telegram
from .db import Database, Watch
from .reference import compare

MAX_TELEGRAM_PHOTOS = 8


def _price_line(it, new_price: int | None = None) -> str:
    bits = [b for b in (it.price, it.city, compare(it.price_amount, new_price)) if b]
    return " · ".join(bits)


def windows_toast(title: str, message: str, url: str | None = None) -> None:
    from winotify import Notification, audio

    toast = Notification(
        app_id=paths.APP_TITLE,
        title=title,
        msg=message[:250],
        icon=str(paths.ICON_PNG) if paths.ICON_PNG.exists() else "",
        launch=url or "",
    )
    toast.set_audio(audio.Default, loop=False)
    toast.show()


def telegram_config(db: Database) -> tuple[str, str] | None:
    token, chat = db.get_setting("telegram_token"), db.get_setting("telegram_chat_id")
    return (token, chat) if token and chat else None


def notify_matches(db: Database, watch: Watch, matches: list, log) -> None:
    if not matches:
        return
    n = len(matches)
    if watch.notify_windows:
        try:
            lines = [f"{it.title} — {_price_line(it, watch.new_price)}" for it in matches[:3]]
            if n > 3:
                lines.append(f"y {n - 3} más…")
            windows_toast(
                f"{watch.name}: {n} anuncio{'s' if n > 1 else ''} nuevo{'s' if n > 1 else ''}",
                "\n".join(lines),
                matches[0].url if n == 1 else None,
            )
        except Exception as e:
            log(f"Aviso de Windows falló: {e}")

    cfg = telegram_config(db)
    if watch.notify_telegram and cfg:
        token, chat = cfg
        try:
            for it in matches[:MAX_TELEGRAM_PHOTOS]:
                caption = (
                    f"🔔 <b>{telegram.esc(watch.name)}</b>\n"
                    f"<b>{telegram.esc(it.title)}</b>\n{telegram.esc(_price_line(it, watch.new_price))}\n{it.url}"
                )
                try:
                    if it.photo_url:
                        telegram.send_photo(token, chat, it.photo_url, caption)
                    else:
                        telegram.send_message(token, chat, caption)
                except telegram.TelegramError:
                    telegram.send_message(token, chat, caption)
            rest = matches[MAX_TELEGRAM_PHOTOS:]
            if rest:
                lines = [f"• {telegram.esc(it.title)} — {telegram.esc(_price_line(it, watch.new_price))}\n{it.url}" for it in rest]
                telegram.send_message(token, chat, f"…y {len(rest)} más en <b>{telegram.esc(watch.name)}</b>:\n" + "\n".join(lines))
        except telegram.TelegramError as e:
            log(f"Telegram falló: {e}")


def notify_problem(db: Database, text: str, log) -> None:
    try:
        windows_toast(paths.APP_TITLE, text)
    except Exception as e:
        log(f"Aviso de Windows falló: {e}")
    cfg = telegram_config(db)
    if cfg:
        try:
            telegram.send_message(cfg[0], cfg[1], f"⚠️ {telegram.esc(text)}")
        except telegram.TelegramError as e:
            log(f"Telegram falló: {e}")


def download_thumb(url: str, listing_id: str) -> str | None:
    if not url:
        return None
    path = paths.thumbs_dir() / f"{listing_id}.jpg"
    if path.exists():
        return str(path)
    try:
        r = requests.get(url, timeout=20)
        if r.ok and r.content:
            path.write_bytes(r.content)
            return str(path)
    except requests.RequestException:
        pass
    return None
