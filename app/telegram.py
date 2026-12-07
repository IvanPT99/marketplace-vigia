"""Mensajes a Telegram mediante la API de bots (sin librerías extra)."""
from __future__ import annotations

import html

import requests

API = "https://api.telegram.org/bot{token}/{method}"
TIMEOUT = 20


class TelegramError(Exception):
    pass


def _call(token: str, method: str, **params) -> dict:
    try:
        r = requests.post(API.format(token=token.strip(), method=method), data=params, timeout=TIMEOUT)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise TelegramError(f"No se pudo contactar con Telegram: {e}") from e
    if not data.get("ok"):
        raise TelegramError(data.get("description") or "Error desconocido de Telegram")
    return data["result"]


def bot_name(token: str) -> str:
    return _call(token, "getMe").get("username", "")


def detect_chat(token: str) -> tuple[str, str] | None:
    """Busca el último chat que escribió al bot. Devuelve (chat_id, nombre) o None."""
    updates = _call(token, "getUpdates")
    for upd in reversed(updates):
        msg = upd.get("message") or upd.get("channel_post") or upd.get("my_chat_member") or {}
        chat = msg.get("chat")
        if chat:
            name = chat.get("first_name") or chat.get("title") or chat.get("username") or ""
            return str(chat["id"]), name
    return None


def send_message(token: str, chat_id: str, text: str) -> None:
    _call(token, "sendMessage", chat_id=chat_id, text=text, parse_mode="HTML", disable_web_page_preview="true")


def send_photo(token: str, chat_id: str, photo_url: str, caption: str) -> None:
    _call(token, "sendPhoto", chat_id=chat_id, photo=photo_url, caption=caption, parse_mode="HTML")


def esc(text: str) -> str:
    return html.escape(text or "", quote=False)
