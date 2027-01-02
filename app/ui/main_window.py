"""Ventana principal adaptable.

Ancho (>= 860 px): barra lateral (favoritos + vigilancias) y contenido a la derecha.
Estrecho: la barra lateral se oculta y se elige la vigilancia con un desplegable.
Las fichas de anuncios se reparten en tantas columnas como quepan.
"""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QIcon, QKeySequence, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSplitter, QStackedWidget,
    QToolButton, QVBoxLayout, QWidget,
)

from .. import notifier, paths, share
from ..db import Database, StoredListing, Watch
from ..reference import google_url
from ..scheduler import Scheduler
from . import theme
from .common import Task, ThumbFetcher, app_icon, fmt_ago, fmt_hours, fmt_until, fmt_when
from .dialogs import SettingsDialog, WatchDialog
from .widgets import LISTING_ROLE, WATCH_ROLE, ElidedLabel, FlowLayout, ListingGrid, WatchDelegate

FAV_ID = -1           # entrada «Favoritos» de la barra lateral
NARROW = 860          # por debajo, la barra lateral se convierte en desplegable
COMPACT = 600         # por debajo, los botones secundarios pasan al menú «⋯»


def _label(text: str = "", role: str | None = None, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if role:
        lbl.setProperty("role", role)
    lbl.setWordWrap(wrap)
    return lbl


def _button(text: str, kind: str | None = None) -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    b.setCursor(Qt.PointingHandCursor)
    return b


class MainWindow(QMainWindow):
    def __init__(self, db: Database, scheduler: Scheduler):
        super().__init__()
        self.db = db
        self.scheduler = scheduler
        self.setWindowTitle(paths.APP_TITLE)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(420, 480)
        self._really_quit = False
        self._tray_hint_shown = False
        self._selected: int | None = None
        self._watch_ids: list[int] = []
        self._tasks: list[Task] = []
        self._fetching: set[str] = set()
        self.settings = QSettings(paths.APP_NAME, "ventana")

        # ---------------- barra lateral
        self.sidebar = QWidget(objectName="sidebar")
        self.sidebar.setMinimumWidth(190)
        self.sidebar.setMaximumWidth(420)
        brand = _label(paths.APP_TITLE, "brand")
        self.watch_list = QListWidget(objectName="watchlist")
        self.watch_list.setItemDelegate(WatchDelegate(self.watch_list))
        self.watch_list.setMouseTracking(True)
        self.watch_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.watch_list.currentRowChanged.connect(self._on_list_row)
        self.btn_new = _button("Nueva vigilancia", "primary")
        self.btn_new.clicked.connect(self.new_watch)
        self.btn_import = _button("Importar vigilancias")
        self.btn_import.clicked.connect(self.import_watches)
        self.btn_settings = _button("Ajustes", "flat")
        self.btn_settings.clicked.connect(self.open_settings)
        sv = QVBoxLayout(self.sidebar)
        sv.setContentsMargins(0, 16, 0, 12)
        sv.setSpacing(8)
        brand.setContentsMargins(16, 0, 16, 6)
        sv.addWidget(brand)
        sv.addWidget(self.watch_list, 1)
        foot = QVBoxLayout()
        foot.setContentsMargins(12, 0, 12, 0)
        foot.setSpacing(4)
        foot.addWidget(self.btn_new)
        foot.addWidget(self.btn_import)
        foot.addWidget(self.btn_settings)
        sv.addLayout(foot)

        # ---------------- cabecera
        self.combo = QComboBox()
        self.combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.combo.activated.connect(lambda i: self._select(self.combo.itemData(i)))
        self.title = ElidedLabel("")
        self.title.setFont(theme.display_font(21))
        self.btn_check = _button("Buscar ahora", "primary")
        self.btn_check.clicked.connect(self.check_now)
        self.btn_edit = _button("Editar")
        self.btn_edit.clicked.connect(self.edit_watch)
        self.btn_more = QToolButton()
        self.btn_more.setText("⋯")
        self.btn_more.setToolTip("Más acciones")
        self.btn_more.setPopupMode(QToolButton.InstantPopup)
        self.btn_more.setCursor(Qt.PointingHandCursor)
        self.menu = QMenu(self)
        self.btn_more.setMenu(self.menu)
        self.menu.aboutToShow.connect(self._build_menu)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(self.title, 1)
        title_row.addWidget(self.btn_check)
        title_row.addWidget(self.btn_edit)
        title_row.addWidget(self.btn_more)
        self.meta = _label("", "muted", wrap=True)
        self.chips_box = QWidget()
        self.chips = FlowLayout(self.chips_box)

        # panel de búsqueda en curso
        self.run_panel = QFrame(objectName="runpanel")
        self.run_text = _label("", wrap=True)
        self.run_text.setFont(theme.body_font(10, theme.QFont.DemiBold))
        self.run_bar = QProgressBar()
        self.run_bar.setRange(0, 1000)
        self.run_bar.setTextVisible(False)
        self.run_sub = _label("", "muted", wrap=True)
        rp = QVBoxLayout(self.run_panel)
        rp.setContentsMargins(14, 10, 14, 10)
        rp.setSpacing(6)
        rp.addWidget(self.run_text)
        rp.addWidget(self.run_bar)
        rp.addWidget(self.run_sub)

        # pestañas Anuncios / Registro
        self.seg_ads = _button("Anuncios", "seg")
        self.seg_log = _button("Registro", "seg")
        group = QButtonGroup(self)
        for i, b in enumerate((self.seg_ads, self.seg_log)):
            b.setCheckable(True)
            group.addButton(b, i)
        self.seg_ads.setChecked(True)
        group.idClicked.connect(lambda i: (self.stack.setCurrentIndex(0 if i == 0 else 2), self._refresh_content_page()))
        self.show_all = QCheckBox("Ver también descartados y anteriores")
        self.show_all.toggled.connect(lambda _: self.load_listings())
        bar = QHBoxLayout()
        bar.setSpacing(0)
        bar.addWidget(self.seg_ads)
        bar.addWidget(self.seg_log)
        bar.addStretch(1)
        bar.addWidget(self.show_all)

        # contenido: rejilla / estado vacío / registro
        self.model = QStandardItemModel(self)
        self.grid = ListingGrid()
        self.grid.setModel(self.model)
        self.grid.activated.connect(self._open_index)
        self.grid.star_clicked.connect(self._toggle_favorite)
        self.grid.google_clicked.connect(self._search_new_price)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._grid_menu)
        self.empty = _label("", "muted", wrap=True)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setFont(theme.body_font(10.5))
        self.empty.setContentsMargins(24, 24, 24, 24)
        self.log_view = QPlainTextEdit(objectName="log")
        self.log_view.setReadOnly(True)
        self.stack = QStackedWidget()
        for w in (self.grid, self.empty, self.log_view):
            self.stack.addWidget(w)

        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(22, 16, 22, 0)
        cv.setSpacing(10)
        cv.addWidget(self.combo)
        cv.addLayout(title_row)
        cv.addWidget(self.meta)
        cv.addWidget(self.chips_box)
        cv.addWidget(self.run_panel)
        cv.addLayout(bar)
        cv.addWidget(self.stack, 1)

        # página sin vigilancias
        self.welcome = QWidget()
        wv = QVBoxLayout(self.welcome)
        wv.addStretch(1)
        wt = _label("Aún no vigilas nada")
        wt.setFont(theme.display_font(22))
        wt.setAlignment(Qt.AlignCenter)
        ws = _label("Crea una vigilancia con las palabras que te interesan y la app te avisará cuando "
                    "salga algo nuevo en Marketplace.", "muted", wrap=True)
        ws.setAlignment(Qt.AlignCenter)
        ws.setMaximumWidth(460)
        wb = _button("Crear vigilancia", "primary")
        wb.clicked.connect(self.new_watch)
        wv.addWidget(wt)
        wv.addWidget(ws, 0, Qt.AlignHCenter)
        wv.addSpacing(8)
        wv.addWidget(wb, 0, Qt.AlignHCenter)
        wi = _button("Importar desde un archivo", "flat")
        wi.clicked.connect(self.import_watches)
        wv.addWidget(wi, 0, Qt.AlignHCenter)
        wv.addStretch(2)

        self.pages = QStackedWidget()
        self.pages.addWidget(content)
        self.pages.addWidget(self.welcome)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.pages)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, False)
        self.splitter.setHandleWidth(1)
        self.splitter.setSizes([250, 850])
        self.setCentralWidget(self.splitter)

        # barra de estado
        self.status_lbl = QLabel("")
        self.status_bar = QProgressBar()
        self.status_bar.setRange(0, 1000)
        self.status_bar.setTextVisible(False)
        self.status_bar.setFixedWidth(120)
        self.resume_btn = _button("Reanudar búsquedas")
        self.resume_btn.clicked.connect(self._resume)
        self.statusBar().addWidget(self.status_lbl, 1)
        self.statusBar().addPermanentWidget(self.status_bar)
        self.statusBar().addPermanentWidget(self.resume_btn)

        # atajos
        for seq, fn in (("Ctrl+N", self.new_watch), ("F5", self.check_now), ("Ctrl+,", self.open_settings)):
            act = QAction(self, triggered=fn)
            act.setShortcut(QKeySequence(seq))
            self.addAction(act)

        scheduler.progress.connect(self._append_log)
        scheduler.watch_updated.connect(self._on_watch_updated)
        scheduler.state_changed.connect(self._on_run_state)

        self.clock = QTimer(self, interval=30_000, timeout=self.refresh)
        self.clock.start()
        self.ticker = QTimer(self, interval=1000, timeout=self._update_run_panel)  # cuenta atrás de las pausas

        self._restore_geometry()
        self.refresh()
        self.load_listings()
        self._load_log()
        self._apply_breakpoints()

    # ================================================================ tamaño y posición
    def _restore_geometry(self) -> None:
        geo = self.settings.value("geometry")
        if geo is None or not self.restoreGeometry(geo):
            screen = QGuiApplication.primaryScreen().availableGeometry()
            self.resize(min(1180, int(screen.width() * 0.8)), min(800, int(screen.height() * 0.85)))
        split = self.settings.value("splitter")
        if split is not None:
            self.splitter.restoreState(split)

    def _save_geometry(self) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter", self.splitter.saveState())

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._apply_breakpoints()

    def _apply_breakpoints(self) -> None:
        w = self.width()
        narrow, compact = w < NARROW, w < COMPACT
        self.sidebar.setVisible(not narrow)
        self.combo.setVisible(narrow and bool(self._watch_ids))
        self.btn_edit.setVisible(not compact and self._selected not in (None, FAV_ID))
        self.btn_check.setText("Buscar" if compact else "Buscar ahora")
        margin = 12 if compact else 22
        self.pages.widget(0).layout().setContentsMargins(margin, 12 if compact else 16, margin, 0)
        self.show_all.setText("Ver todo" if compact else "Ver también descartados y anteriores")

    # ================================================================ datos
    def refresh(self) -> None:
        """Actualiza barra lateral, cabecera y estado (sin recargar las fichas)."""
        watches = self.db.list_watches()
        counts = self.db.unseen_counts()
        st = self.scheduler.state
        rows = [(FAV_ID, {"name": "Favoritos", "sub": self._fav_sub(), "badge": 0, "state": "fav", "divider": True})]
        for w in watches:
            if st.active and st.watch_id == w.id:
                state, sub = "running", "Buscando ahora…"
            elif st.active and w.id in st.queue:
                state, sub = ("active" if w.enabled else "paused"), "En cola"
            elif not w.enabled:
                state, sub = "paused", "Pausada"
            elif w.last_error:
                state, sub = "error", "Último intento falló"
            else:
                state = "active"
                sub = f"Cada {fmt_hours(w.interval_hours)}, próxima {fmt_until(w.next_check_at)}"
            rows.append((w.id, {"name": w.name, "sub": sub, "badge": counts.get(w.id, 0), "state": state,
                                "fraction": st.fraction if state == "running" else 0}))

        ids = [r[0] for r in rows]
        self.watch_list.blockSignals(True)
        if ids != [self.watch_list.item(i).data(Qt.UserRole) for i in range(self.watch_list.count())]:
            self.watch_list.clear()
            for wid, data in rows:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, wid)
                self.watch_list.addItem(item)
        for i, (_, data) in enumerate(rows):
            self.watch_list.item(i).setData(WATCH_ROLE, data)
        self.watch_list.blockSignals(False)

        self.combo.blockSignals(True)
        self.combo.clear()
        for wid, data in rows:
            badge = f"  ({data['badge']})" if data["badge"] else ""
            self.combo.addItem(("★ " if wid == FAV_ID else "") + data["name"] + badge, wid)
        self.combo.blockSignals(False)

        self._watch_ids = [w.id for w in watches]
        if self._selected not in ids or self._selected is None:
            self._selected = watches[0].id if watches else FAV_ID
        self.pages.setCurrentIndex(0 if watches or self.db.favorites_count() else 1)
        self._sync_selection()
        self._update_header()
        self._update_run_panel()
        self._update_status()
        self._refresh_content_page()
        self._apply_breakpoints()

    def _fav_sub(self) -> str:
        n = self.db.favorites_count()
        return "Ninguno guardado" if n == 0 else f"{n} guardado{'s' if n != 1 else ''}"

    def _sync_selection(self) -> None:
        for i in range(self.watch_list.count()):
            if self.watch_list.item(i).data(Qt.UserRole) == self._selected:
                self.watch_list.blockSignals(True)
                self.watch_list.setCurrentRow(i)
                self.watch_list.blockSignals(False)
        idx = self.combo.findData(self._selected)
        if idx >= 0:
            self.combo.setCurrentIndex(idx)

    def _select(self, wid: int | None) -> None:
        if wid is None or wid == self._selected:
            return
        self._selected = wid
        self._sync_selection()
        self._update_header()
        self._update_run_panel()
        self.load_listings(keep_scroll=False)
        self._apply_breakpoints()
        if wid != FAV_ID:
            QTimer.singleShot(4000, lambda: self._mark_seen(wid))

    def _on_list_row(self, row: int) -> None:
        item = self.watch_list.item(row)
        if item:
            self._select(item.data(Qt.UserRole))

    def load_listings(self, keep_scroll: bool = True) -> None:
        scroll = self.grid.verticalScrollBar().value() if keep_scroll else 0
        if self._selected == FAV_ID:
            items = self.db.list_favorites()
        elif self._selected is not None:
            items = self.db.listings_for(self._selected, self.show_all.isChecked())
        else:
            items = []
        self.model.clear()
        for it in items:
            row = QStandardItem()
            row.setData(it, LISTING_ROLE)
            row.setEditable(False)
            self.model.appendRow(row)
        self.grid.relayout()
        QTimer.singleShot(0, lambda: self.grid.verticalScrollBar().setValue(scroll))
        self._refresh_content_page()
        self._fetch_missing_thumbs(items)

    def _refresh_content_page(self) -> None:
        if self.seg_log.isChecked():
            self.stack.setCurrentIndex(2)
            return
        msg = self._empty_message() if self.model.rowCount() == 0 else ""
        self.empty.setText(msg)
        self.stack.setCurrentIndex(1 if msg else 0)

    def _empty_message(self) -> str:
        if self._selected == FAV_ID:
            return ("Aún no tienes favoritos.\nPulsa la estrella de un anuncio para guardarlo aquí. "
                    "Se conservan aunque borres la vigilancia.")
        w = self.db.get_watch(self._selected) if self._selected else None
        if not w:
            return ""
        running = self.scheduler.current_id == w.id
        if w.last_check is None:
            if running:
                return ("Primera comprobación en marcha.\nLa primera vez solo se guarda lo que ya está publicado, "
                        "sin avisar. Desde la siguiente, aquí aparecerán los anuncios nuevos.")
            return ("Esta vigilancia aún no se ha comprobado.\nEmpezará en cuanto le toque, "
                    "o pulsa «Buscar ahora».")
        if running:
            return "Comprobando ahora.\nLos anuncios nuevos aparecerán aquí al terminar."
        if self.show_all.isChecked():
            return "No hay anuncios guardados para esta vigilancia."
        return (f"Nada nuevo por ahora. Próxima comprobación {fmt_until(w.next_check_at)}.\n"
                "Para ver lo que ya estaba publicado, activa «Ver también descartados y anteriores».")

    def _update_header(self) -> None:
        self.chips.clear()
        is_fav = self._selected == FAV_ID
        w = None if is_fav else (self.db.get_watch(self._selected) if self._selected else None)
        self.show_all.setVisible(not is_fav)
        self.btn_check.setVisible(not is_fav)
        if is_fav:
            self.title.setText("Favoritos")
            self.meta.setText("Los anuncios que has guardado, de todas tus vigilancias.")
            self.chips_box.hide()
            return
        if not w:
            self.title.setText("")
            self.meta.setText("")
            self.chips_box.hide()
            return
        self.title.setText(w.name + ("" if w.enabled else " (pausada)"))
        price = ""
        if w.min_price and w.max_price:
            price = f" entre {w.min_price:,} y {w.max_price:,} €".replace(",", ".")
        elif w.max_price:
            price = f" hasta {w.max_price:,} €".replace(",", ".")
        elif w.min_price:
            price = f" desde {w.min_price:,} €".replace(",", ".")
        last = f"Última comprobación {fmt_when(w.last_check)}" if w.last_check else "Sin comprobar todavía"
        nxt = "" if not w.enabled else f", próxima {fmt_until(w.next_check_at)}"
        err = f"\nÚltimo intento falló: {w.last_error}" if w.last_error else ""
        self.meta.setText(f"Busca en {w.location}, {w.radius_km} km{price}, cada {fmt_hours(w.interval_hours)}. "
                          f"{last}{nxt}.{err}")
        for kw in w.keywords:
            self.chips.addWidget(_label(kw, "chip"))
        if w.excludes:
            shown = ", ".join(w.excludes[:3])
            more = f" y {len(w.excludes) - 3} más" if len(w.excludes) > 3 else ""
            ex = _label(f"sin {shown}{more}", "chip-muted")
            ex.setToolTip("Descarta si contiene: " + ", ".join(w.excludes))
            self.chips.addWidget(ex)
        self.chips_box.show()
        busy = self.scheduler.is_running()
        self.btn_check.setEnabled(not busy)
        self.btn_check.setToolTip("Espera a que termine la búsqueda en curso" if busy else "Comprobar ahora (F5)")

    # ================================================================ progreso
    def _on_run_state(self) -> None:
        st = self.scheduler.state
        if st.active and not self.ticker.isActive():
            self.ticker.start()
        elif not st.active:
            self.ticker.stop()
        self.refresh()

    def _update_run_panel(self) -> None:
        st = self.scheduler.state
        show = st.active and self._selected not in (None, FAV_ID) and \
            (st.watch_id == self._selected or self._selected in st.queue)
        self.run_panel.setVisible(show)
        if st.active:
            self.status_bar.setVisible(True)
            self.status_bar.setValue(int(st.fraction * 1000))
            w = self.db.get_watch(st.watch_id) if st.watch_id else None
            name = w.name if w else ""
            of = f" ({st.position} de {st.total})" if st.total > 1 else ""
            self.status_lbl.setText(f"Comprobando «{name}»{of}: {st.text}")
        if not show:
            return
        if self._selected in st.queue:
            cur = self.db.get_watch(st.watch_id)
            self.run_text.setText("En cola")
            self.run_bar.setValue(0)
            self.run_sub.setText(f"Empezará cuando termine «{cur.name if cur else ''}».")
            return
        self.run_text.setText(st.text or "Preparando…")
        self.run_bar.setValue(int(st.fraction * 1000))
        left = st.wait_until - time.time()
        sub = []
        if left > 0:
            sub.append(f"Pausa de seguridad para no parecer un robot: sigue en {int(left) + 1} s.")
        if st.queue:
            names = [w.name for w in (self.db.get_watch(i) for i in st.queue) if w]
            sub.append("Después: " + ", ".join(names) + ".")
        self.run_sub.setText(" ".join(sub))
        self.run_sub.setVisible(bool(sub))

    def _update_status(self) -> None:
        paused = self.scheduler.paused_until()
        self.resume_btn.setVisible(paused > time.time())
        st = self.scheduler.state
        if st.active:
            return  # lo pone _update_run_panel
        self.status_bar.setVisible(False)
        if paused > time.time():
            self.status_lbl.setText(f"Búsquedas en pausa por precaución hasta {fmt_when(paused)}.")
            return
        upcoming = [w.next_check_at for w in self.db.list_watches() if w.enabled]
        if not upcoming:
            self.status_lbl.setText("No hay vigilancias activas.")
        else:
            nxt = min((u or 0) for u in upcoming)
            self.status_lbl.setText(f"En espera. Próxima comprobación {fmt_until(nxt or None)}.")

    def _on_watch_updated(self, wid: int) -> None:
        self.refresh()
        if wid == self._selected:
            self.load_listings()

    def _append_log(self, msg: str) -> None:
        self.log_view.appendPlainText(f"{fmt_when(time.time())}  {msg}")

    def _load_log(self) -> None:
        self.log_view.setPlainText("\n".join(f"{fmt_when(r['ts'])}  {r['msg']}" for r in self.db.recent_logs()))
        self.log_view.verticalScrollBar().setValue(self.log_view.verticalScrollBar().maximum())

    # ================================================================ anuncios
    def _open_index(self, index) -> None:
        it = index.data(LISTING_ROLE)
        if it:
            QDesktopServices.openUrl(QUrl(it.url))

    def _search_new_price(self, index) -> None:
        it = index.data(LISTING_ROLE)
        if it:
            QDesktopServices.openUrl(QUrl.fromEncoded(google_url(it.title).encode()))

    def _grid_menu(self, pos) -> None:
        idx = self.grid.indexAt(pos)
        it = idx.data(LISTING_ROLE) if idx.isValid() else None
        if not it:
            return
        m = QMenu(self)
        m.addAction("Abrir en el navegador", lambda: QDesktopServices.openUrl(QUrl(it.url)))
        m.addAction(QIcon(str(paths.GOOGLE_SVG)), "Ver precio nuevo en Google", lambda: self._search_new_price(idx))
        m.addAction("Copiar enlace", lambda: QGuiApplication.clipboard().setText(it.url))
        m.addAction("Quitar de favoritos" if it.favorite else "Añadir a favoritos", lambda: self._toggle_favorite(idx))
        m.exec(self.grid.viewport().mapToGlobal(pos))

    def _toggle_favorite(self, index) -> None:
        it: StoredListing = index.data(LISTING_ROLE)
        if not it:
            return
        if it.favorite:
            self.db.remove_favorite(it.listing_id)
            it.favorite = False
            if self._selected == FAV_ID:
                self.model.removeRow(index.row())
        else:
            w = self.db.get_watch(it.watch_id)
            self.db.add_favorite(it, w.name if w else None)
            it.favorite = True
            self._fetch_missing_thumbs([it])
        if index.isValid():
            self.model.setData(index, it, LISTING_ROLE)
        self.grid.viewport().update()
        self.refresh()
        self._refresh_content_page()

    def _fetch_missing_thumbs(self, items: list[StoredListing]) -> None:
        """Descarga en segundo plano las fotos que faltan (servidor de imágenes, no páginas de Marketplace)."""
        missing = [it for it in items if not it.thumb_path and it.photo_url and it.listing_id not in self._fetching]
        if not missing:
            return
        self._fetching.update(it.listing_id for it in missing)
        fetcher = ThumbFetcher([(it.listing_id, it.photo_url) for it in missing], notifier.download_thumb, self)
        fetcher.got.connect(self._on_thumb)
        fetcher.finished.connect(lambda: self._tasks.remove(fetcher))
        self._tasks.append(fetcher)
        fetcher.start()

    def _on_thumb(self, listing_id: str, path: str) -> None:
        self._fetching.discard(listing_id)
        if not path:
            return
        self.db.set_thumb_everywhere(listing_id, path)
        # El modelo puede haberse recargado mientras tanto: se busca la ficha por id.
        for row in range(self.model.rowCount()):
            cur = self.model.item(row).data(LISTING_ROLE)
            if cur and cur.listing_id == listing_id:
                cur.thumb_path = path
                self.grid.update(self.model.index(row, 0))

    def _mark_seen(self, wid: int) -> None:
        if self._selected != wid or not self.isVisible():
            return
        self.db.mark_seen(wid)
        for row in range(self.model.rowCount()):
            it = self.model.item(row).data(LISTING_ROLE)
            if it and not it.seen:
                it.seen = True
        self.grid.viewport().update()
        self.refresh()

    # ================================================================ acciones
    def _build_menu(self) -> None:
        self.menu.clear()
        w = self.db.get_watch(self._selected) if self._selected not in (None, FAV_ID) else None
        if w:
            self.menu.addAction("Buscar ahora", self.check_now).setEnabled(not self.scheduler.is_running())
            self.menu.addAction("Editar", self.edit_watch)
            self.menu.addAction("Pausar" if w.enabled else "Activar", self.toggle_watch)
            self.menu.addAction("Exportar…", lambda: self.export_watches([w]))
            self.menu.addAction("Borrar…", self.delete_watch)
            self.menu.addSeparator()
        self.menu.addAction("Nueva vigilancia", self.new_watch)
        self.menu.addAction("Importar vigilancias…", self.import_watches)
        if self._watch_ids:
            self.menu.addAction("Exportar todas…", lambda: self.export_watches(self.db.list_watches()))
        self.menu.addAction("Ajustes", self.open_settings)

    def new_watch(self) -> None:
        dlg = WatchDialog(self.db, parent=self)
        if dlg.exec():
            self.refresh()
            self._select(dlg.saved_id)
            QMessageBox.information(
                self, "Vigilancia creada",
                "La primera comprobación solo guarda lo que ya hay publicado, sin avisar. "
                "A partir de la siguiente, te avisa de lo nuevo.",
            )

    def edit_watch(self) -> None:
        if self._selected in (None, FAV_ID):
            return
        if WatchDialog(self.db, self.db.get_watch(self._selected), parent=self).exec():
            self.refresh()
            self.load_listings()

    def export_watches(self, watches: list[Watch]) -> None:
        name = share.file_name(watches[0].name if len(watches) == 1 else "Mis vigilancias")
        path, _ = QFileDialog.getSaveFileName(self, "Exportar", str(Path.home() / "Downloads" / name),
                                              "Vigilancias (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(share.dump_watches(watches), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "Exportar", f"No se pudo guardar el archivo: {e}")
            return
        QMessageBox.information(
            self, "Exportar",
            f"Guardado en {path}\n\nIncluye la zona de búsqueda, pero no tu Telegram ni tus anuncios.",
        )

    def import_watches(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importar vigilancias", str(Path.home() / "Downloads"),
                                              "Vigilancias (*.json)")
        if not path:
            return
        try:
            watches = share.load_watches(Path(path).read_text(encoding="utf-8-sig"))
        except UnicodeDecodeError:
            QMessageBox.warning(self, "Importar vigilancias", "El archivo no es un JSON válido.")
            return
        except (OSError, share.ShareError) as e:
            QMessageBox.warning(self, "Importar vigilancias", str(e))
            return
        own_zone = self._ask_import_zone(watches)
        if own_zone is None:
            return
        taken = {w.name for w in self.db.list_watches()}
        for w in watches:
            if own_zone:
                w.location = self.db.get_setting("location", "")
                w.radius_km = int(self.db.get_setting("radius_km", "60"))
            w.name = share.unique_name(w.name, taken)
            taken.add(w.name)
            self.db.save_watch(w)
        self.refresh()
        self._select(watches[0].id)

    def _ask_import_zone(self, watches: list[Watch]) -> bool | None:
        """True = usar mi zona, False = la del archivo, None = cancelar."""
        box = QMessageBox(QMessageBox.Question, "Importar vigilancias",
                          "Se van a añadir: " + ", ".join(f"«{w.name}»" for w in watches) + ".", parent=self)
        box.setTextFormat(Qt.PlainText)
        info = "La primera comprobación solo guarda lo que ya hay publicado, sin avisar."
        mine = self.db.get_setting("location", "")
        own = None
        if mine and any(w.location != mine for w in watches):
            zones = ", ".join(dict.fromkeys(w.location for w in watches))
            info = f"El archivo busca en {zones} y tu zona es {mine}. ¿Dónde quieres buscar?\n\n{info}"
            own = box.addButton("Usar mi zona", QMessageBox.AcceptRole)
            keep = box.addButton("Usar la del archivo", QMessageBox.AcceptRole)
        else:
            keep = box.addButton("Importar", QMessageBox.AcceptRole)
        box.setInformativeText(info)
        cancel = box.addButton("Cancelar", QMessageBox.RejectRole)
        box.setDefaultButton(own or keep)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is keep:
            return False
        return True if own is not None and clicked is own else None

    def delete_watch(self) -> None:
        w = self.db.get_watch(self._selected) if self._selected not in (None, FAV_ID) else None
        if not w:
            return
        r = QMessageBox.question(self, "Borrar vigilancia",
                                 f"¿Borrar «{w.name}» y sus anuncios guardados? Tus favoritos se conservan.")
        if r == QMessageBox.Yes:
            self.db.delete_watch(w.id)
            self._selected = None
            self.refresh()
            self.load_listings(keep_scroll=False)

    def toggle_watch(self) -> None:
        w = self.db.get_watch(self._selected) if self._selected not in (None, FAV_ID) else None
        if w:
            self.db.set_enabled(w.id, not w.enabled)
            self.refresh()

    def check_now(self) -> None:
        w = self.db.get_watch(self._selected) if self._selected not in (None, FAV_ID) else None
        if not w or self.scheduler.is_running():
            return
        if w.last_check and time.time() - w.last_check < 15 * 60:
            r = QMessageBox.question(
                self, "Buscar ahora",
                "Esta vigilancia se comprobó hace menos de 15 minutos. Buscar muy seguido aumenta el riesgo "
                "de que Facebook te bloquee. ¿Buscar igualmente?",
            )
            if r != QMessageBox.Yes:
                return
        self.scheduler.run_now([w.id])

    def open_settings(self) -> None:
        if SettingsDialog(self.db, self).exec():
            self.refresh()

    def _resume(self) -> None:
        self.scheduler.resume()
        self.refresh()

    # ================================================================ ventana / bandeja
    def show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.refresh()
        self.load_listings()
        self._load_log()
        wid = self._selected
        if wid not in (None, FAV_ID):
            QTimer.singleShot(4000, lambda: self._mark_seen(wid))

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_geometry()
        if self._really_quit:
            event.accept()
            return
        event.ignore()
        self.hide()
        if not self._tray_hint_shown and hasattr(self, "tray"):
            self._tray_hint_shown = True
            self.tray.showMessage(paths.APP_TITLE, "Sigo vigilando desde aquí. Clic derecho en el icono para salir.",
                                  app_icon(), 4000)
