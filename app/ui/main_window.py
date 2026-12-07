"""Ventana principal: lista de vigilancias arriba, anuncios encontrados abajo."""
from __future__ import annotations

import time

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QLabel, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

from .. import paths
from ..db import Database
from ..scheduler import Scheduler
from .common import app_icon, fmt_ago, fmt_hours, fmt_until, fmt_when
from .dialogs import SettingsDialog, WatchDialog

WATCH_COLS = ["", "Nombre", "Palabras", "Cada", "Última comprobación", "Próxima", "Nuevos"]
LISTING_COLS = ["", "Título", "Precio", "Ciudad", "Publicado", "Encontrado", "Estado"]
STATUS_TEXT = {"new": "Nuevo", "filtered": "Descartado", "baseline": "Ya existía"}


def _fit_columns(table: QTableWidget, stretch: int, fixed: int | None = None, extra: int = 24) -> None:
    """Ajusta columnas al contenido con margen de sobra: el estilo de Windows 11 añade relleno
    que Qt no cuenta al medir, y sin este margen el texto sale cortado («Casas …»)."""
    header = table.horizontalHeader()
    for c in range(table.columnCount()):
        if c in (stretch, fixed):
            continue
        header.setSectionResizeMode(c, QHeaderView.Interactive)
        table.resizeColumnToContents(c)
        table.setColumnWidth(c, table.columnWidth(c) + extra)


def _item(text: str, data=None) -> QTableWidgetItem:
    it = QTableWidgetItem(text)
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if data is not None:
        it.setData(Qt.UserRole, data)
    return it


