"""Utilidades de interfaz: tareas en segundo plano, icono y formato de fechas."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QEvent, QObject, QThread, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFormLayout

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


FORM_BREAKPOINT = 540


class _FormWatcher(QObject):
    """Cambia la disposición del formulario según el ancho del widget que lo contiene."""

    def __init__(self, form: QFormLayout, host):
        super().__init__(host)
        self.form = form

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Resize:
            policy = QFormLayout.WrapAllRows if obj.width() < FORM_BREAKPOINT else QFormLayout.DontWrapRows
            if self.form.rowWrapPolicy() != policy:
                self.form.setRowWrapPolicy(policy)
        return False


class ThumbFetcher(QThread):
    """Descarga varias miniaturas a la vez y avisa de cada una en cuanto llega."""
    got = Signal(str, str)  # (listing_id, ruta)

    def __init__(self, jobs: list[tuple[str, str]], download, parent=None):
        super().__init__(parent)
        self.jobs = jobs            # [(listing_id, photo_url)]
        self.download = download    # función (url, listing_id) -> ruta | None

    def run(self) -> None:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(self.download, url, lid): lid for lid, url in self.jobs}
            for fut in as_completed(futures):
                try:
                    path = fut.result()
                except Exception:
                    path = None
                self.got.emit(futures[fut], path or "")


def responsive_form(form: QFormLayout) -> QFormLayout:
    """Etiquetas a la izquierda si cabe; si el formulario es estrecho, encima del campo."""
    form.setRowWrapPolicy(QFormLayout.DontWrapRows)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(10)
    host = form.parentWidget()
    if host is not None:
        host.installEventFilter(_FormWatcher(form, host))
    return form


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
