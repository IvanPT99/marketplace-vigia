"""Asistente de la primera vez."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QFormLayout, QLabel, QMessageBox, QScrollArea, QSpinBox, QVBoxLayout, QWizard,
    QWizardPage,
)

from .. import autostart
from ..db import Database
from .common import app_icon, responsive_form
from .forms import LocationField, TelegramForm, WatchForm


def _label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    return lbl


class IntroPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Bienvenido a Marketplace Vigía")
        lay = QVBoxLayout(self)
        lay.addWidget(_label(
            "Esta app vigila búsquedas de Facebook Marketplace y te avisa cuando aparecen anuncios nuevos, "
            "por Windows y por Telegram.<br><br>"
            "<b>No usa tu cuenta de Facebook.</b> Mira Marketplace como un visitante sin sesión, "
            "así que tu cuenta de vendedor no corre ningún riesgo.<br><br>"
            "Para ir con cuidado, busca cada pocas horas y deja pausas al azar entre búsqueda y búsqueda.<br><br>"
            "En los siguientes pasos configuramos tu zona, Telegram y tu primera vigilancia."
        ))


class LocationPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("¿Dónde buscas?")
        self.setSubTitle("Escribe tu ciudad y pulsa «Comprobar» para ver si Marketplace la reconoce.")
        self.location = LocationField("")
        self.radius = QSpinBox()
        self.radius.setRange(1, 500)
        self.radius.setValue(60)
        self.radius.setSuffix(" km")
        f = responsive_form(QFormLayout(self))
        f.addRow("Ubicación:", self.location)
        f.addRow("Radio:", self.radius)
        hint = _label("Si tu pueblo no funciona, abre Marketplace en el navegador, elige tu ubicación y pega "
                      "aquí la URL.")
        hint.setProperty("role", "muted")
        f.addRow("", hint)

    def validatePage(self) -> bool:
        if not self.location.value():
            QMessageBox.warning(self, "Ubicación", "Escribe una ciudad.")
            return False
        if not self.location.verified:
            r = QMessageBox.question(self, "Ubicación", "No has comprobado la ubicación. ¿Seguir igualmente?")
            return r == QMessageBox.Yes
        return True


class TelegramPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Avisos por Telegram (opcional)")
        self.setSubTitle("Puedes dejarlo vacío y configurarlo más tarde en Ajustes.")
        self.form = TelegramForm()
        lay = QVBoxLayout(self)
        lay.addWidget(self.form)

    def validatePage(self) -> bool:
        token, chat = self.form.values()
        if token and not chat:
            QMessageBox.warning(self, "Telegram", "Falta el ID del chat: pulsa «Detectar mi chat».")
            return False
        return True


class FrequencyPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("¿Cada cuánto buscar?")
        self.interval = QDoubleSpinBox()
        self.interval.setRange(1, 72)
        self.interval.setSingleStep(0.5)
        self.interval.setDecimals(1)
        self.interval.setValue(3)
        self.interval.setSuffix(" h")
        self.autostart = QCheckBox("Abrir la app al iniciar Windows (recomendado)")
        self.autostart.setChecked(True)
        f = responsive_form(QFormLayout(self))
        f.addRow(_label(
            "Valor por defecto para cada vigilancia; luego puedes cambiarlo en cada una. "
            "Entre 2 y 4 horas es un buen equilibrio. Lo mínimo es 1 hora.<br><br>"
            "Al encender el PC, la app mira qué vigilancias llevan más tiempo del indicado sin comprobarse "
            "y solo busca esas."
        ))
        f.addRow("Comprobar cada:", self.interval)
        f.addRow("", self.autostart)


class FirstWatchPage(QWizardPage):
    def __init__(self, wizard: "SetupWizard"):
        super().__init__()
        self.wiz = wizard
        self.setTitle("Tu primera vigilancia")
        self.setSubTitle("Puedes dejarla vacía y crearla después desde la ventana principal.")
        self.lay = QVBoxLayout(self)
        self.form: WatchForm | None = None

    def initializePage(self) -> None:
        if self.form:
            return
        self.form = WatchForm(self.wiz.defaults())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.form)
        self.lay.addWidget(scroll)

    def validatePage(self) -> bool:
        if self.form.is_blank():
            return True
        err = self.form.validate()
        if err:
            QMessageBox.warning(self, "Falta algo", err)
            return False
        return True


class SetupWizard(QWizard):
    def __init__(self, db: Database, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Marketplace Vigía — Primera configuración")
        self.setWindowIcon(app_icon())
        self.setWizardStyle(QWizard.ModernStyle)
        self.setMinimumSize(440, 480)
        self.resize(700, 740)
        self.setButtonText(QWizard.NextButton, "Siguiente >")
        self.setButtonText(QWizard.BackButton, "< Atrás")
        self.setButtonText(QWizard.FinishButton, "Terminar")
        self.setButtonText(QWizard.CancelButton, "Cancelar")
        self.p_location = LocationPage()
        self.p_telegram = TelegramPage()
        self.p_freq = FrequencyPage()
        self.p_watch = FirstWatchPage(self)
        for p in (IntroPage(), self.p_location, self.p_telegram, self.p_freq, self.p_watch):
            self.addPage(p)

    def defaults(self) -> dict:
        return {
            "location": self.p_location.location.value(),
            "radius_km": self.p_location.radius.value(),
            "interval_hours": self.p_freq.interval.value(),
        }

    def accept(self) -> None:
        d = self.defaults()
        for k, v in d.items():
            self.db.set_setting(k, v)
        token, chat = self.p_telegram.form.values()
        self.db.set_setting("telegram_token", token)
        self.db.set_setting("telegram_chat_id", chat)
        try:
            autostart.set_enabled(self.p_freq.autostart.isChecked())
        except OSError:
            pass
        if self.p_watch.form and not self.p_watch.form.is_blank():
            self.db.save_watch(self.p_watch.form.to_watch())
        self.db.set_setting("setup_done", 1)
        super().accept()
