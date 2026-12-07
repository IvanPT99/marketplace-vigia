"""Editor de vigilancias y ventana de ajustes."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel, QMessageBox, QPushButton,
    QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from .. import autostart, notifier
from ..db import Database, Watch
from .common import responsive_form
from .forms import LocationField, TelegramForm, WatchForm


def defaults(db: Database) -> dict:
    return {
        "location": db.get_setting("location", ""),
        "radius_km": int(db.get_setting("radius_km", "60")),
        "interval_hours": float(db.get_setting("interval_hours", "3")),
    }


class WatchDialog(QDialog):
    def __init__(self, db: Database, watch: Watch | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Editar vigilancia" if watch else "Nueva vigilancia")
        self.setMinimumSize(380, 420)
        self.resize(640, 740)
        self.db = db
        self.form = WatchForm(defaults(db), watch)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.form)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(scroll)
        lay.addWidget(buttons)
        self.saved_id: int | None = None

    def _save(self) -> None:
        err = self.form.validate()
        if err:
            QMessageBox.warning(self, "Falta algo", err)
            return
        self.saved_id = self.db.save_watch(self.form.to_watch())
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, db: Database, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ajustes")
        self.setMinimumSize(380, 420)
        self.resize(580, 560)
        self.db = db
        d = defaults(db)

        general = QWidget()
        self.location = LocationField(d["location"])
        self.radius = QSpinBox()
        self.radius.setRange(1, 500)
        self.radius.setSuffix(" km")
        self.radius.setValue(d["radius_km"])
        self.interval = QDoubleSpinBox()
        self.interval.setRange(1, 72)
        self.interval.setSingleStep(0.5)
        self.interval.setDecimals(1)
        self.interval.setSuffix(" h")
        self.interval.setValue(d["interval_hours"])
        self.autostart = QCheckBox("Abrir al iniciar Windows")
        self.autostart.setChecked(autostart.is_enabled())
        test_win = QPushButton("Probar aviso de Windows")
        test_win.clicked.connect(
            lambda: notifier.windows_toast("Marketplace Vigía", "Así se verán los avisos de anuncios nuevos.")
        )
        f = responsive_form(QFormLayout(general))
        intro = QLabel("Valores que se usan al crear una vigilancia nueva.")
        intro.setProperty("role", "muted")
        intro.setWordWrap(True)
        f.addRow(intro)
        f.addRow("Ubicación:", self.location)
        f.addRow("Radio:", self.radius)
        f.addRow("Comprobar cada:", self.interval)
        f.addRow("", self.autostart)
        f.addRow("", test_win)

        self.telegram = TelegramForm(db.get_setting("telegram_token", ""), db.get_setting("telegram_chat_id", ""))

        f.setContentsMargins(16, 16, 16, 16)
        tel_page = QWidget()
        tl = QVBoxLayout(tel_page)
        tl.setContentsMargins(16, 16, 16, 16)
        tl.addWidget(self.telegram)
        tl.addStretch(1)
        tabs = QTabWidget()
        for page, name in ((general, "General"), (tel_page, "Telegram")):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            tabs.addTab(scroll, name)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(buttons)

    def _save(self) -> None:
        self.db.set_setting("location", self.location.value())
        self.db.set_setting("radius_km", self.radius.value())
        self.db.set_setting("interval_hours", self.interval.value())
        token, chat = self.telegram.values()
        self.db.set_setting("telegram_token", token)
        self.db.set_setting("telegram_chat_id", chat)
        try:
            autostart.set_enabled(self.autostart.isChecked())
        except OSError as e:
            QMessageBox.warning(self, "Inicio con Windows", f"No se pudo cambiar: {e}")
        self.accept()
