"""Piezas de la ventana principal: fichas de anuncio en rejilla adaptable, lista de vigilancias,
etiquetas que se recortan con «…» y un layout que reparte etiquetas en varias líneas."""
from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QLayout, QListView, QSizePolicy, QStyle, QStyledItemDelegate

from .. import paths
from ..reference import compare, difference
from . import theme
from .common import fmt_ago

LISTING_ROLE = Qt.UserRole + 1
WATCH_ROLE = Qt.UserRole + 2


# ------------------------------------------------------------------ texto

class ElidedLabel(QLabel):
    """QLabel de una línea que se recorta con «…» al estrechar la ventana."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)
        self._apply()

    def setText(self, text: str) -> None:  # noqa: N802
        self._full = text
        self.setToolTip(text)
        self._apply()

    def text(self) -> str:
        return self._full

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._apply()

    def _apply(self) -> None:
        super().setText(QFontMetrics(self.font()).elidedText(self._full, Qt.ElideRight, max(10, self.width())))


def two_lines(fm: QFontMetrics, text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if fm.horizontalAdvance(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
            if len(lines) == 1:
                rest = " ".join([cur] + words[words.index(w) + 1:]) if w in words else cur
                lines.append(fm.elidedText(rest, Qt.ElideRight, width))
                return lines
    if cur:
        lines.append(fm.elidedText(cur, Qt.ElideRight, width))
    return lines[:2]


# ------------------------------------------------------------------ layout de etiquetas

class FlowLayout(QLayout):
    def __init__(self, parent=None, hspace: int = 6, vspace: int = 6):
        super().__init__(parent)
        self._items = []
        self._h, self._v = hspace, vspace
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do(QRect(0, 0, width, 0), test=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do(rect, test=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def clear(self) -> None:
        while self._items:
            w = self._items.pop().widget()
            if w:
                w.hide()  # que no se vea hasta que Qt lo borre de verdad
                w.deleteLater()

    def _do(self, rect: QRect, test: bool) -> int:
        x, y, line_h = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and line_h:
                x, y, line_h = rect.x(), y + line_h + self._v, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._h
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()


# ------------------------------------------------------------------ fichas de anuncio

PAD = 7           # separación entre fichas (la mitad del hueco)
MIN_CARD = 230    # ancho mínimo de una ficha: decide cuántas columnas caben
TEXT_BLOCK = 102  # alto de la zona de texto


def image_height(card_w: int) -> int:
    return min(int(card_w * 0.62), 280)


def card_height(cell_w: int) -> int:
    return 2 * PAD + image_height(cell_w - 2 * PAD) + TEXT_BLOCK


class ListingDelegate(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cell = QSize(MIN_CARD, card_height(MIN_CARD))
        self._thumbs: dict[tuple, QPixmap] = {}
        self._google = QSvgRenderer(str(paths.GOOGLE_SVG), self)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return self.cell

    @staticmethod
    def star_rect(cell: QRect) -> QRect:
        r = cell.adjusted(PAD, PAD, -PAD, -PAD)
        return QRect(r.right() - 40, r.y() + 8, 32, 32)

    @staticmethod
    def google_rect(cell: QRect) -> QRect:
        """Botón de Google: abajo a la derecha de la foto."""
        r = cell.adjusted(PAD, PAD, -PAD, -PAD)
        return QRect(r.right() - 40, r.y() + image_height(r.width()) - 40, 32, 32)

    def _thumb(self, path: str | None, size: QSize) -> QPixmap | None:
        if not path:
            return None
        key = (path, size.width(), size.height())
        if key not in self._thumbs:
            pm = QPixmap(path)
            if pm.isNull():
                self._thumbs[key] = None
            else:
                pm = pm.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                x, y = (pm.width() - size.width()) // 2, (pm.height() - size.height()) // 2
                self._thumbs[key] = pm.copy(x, y, size.width(), size.height())
            if len(self._thumbs) > 400:
                self._thumbs.pop(next(iter(self._thumbs)))
        return self._thumbs[key]

    def paint(self, p: QPainter, opt, index) -> None:
        it = index.data(LISTING_ROLE)
        if it is None:
            return
        r = opt.rect.adjusted(PAD, PAD, -PAD, -PAD)
        hover = bool(opt.state & QStyle.State_MouseOver)
        selected = bool(opt.state & QStyle.State_Selected)
        fresh = it.status == "new" and not it.seen
        dim = it.status != "new"

        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        card = QPainterPath()
        card.addRoundedRect(QRectF(r), 8, 8)
        bg = theme.RAISED if hover or selected else (theme.NIGHT if dim else theme.PANEL)
        p.fillPath(card, QColor(bg))
        if dim and not (hover or selected):
            p.setPen(QPen(QColor(theme.LINE), 1))
            p.drawPath(card)

        # foto
        img = QRect(r.x(), r.y(), r.width(), image_height(r.width()))
        p.save()
        p.setClipPath(card)
        pm = self._thumb(it.thumb_path, img.size())
        if pm:
            p.drawPixmap(img.topLeft(), pm)
        else:
            p.fillRect(img, QColor(theme.RAISED))
            p.setPen(QColor(theme.LINE))
            p.setFont(theme.display_font(26))
            p.drawText(img, Qt.AlignCenter, (it.title[:1] or "?").upper())
        if dim:
            p.fillRect(img, QColor(19, 32, 43, 150))
        if fresh:
            p.fillRect(QRect(img.x(), img.y(), img.width(), 4), QColor(theme.BEAM))
        p.restore()
        if it.favorite or hover or selected:
            star = QRectF(self.star_rect(opt.rect))
            bubble = QPainterPath()
            bubble.addEllipse(star)
            p.fillPath(bubble, QColor(19, 32, 43, 200))
            sp = star_path(star.center(), 9, 4)
            if it.favorite:
                p.fillPath(sp, QColor(theme.BEAM))
            else:
                p.setPen(QPen(QColor(theme.TEXT), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawPath(sp)
        google = QRectF(self.google_rect(opt.rect))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(google)
        self._google.render(p, google.adjusted(7, 7, -7, -7))
        p.setBrush(Qt.NoBrush)
        if fresh:
            p.setFont(theme.body_font(8.5, theme.QFont.DemiBold))
            label = "Nuevo"
            w = QFontMetrics(p.font()).horizontalAdvance(label) + 16
            pill = QRectF(img.x() + 10, img.y() + 12, w, 20)
            path = QPainterPath()
            path.addRoundedRect(pill, 10, 10)
            p.fillPath(path, QColor(theme.BEAM))
            p.setPen(QColor(theme.BEAM_INK))
            p.drawText(pill, Qt.AlignCenter, label)

        # texto
        x, w = r.x() + 12, r.width() - 24
        y = img.bottom() + 8
        p.setFont(theme.display_font(15))
        p.setPen(QColor(theme.BEAM if fresh else (theme.MUTED if dim else theme.TEXT)))
        fm = QFontMetrics(p.font())
        price = fm.elidedText(it.price or "Sin precio", Qt.ElideRight, w)
        p.drawText(QRect(x, y, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, price)
        # A la derecha del precio, lo que cuesta nuevo; si no cabe entero, solo el porcentaje.
        p.setFont(theme.body_font(9))
        p.setPen(QColor(theme.MUTED))
        small, room = QFontMetrics(p.font()), w - fm.horizontalAdvance(price) - 8
        for text in (compare(it.price_amount, it.new_price), difference(it.price_amount, it.new_price)):
            if text and small.horizontalAdvance(text) <= room:
                p.drawText(QRect(x, y, w, fm.height()), Qt.AlignRight | Qt.AlignVCenter, text)
                break
        y += fm.height() + 2

        p.setFont(theme.body_font(10))
        p.setPen(QColor(theme.MUTED if dim else theme.TEXT))
        fm = QFontMetrics(p.font())
        for line in two_lines(fm, it.title or "", w):
            p.drawText(QRect(x, y, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, line)
            y += fm.height()

        p.setFont(theme.body_font(9))
        fm = QFontMetrics(p.font())
        if it.status == "filtered":
            meta, color = f"Descartado: {it.reason or 'no pasa el filtro'}", theme.BAD
        elif it.status == "baseline":
            meta, color = f"{it.city}, ya estaba publicado" if it.city else "Ya estaba publicado", theme.MUTED
        elif it.origin:
            meta = ", ".join(b for b in (it.city, f"de «{it.origin}»") if b)
            color = theme.MUTED
        else:
            meta = ", ".join(b for b in (it.city, f"publicado {fmt_ago(it.posted_at)}" if it.posted_at else "") if b)
            color = theme.MUTED
        p.setPen(QColor(color))
        p.drawText(QRect(x, r.bottom() - fm.height() - 9, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(meta, Qt.ElideRight, w))

        if selected or opt.state & QStyle.State_HasFocus:
            p.setPen(QPen(QColor(theme.BEAM), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r).adjusted(1, 1, -1, -1), 8, 8)
        p.restore()


def star_path(center, outer: float, inner: float) -> QPainterPath:
    path = QPainterPath()
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rad = outer if i % 2 == 0 else inner
        pt = QPointF(center.x() + rad * math.cos(a), center.y() + rad * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    return path


class ListingGrid(QListView):
    """Rejilla de fichas: cuántas columnas caben se recalcula al cambiar el ancho."""

    star_clicked = Signal(object)    # QModelIndex
    google_clicked = Signal(object)  # QModelIndex

    def mousePressEvent(self, e) -> None:  # noqa: N802
        idx, button = self._button_at(e)
        if button:
            button.emit(idx)
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        # Un doble clic en la estrella o en Google no debe abrir además el anuncio.
        if not self._button_at(e)[1]:
            super().mouseDoubleClickEvent(e)

    def _button_at(self, e):
        """(índice, señal del botón que hay bajo el ratón, o None)."""
        pos = e.position().toPoint()
        idx = self.indexAt(pos)
        if idx.isValid() and e.button() == Qt.LeftButton:
            cell = self.visualRect(idx)
            if self.card_delegate.star_rect(cell).contains(pos):
                return idx, self.star_clicked
            if self.card_delegate.google_rect(cell).contains(pos):
                return idx, self.google_clicked
        return idx, None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setWrapping(True)
        self.setSpacing(0)
        self.setMouseTracking(True)
        self.setSelectionMode(QListView.SingleSelection)
        self.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(28)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.card_delegate = ListingDelegate(self)
        self.setItemDelegate(self.card_delegate)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.relayout()

    def relayout(self) -> None:
        avail = max(1, self.viewport().width() - 1)
        cols = max(1, avail // MIN_CARD)
        cell_w = avail // cols
        size = QSize(cell_w, card_height(cell_w))
        if size != self.gridSize():
            self.card_delegate.cell = size
            self.setGridSize(size)

    def columns(self) -> int:
        return max(1, self.viewport().width() // max(1, self.gridSize().width()))


# ------------------------------------------------------------------ lista de vigilancias

class WatchDelegate(QStyledItemDelegate):
    ROW_H = 62

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(option.rect.width(), self.ROW_H)

    def paint(self, p: QPainter, opt, index) -> None:
        d = index.data(WATCH_ROLE)
        if not d:
            return
        r = opt.rect
        selected = bool(opt.state & QStyle.State_Selected)
        hover = bool(opt.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if selected or hover:
            p.fillRect(r, QColor(theme.RAISED if selected else "#1E2F3F"))
        if selected:
            p.fillRect(QRect(r.x(), r.y(), 3, r.height()), QColor(theme.BEAM))

        # estado
        dot = QRectF(r.x() + 16, r.y() + 17, 8, 8)
        state = d["state"]
        if d.get("divider"):
            p.fillRect(QRect(r.x() + 14, r.bottom(), r.width() - 28, 1), QColor(theme.LINE))
        if state == "fav":
            p.fillPath(star_path(dot.center(), 7, 3), QColor(theme.BEAM))
        elif state == "paused":
            p.setPen(QPen(QColor(theme.MUTED), 1.5))
            p.setBrush(Qt.NoBrush)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor({"error": theme.BAD, "running": theme.BEAM}.get(state, theme.OK)))
        p.drawEllipse(dot)

        right = r.right() - 14
        if d["badge"]:
            p.setFont(theme.body_font(8.5, theme.QFont.Bold))
            txt = str(d["badge"])
            w = max(22, QFontMetrics(p.font()).horizontalAdvance(txt) + 14)
            pill = QRectF(right - w, r.y() + 11, w, 20)
            path = QPainterPath()
            path.addRoundedRect(pill, 10, 10)
            p.fillPath(path, QColor(theme.BEAM))
            p.setPen(QColor(theme.BEAM_INK))
            p.drawText(pill, Qt.AlignCenter, txt)
            right = int(pill.left()) - 8

        x = r.x() + 34
        p.setFont(theme.display_font(11.5, theme.QFont.DemiBold if d["badge"] else theme.QFont.Medium))
        p.setPen(QColor(theme.MUTED if state == "paused" else theme.TEXT))
        fm = QFontMetrics(p.font())
        p.drawText(QRect(x, r.y() + 10, right - x, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(d["name"], Qt.ElideRight, right - x))
        p.setFont(theme.body_font(9))
        p.setPen(QColor(theme.BEAM if state == "running" else theme.MUTED))
        fm2 = QFontMetrics(p.font())
        p.drawText(QRect(x, r.y() + 12 + fm.height(), r.right() - 14 - x, fm2.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm2.elidedText(d["sub"], Qt.ElideRight, r.right() - 14 - x))

        if state == "running":
            track = QRect(x, r.bottom() - 6, r.right() - 14 - x, 3)
            p.fillRect(track, QColor(theme.LINE))
            p.fillRect(QRect(track.x(), track.y(), int(track.width() * d.get("fraction", 0)), 3), QColor(theme.BEAM))
        p.restore()
