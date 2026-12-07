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


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    (ROOT / "assets").mkdir(exist_ok=True)
    draw(256).save(str(ROOT / "assets" / "icon.png"))
    draw(256).save(str(ROOT / "assets" / "icon.ico"))
    print("ok")
