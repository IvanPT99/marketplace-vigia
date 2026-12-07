"""Genera assets/icon.png y assets/icon.ico (lupa sobre etiqueta de precio)."""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QImage, QPainter, QPen

ROOT = Path(__file__).resolve().parent.parent


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256
    p.setBrush(QBrush(QColor("#1877F2")))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 52 * s, 52 * s)
    pen = QPen(QColor("white"), 26 * s, Qt.SolidLine, Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(110 * s, 110 * s), 58 * s, 58 * s)
    p.drawLine(QPointF(154 * s, 154 * s), QPointF(200 * s, 200 * s))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(QColor("#FFD43B")))
    p.drawEllipse(QPointF(110 * s, 110 * s), 22 * s, 22 * s)
    p.end()
    return img


def glyph(points, color: str, width: float, size: int = 32) -> QImage:
    """Trazo simple (marca de verificación o flecha) en un lienzo de 16x16 escalado a `size`."""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 16
    p.setPen(QPen(QColor(color), width * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    pts = [QPointF(x * s, y * s) for x, y in points]
    for a, b in zip(pts, pts[1:]):
        p.drawLine(a, b)
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    draw(256).save(str(assets / "icon.png"))
    draw(256).save(str(assets / "icon.ico"))
    glyph([(3.5, 8.5), (6.5, 11.5), (12.5, 4.5)], "#231703", 2.2).save(str(assets / "check.png"))
    glyph([(4.5, 6.5), (8, 10), (11.5, 6.5)], "#8EA3B6", 1.6).save(str(assets / "chevron-down.png"))
    glyph([(4.5, 9.5), (8, 6), (11.5, 9.5)], "#8EA3B6", 1.6).save(str(assets / "chevron-up.png"))
    print("ok")
