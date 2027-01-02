"""Formularios reutilizados por el asistente, los ajustes y el editor de vigilancias."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from .. import telegram
from ..db import Watch
from ..filters import MAX_KEYWORDS, split_words
from ..scraper import Browser, normalize_location
from .common import Task, responsive_form


def _check_location(loc: str):
    with Browser(persistent=False) as b:
        return b.check_location(loc)


class LocationField(QWidget):
    def __init__(self, value: str = "", parent=None):
        super().__init__(parent)
        self.edit = QLineEdit(value)
        self.edit.setPlaceholderText("Ciudad (p. ej. madrid) o URL de Marketplace")
        self.btn = QPushButton("Comprobar")
        self.btn.clicked.connect(self._check)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status.hide()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.edit, 1)
        row.addWidget(self.btn)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(row)
        lay.addWidget(self.status)
        self._task = None
        self.verified = False
        self.edit.textEdited.connect(lambda _: setattr(self, "verified", False))

    def value(self) -> str:
        return normalize_location(self.edit.text())

    def _check(self) -> None:
        loc = self.value()
        self.status.show()
        if not loc:
            self.status.setText("Escribe una ciudad primero.")
            return
        self.btn.setEnabled(False)
        self.status.setText(f"Probando «{loc}» en Marketplace… (unos segundos)")
        self._task = Task(lambda: _check_location(loc), self)
        self._task.done.connect(self._on_checked)
        self._task.start()

    def _on_checked(self, result, error) -> None:
        self.btn.setEnabled(True)
        if error:
            self.status.setText(f"✘ No se pudo comprobar: {error}")
            return
        ok, city, n = result
        self.verified = ok
        if ok:
            self.status.setText(f"✔ Funciona: {n} anuncios de prueba, sobre todo en {city or 'la zona'}.")
        else:
            self.status.setText(
                "✘ Facebook no reconoce esa ciudad. Abre Marketplace en tu navegador, elige tu ubicación "
                "y pega aquí la dirección (URL) de la página."
            )


class TelegramForm(QWidget):
    HELP = (
        "<ol style='margin-left:-20px'>"
        "<li>En Telegram abre <b>@BotFather</b>, escribe <code>/newbot</code> y elige un nombre.</li>"
        "<li>Copia el <b>token</b> que te da y pégalo abajo.</li>"
        "<li>Abre tu bot nuevo en Telegram y mándale cualquier mensaje (p. ej. «hola»).</li>"
        "<li>Pulsa <b>Detectar mi chat</b> y luego <b>Enviar prueba</b>.</li>"
        "</ol>"
    )

    def __init__(self, token: str = "", chat_id: str = "", parent=None):
        super().__init__(parent)
        self.token = QLineEdit(token)
        self.token.setPlaceholderText("123456789:AA…")
        self.chat = QLineEdit(chat_id)
        self.chat.setPlaceholderText("Se rellena solo con «Detectar mi chat»")
        detect = QPushButton("Detectar mi chat")
        test = QPushButton("Enviar prueba")
        detect.clicked.connect(self._detect)
        test.clicked.connect(self._test)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        help_lbl = QLabel(self.HELP)
        help_lbl.setWordWrap(True)

        form = responsive_form(QFormLayout())
        form.addRow("Token del bot:", self.token)
        form.addRow("ID del chat:", self.chat)
        buttons = QHBoxLayout()
        buttons.addWidget(detect)
        buttons.addWidget(test)
        buttons.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(help_lbl)
        lay.addLayout(form)
        lay.addLayout(buttons)
        lay.addWidget(self.status)
        self._task = None

    def values(self) -> tuple[str, str]:
        return self.token.text().strip(), self.chat.text().strip()

    def _run(self, fn, on_ok, waiting: str) -> None:
        self.status.setText(waiting)
        self._task = Task(fn, self)
        self._task.done.connect(lambda res, err: self.status.setText(f"✘ {err}") if err else on_ok(res))
        self._task.start()

    def _detect(self) -> None:
        token = self.values()[0]
        if not token:
            self.status.setText("Pega primero el token del bot.")
            return

        def ok(res):
            if not res:
                self.status.setText("✘ El bot aún no ha recibido mensajes. Escríbele «hola» en Telegram y vuelve a pulsar.")
                return
            self.chat.setText(res[0])
            self.status.setText(f"✔ Chat encontrado: {res[1] or res[0]}")

        self._run(lambda: telegram.detect_chat(token), ok, "Buscando tu chat…")

    def _test(self) -> None:
        token, chat = self.values()
        if not token or not chat:
            self.status.setText("Faltan el token o el ID del chat.")
            return
        self._run(
            lambda: telegram.send_message(token, chat, "✅ Marketplace Vigía conectado. Aquí te llegarán los avisos."),
            lambda _: self.status.setText("✔ Mensaje enviado. Míralo en Telegram."),
            "Enviando…",
        )


def _price_spin(special: str) -> QSpinBox:
    s = QSpinBox()
    s.setRange(0, 10_000_000)
    s.setSingleStep(100)
    s.setSuffix(" €")
    s.setSpecialValueText(special)
    return s


class WatchForm(QWidget):
    """Campos de una vigilancia."""

    def __init__(self, defaults: dict, watch: Watch | None = None, parent=None):
        super().__init__(parent)
        w = watch or Watch(
            location=defaults.get("location", ""),
            radius_km=int(defaults.get("radius_km", 60)),
            interval_hours=float(defaults.get("interval_hours", 3)),
        )
        self.name = QLineEdit(w.name)
        self.name.setPlaceholderText("p. ej. Casas contenedor")
        self.keywords = QPlainTextEdit("\n".join(w.keywords))
        self.keywords.setPlaceholderText("Una búsqueda por línea:\ncasa contenedor\ncasa prefabricada\nmodulo habitable")
        self.excludes = QPlainTextEdit("\n".join(w.excludes))
        self.excludes.setPlaceholderText("Descarta el anuncio si el título o la descripción contiene…\nalquiler\nbusco")
        self.must = QPlainTextEdit("\n".join(w.must_include))
        self.must.setPlaceholderText("(Opcional) Solo avisa si aparece alguna de estas…")
        for box in (self.keywords, self.excludes, self.must):
            box.setMinimumHeight(70)
            box.setMaximumHeight(110)
        self.min_price = _price_spin("Sin mínimo")
        self.max_price = _price_spin("Sin máximo")
        self.min_price.setValue(w.min_price or 0)
        self.max_price.setValue(w.max_price or 0)
        self.new_price = _price_spin("Sin referencia")
        self.new_price.setValue(w.new_price or 0)
        self.location = LocationField(w.location)
        self.radius = QSpinBox()
        self.radius.setRange(1, 500)
        self.radius.setSuffix(" km")
        self.radius.setValue(w.radius_km)
        self.interval = QDoubleSpinBox()
        self.interval.setRange(1, 72)
        self.interval.setSingleStep(0.5)
        self.interval.setDecimals(1)
        self.interval.setSuffix(" h")
        self.interval.setValue(w.interval_hours)
        self.enabled = QCheckBox("Activa")
        self.enabled.setChecked(w.enabled)
        self.n_windows = QCheckBox("Aviso de Windows")
        self.n_windows.setChecked(w.notify_windows)
        self.n_telegram = QCheckBox("Aviso por Telegram")
        self.n_telegram.setChecked(w.notify_telegram)

        prices = QHBoxLayout()
        prices.setSpacing(8)
        for spin in (self.min_price, self.max_price):
            spin.setMinimumWidth(120)
            spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        prices.addWidget(self.min_price, 1)
        prices.addWidget(QLabel("a"))
        prices.addWidget(self.max_price, 1)
        notify = QHBoxLayout()
        notify.setSpacing(20)
        notify.addWidget(self.n_windows)
        notify.addWidget(self.n_telegram)
        notify.addStretch(1)

        form = responsive_form(QFormLayout(self))
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("Nombre:", self.name)
        form.addRow("Palabras a buscar:", self.keywords)
        form.addRow("Excluir si contiene:", self.excludes)
        form.addRow("Debe contener:", self.must)
        form.addRow("Precio:", prices)
        form.addRow("Cuesta nuevo:", self.new_price)
        form.addRow("Ubicación:", self.location)
        form.addRow("Radio:", self.radius)
        form.addRow("Comprobar cada:", self.interval)
        form.addRow("Avisos:", notify)
        form.addRow("", self.enabled)
        hint = QLabel("Cada palabra es una búsqueda aparte (más palabras = más peticiones a Facebook).")
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        form.addRow("", hint)
        self._base = watch

    def is_blank(self) -> bool:
        return not self.name.text().strip() and not self.keywords.toPlainText().strip()

    def validate(self) -> str | None:
        if not self.name.text().strip():
            return "Ponle un nombre a la vigilancia."
        if not split_words(self.keywords.toPlainText()):
            return "Añade al menos una palabra a buscar."
        if len(split_words(self.keywords.toPlainText())) > MAX_KEYWORDS:
            return f"Máximo {MAX_KEYWORDS} palabras por vigilancia, para no hacer demasiadas peticiones."
        if not self.location.value():
            return "Indica la ubicación."
        if self.max_price.value() and self.min_price.value() > self.max_price.value():
            return "El precio mínimo es mayor que el máximo."
        return None

    def to_watch(self) -> Watch:
        w = self._base or Watch()
        w.name = self.name.text().strip()
        w.keywords = split_words(self.keywords.toPlainText())
        w.excludes = split_words(self.excludes.toPlainText())
        w.must_include = split_words(self.must.toPlainText())
        w.min_price = self.min_price.value() or None
        w.max_price = self.max_price.value() or None
        w.new_price = self.new_price.value() or None
        w.location = self.location.value()
        w.radius_km = self.radius.value()
        w.interval_hours = self.interval.value()
        w.enabled = self.enabled.isChecked()
        w.notify_windows = self.n_windows.isChecked()
        w.notify_telegram = self.n_telegram.isChecked()
        return w