class MainWindow(QMainWindow):
    def __init__(self, db: Database, scheduler: Scheduler):
        super().__init__()
        self.db = db
        self.scheduler = scheduler
        self.setWindowTitle(paths.APP_TITLE)
        self.setWindowIcon(app_icon())
        self.resize(1100, 760)
        self._really_quit = False
        self._tray_hint_shown = False

        # Barra de botones
        tb = QToolBar()
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        self.act_new = QAction("➕ Nueva", self, triggered=self.new_watch)
        self.act_edit = QAction("✏️ Editar", self, triggered=self.edit_watch)
        self.act_delete = QAction("🗑 Borrar", self, triggered=self.delete_watch)
        self.act_toggle = QAction("⏸ Pausar", self, triggered=self.toggle_watch)
        self.act_now = QAction("🔎 Buscar ahora", self, triggered=self.check_now)
        self.act_settings = QAction("⚙️ Ajustes", self, triggered=self.open_settings)
        for a in (self.act_new, self.act_edit, self.act_delete, self.act_toggle, self.act_now):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.act_settings)

        # Vigilancias
        self.watches = QTableWidget(0, len(WATCH_COLS))
        self.watches.setHorizontalHeaderLabels(WATCH_COLS)
        self.watches.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.watches.setSelectionMode(QAbstractItemView.SingleSelection)
        self.watches.verticalHeader().hide()
        self.watches.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.watches.itemSelectionChanged.connect(self._on_watch_selected)
        self.watches.doubleClicked.connect(lambda _: self.edit_watch())

        # Anuncios
        self.listings = QTableWidget(0, len(LISTING_COLS))
        self.listings.setHorizontalHeaderLabels(LISTING_COLS)
        self.listings.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.listings.verticalHeader().hide()
        self.listings.verticalHeader().setDefaultSectionSize(70)
        self.listings.setIconSize(QSize(64, 64))
        lh = self.listings.horizontalHeader()
        lh.setSectionResizeMode(1, QHeaderView.Stretch)
        lh.setSectionResizeMode(0, QHeaderView.Fixed)
        self.listings.setColumnWidth(0, 74)
        self.listings.doubleClicked.connect(self._open_listing)
        self.show_all = QCheckBox("Mostrar también descartados y los que ya existían")
        self.show_all.toggled.connect(lambda _: self.refresh_listings())
        hint = QLabel("Doble clic en un anuncio para abrirlo en el navegador.")
        hint.setStyleSheet("color: gray")
        top = QHBoxLayout()
        top.addWidget(hint)
        top.addStretch(1)
        top.addWidget(self.show_all)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setStyleSheet(
            "QLabel { background: rgba(24,119,242,0.15); border: 1px solid rgba(24,119,242,0.5);"
            " border-radius: 6px; padding: 8px; }"
        )
        self.info.hide()
        listings_box = QWidget()
        lv = QVBoxLayout(listings_box)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addLayout(top)
        lv.addWidget(self.info)
        lv.addWidget(self.listings)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))

        tabs = QTabWidget()
        tabs.addTab(listings_box, "Anuncios encontrados")
        tabs.addTab(self.log_view, "Registro")

        split = QSplitter(Qt.Vertical)
        split.addWidget(self.watches)
        split.addWidget(tabs)
        split.setSizes([230, 530])
        self.setCentralWidget(split)

        # Barra de estado
        self.status_lbl = QLabel("")
        self.resume_btn = QPushButton("Reanudar búsquedas")
        self.resume_btn.clicked.connect(self._resume)
        self.statusBar().addWidget(self.status_lbl, 1)
        self.statusBar().addPermanentWidget(self.resume_btn)

        scheduler.progress.connect(self._on_progress)
        scheduler.watch_updated.connect(lambda _: self.refresh())
        scheduler.running_changed.connect(lambda _: self.refresh())
        scheduler.current_changed.connect(lambda _: self.refresh())

        self.clock = QTimer(self)
        self.clock.timeout.connect(self.refresh)
        self.clock.start(30_000)
        self.refresh()
        self._load_log()

    # ------------------------------------------------------------ datos
    def selected_watch_id(self) -> int | None:
        rows = self.watches.selectionModel().selectedRows()
        if not rows:
            return None
        return self.watches.item(rows[0].row(), 1).data(Qt.UserRole)

    def refresh(self) -> None:
        sel = self.selected_watch_id()
        counts = self.db.unseen_counts()
        ws = self.db.list_watches()
        self.watches.blockSignals(True)
        self.watches.setRowCount(len(ws))
        for r, w in enumerate(ws):
            dot = "●" if w.enabled else "○"
            state = _item(dot)
            state.setForeground(Qt.darkGreen if w.enabled else Qt.gray)
            if w.last_error:
                state.setText("⚠")
                state.setForeground(Qt.darkYellow)
                state.setToolTip(w.last_error)
            n = counts.get(w.id, 0)
            name = _item(w.name, w.id)
            if n:
                f = name.font()
                f.setBold(True)
                name.setFont(f)
            self.watches.setItem(r, 0, state)
            self.watches.setItem(r, 1, name)
            self.watches.setItem(r, 2, _item(" · ".join(w.keywords)))
            self.watches.setItem(r, 3, _item(fmt_hours(w.interval_hours)))
            self.watches.setItem(r, 4, _item(f"{fmt_when(w.last_check)} ({fmt_ago(w.last_check)})" if w.last_check else "Nunca"))
            if w.id == self.scheduler.current_id:
                nxt = "comprobando ahora…"
            else:
                nxt = fmt_until(w.next_check_at) if w.enabled else "Pausada"
            self.watches.setItem(r, 5, _item(nxt))
            self.watches.setItem(r, 6, _item(str(n) if n else ""))
            if w.id == sel:
                self.watches.selectRow(r)
        self.watches.blockSignals(False)
        _fit_columns(self.watches, stretch=2)
        if sel is None and ws:
            self.watches.selectRow(0)
        self._update_actions()
        self._update_status()
        self.refresh_listings()

    def refresh_listings(self) -> None:
        wid = self.selected_watch_id()
        items = self.db.listings_for(wid, self.show_all.isChecked()) if wid else []
        self.listings.setRowCount(len(items))
        for r, it in enumerate(items):
            icon_item = _item("", it.url)
            if it.thumb_path:
                pm = QPixmap(it.thumb_path)
                if not pm.isNull():
                    icon_item.setIcon(QIcon(pm.scaled(64, 64, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)))
            title = _item(it.title, it.url)
            title.setToolTip((it.description or "")[:600] + (f"\n\nMotivo: {it.reason}" if it.reason else ""))
            if it.status == "new" and not it.seen:
                f = title.font()
                f.setBold(True)
                title.setFont(f)
            cells = [icon_item, title, _item(it.price), _item(it.city), _item(fmt_when(it.posted_at)),
                     _item(fmt_when(it.found_at)), _item(STATUS_TEXT.get(it.status, it.status))]
            for c, cell in enumerate(cells):
                if it.status != "new":
                    cell.setForeground(Qt.gray)
                self.listings.setItem(r, c, cell)
        _fit_columns(self.listings, stretch=1, fixed=0)
        self._update_info(wid, has_items=bool(items))

    def _update_info(self, wid: int | None, has_items: bool) -> None:
        w = self.db.get_watch(wid) if wid else None
        msg = ""
        if w:
            running = self.scheduler.current_id == w.id
            if w.last_check is None:
                msg = (
                    ("🔎 Haciendo la primera comprobación… " if running else "Aún no se ha hecho la primera comprobación. ")
                    + "La primera vez solo guarda lo que ya hay publicado, sin avisar. Tarda unos minutos porque "
                    "busca cada palabra con pausas. Al terminar, esos anuncios aparecen como «Ya existía» si marcas "
                    "«Mostrar también…». Desde la siguiente comprobación, aquí verás los nuevos."
                )
            elif running:
                msg = "🔎 Comprobando ahora… los anuncios nuevos aparecerán aquí al terminar."
            elif not has_items:
                msg = (
                    f"Todavía no ha salido nada nuevo. Próxima comprobación {fmt_until(w.next_check_at)}. "
                    "Marca «Mostrar también…» para ver lo que ya había publicado."
                )
        self.info.setText(msg)
        self.info.setVisible(bool(msg))

    def _update_actions(self) -> None:
        wid = self.selected_watch_id()
        has = wid is not None
        for a in (self.act_edit, self.act_delete, self.act_toggle):
            a.setEnabled(has)
        self.act_now.setEnabled(has and not self.scheduler.is_running())
        if has:
            w = self.db.get_watch(wid)
            self.act_toggle.setText("⏸ Pausar" if w and w.enabled else "▶ Activar")

    def _update_status(self) -> None:
        paused = self.scheduler.paused_until()
        self.resume_btn.setVisible(paused > time.time())
        if self.scheduler.is_running():
            return  # el texto lo pone el progreso
        if paused > time.time():
            self.status_lbl.setText(f"⏸ Búsquedas en pausa por precaución hasta {fmt_when(paused)}.")
            return
        upcoming = [w.next_check_at for w in self.db.list_watches() if w.enabled]
        if not upcoming:
            self.status_lbl.setText("No hay vigilancias activas.")
        else:
            nxt = min((u or 0) for u in upcoming)
            self.status_lbl.setText(f"En espera. Próxima comprobación {fmt_until(nxt or None)}.")

    def _load_log(self) -> None:
        lines = [f"{fmt_when(r['ts'])}  {r['msg']}" for r in self.db.recent_logs()]
        self.log_view.setPlainText("\n".join(lines))
        self.log_view.verticalScrollBar().setValue(self.log_view.verticalScrollBar().maximum())

    def _on_progress(self, msg: str) -> None:
        self.status_lbl.setText("🔎 " + msg)
        self.log_view.appendPlainText(f"{fmt_when(time.time())}  {msg}")

    # ------------------------------------------------------------ acciones
    def _on_watch_selected(self) -> None:
        wid = self.selected_watch_id()
        self._update_actions()
        self.refresh_listings()
        if wid is not None and self.isVisible():
            # Al mirar una vigilancia, sus anuncios nuevos dejan de contar como "sin ver"
            QTimer.singleShot(4000, lambda: self._mark_seen(wid))

    def _mark_seen(self, wid: int) -> None:
        if self.selected_watch_id() == wid and self.isVisible():
            self.db.mark_seen(wid)
            row = self.watches.currentRow()
            if row >= 0:
                self.watches.item(row, 6).setText("")
                f = self.watches.item(row, 1).font()
                f.setBold(False)
                self.watches.item(row, 1).setFont(f)

    def _open_listing(self, index) -> None:
        url = self.listings.item(index.row(), 1).data(Qt.UserRole)
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def new_watch(self) -> None:
        dlg = WatchDialog(self.db, parent=self)
        if dlg.exec():
            self.refresh()
            self._select(dlg.saved_id)
            QMessageBox.information(
                self, "Vigilancia creada",
                "La primera comprobación solo guarda lo que ya hay publicado (sin avisar). "
                "A partir de la siguiente, te avisa de lo nuevo.",
            )

    def edit_watch(self) -> None:
        wid = self.selected_watch_id()
        if wid is None:
            return
        if WatchDialog(self.db, self.db.get_watch(wid), parent=self).exec():
            self.refresh()

    def delete_watch(self) -> None:
        wid = self.selected_watch_id()
        w = self.db.get_watch(wid) if wid else None
        if not w:
            return
        if QMessageBox.question(self, "Borrar", f"¿Borrar «{w.name}» y sus anuncios guardados?") == QMessageBox.Yes:
            self.db.delete_watch(wid)
            self.refresh()

    def toggle_watch(self) -> None:
        wid = self.selected_watch_id()
        w = self.db.get_watch(wid) if wid else None
        if w:
            self.db.set_enabled(wid, not w.enabled)
            self.refresh()

    def check_now(self) -> None:
        wid = self.selected_watch_id()
        w = self.db.get_watch(wid) if wid else None
        if not w:
            return
        if w.last_check and time.time() - w.last_check < 15 * 60:
            r = QMessageBox.question(
                self, "Buscar ahora",
                "Esta vigilancia se comprobó hace menos de 15 minutos. Buscar muy seguido aumenta el riesgo "
                "de que Facebook te bloquee. ¿Buscar igualmente?",
            )
            if r != QMessageBox.Yes:
                return
        if not self.scheduler.run_now([wid]):
            QMessageBox.information(self, "Buscar ahora", "Ya hay una comprobación en marcha. Espera a que termine.")

    def open_settings(self) -> None:
        if SettingsDialog(self.db, self).exec():
            self.refresh()

    def _resume(self) -> None:
        self.scheduler.resume()
        self.refresh()

    def _select(self, wid: int | None) -> None:
        for r in range(self.watches.rowCount()):
            if self.watches.item(r, 1).data(Qt.UserRole) == wid:
                self.watches.selectRow(r)
                return

    # ------------------------------------------------------------ ventana / bandeja
    def show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.refresh()
        self._load_log()

    def closeEvent(self, event) -> None:
        if self._really_quit:
            event.accept()
            return
        event.ignore()
        self.hide()
        if not self._tray_hint_shown and hasattr(self, "tray"):
            self._tray_hint_shown = True
            self.tray.showMessage(paths.APP_TITLE, "Sigo vigilando desde aquí. Clic derecho en el icono para salir.",
                                  app_icon(), 4000)
