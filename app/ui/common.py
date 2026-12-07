"""Utilidades de interfaz: tareas en segundo plano, icono y formato de fechas."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QIcon

from .. import paths


class Task(QThread):
    """Ejecuta una función lenta fuera de la ventana para que no se congele."""
    done = Signal(object, object)  # (resultado, error)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self) -> None:
        try:
            self.done.emit(self.fn(), None)
        except Exception as e:  # se muestra al usuario
            self.done.emit(None, e)


def app_icon() -> QIcon:
    return QIcon(str(paths.ICON_PNG)) if paths.ICON_PNG.exists() else QIcon()


def fmt_when(ts: float | None) -> str:
    if not ts:
        return "—"
    dt = datetime.fromtimestamp(ts)
    today = datetime.now().date()
    days = (today - dt.date()).days
    if days == 0:
        return f"hoy {dt:%H:%M}"
    if days == 1:
        return f"ayer {dt:%H:%M}"
    return f"{dt:%d/%m %H:%M}"


def fmt_ago(ts: float | None) -> str:
    if not ts:
        return "—"
    secs = max(0, time.time() - ts)
    if secs < 3600:
        return f"hace {int(secs // 60)} min"
    if secs < 86400:
        return f"hace {int(secs // 3600)} h"
    return f"hace {int(secs // 86400)} d"


def fmt_until(ts: float | None) -> str:
    if ts is None:
        return "en cuanto se pueda"
    secs = ts - time.time()
    if secs <= 0:
        return "ya toca"
    h, m = int(secs // 3600), int(secs % 3600 // 60)
    return f"en {h} h {m} min" if h else f"en {m} min"


def fmt_hours(h: float) -> str:
    return f"{h:g} h"
