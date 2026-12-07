"""Identidad visual: noche de pizarra y una sola luz ámbar de faro para lo que importa.

Ámbar solo para: anuncios nuevos sin ver, la búsqueda en curso y la acción principal.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette

from .. import paths

CHECK_IMG = (paths.ASSETS_DIR / "check.png").as_posix()
DOWN_IMG = (paths.ASSETS_DIR / "chevron-down.png").as_posix()
UP_IMG = (paths.ASSETS_DIR / "chevron-up.png").as_posix()

NIGHT = "#13202B"     # fondo
PANEL = "#192836"     # barra lateral, campos
RAISED = "#213345"    # hover, botones secundarios
LINE = "#2C4053"      # bordes
TEXT = "#E6EDF3"
MUTED = "#8EA3B6"
BEAM = "#F2B33D"      # faro
BEAM_INK = "#231703"  # texto sobre ámbar
OK = "#59C39C"
BAD = "#E66A5C"

DISPLAY = "Bahnschrift"
BODY = "Segoe UI Variable"


def display_font(pt: float, weight: QFont.Weight = QFont.DemiBold) -> QFont:
    f = QFont(DISPLAY)
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


def body_font(pt: float = 10, weight: QFont.Weight = QFont.Normal) -> QFont:
    f = QFont(BODY)
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


QSS = f"""
* {{ outline: none; }}
QWidget {{ color: {TEXT}; }}
QMainWindow, QDialog, QWizard, QWizardPage {{ background: {NIGHT}; }}
QWidget#sidebar {{ background: {PANEL}; border-right: 1px solid {LINE}; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="brand"] {{ color: {MUTED}; font-family: "{DISPLAY}"; font-size: 11pt; font-weight: 600; }}
QLabel[role="section"] {{ color: {MUTED}; font-family: "{DISPLAY}"; font-size: 10pt; }}
QLabel[role="chip"] {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: 11px; padding: 2px 10px;
}}
QLabel[role="chip-muted"] {{ color: {MUTED}; padding: 2px 4px; }}
QFrame#banner {{ background: rgba(242,179,61,0.08); border: 1px solid rgba(242,179,61,0.35); border-radius: 8px; }}
QFrame#runpanel {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; }}

QPushButton, QToolButton {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 14px; color: {TEXT};
}}
QPushButton:hover, QToolButton:hover {{ border-color: {MUTED}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {BEAM}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {MUTED}; background: {PANEL}; }}
QPushButton[kind="primary"] {{ background: {BEAM}; color: {BEAM_INK}; border-color: {BEAM}; font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: #F6C462; }}
QPushButton[kind="primary"]:focus {{ border: 2px solid {TEXT}; }}
QPushButton[kind="flat"] {{ background: transparent; border-color: transparent; color: {MUTED}; text-align: left; }}
QPushButton[kind="flat"]:hover {{ color: {TEXT}; background: {RAISED}; }}
QPushButton[kind="seg"] {{ background: transparent; border: none; border-bottom: 2px solid transparent;
    border-radius: 0; padding: 6px 4px; margin-right: 14px; color: {MUTED}; }}
QPushButton[kind="seg"]:checked {{ color: {TEXT}; border-bottom-color: {BEAM}; }}
QPushButton[kind="seg"]:focus {{ color: {TEXT}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {PANEL}; border: 1px solid {LINE}; border-radius: 6px; padding: 5px 8px;
    selection-background-color: {BEAM}; selection-color: {BEAM_INK};
}}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {BEAM}; }}
QComboBox QAbstractItemView {{ background: {PANEL}; border: 1px solid {LINE};
    selection-background-color: {RAISED}; selection-color: {TEXT}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {MUTED}; background: {PANEL}; }}
QCheckBox::indicator:checked {{ background: {BEAM}; border-color: {BEAM}; image: url("{CHECK_IMG}"); }}
QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 20px; border: none; background: transparent; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: {RAISED}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{UP_IMG}"); width: 12px; height: 12px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{DOWN_IMG}"); width: 12px; height: 12px; }}
QComboBox {{ padding-right: 26px; }}
QComboBox::drop-down {{ subcontrol-origin: border; subcontrol-position: center right; width: 26px; border: none; }}
QComboBox::down-arrow {{ image: url("{DOWN_IMG}"); width: 14px; height: 14px; }}
QCheckBox:focus {{ color: {BEAM}; }}

QListView, QListWidget {{ background: transparent; border: none; }}
QListWidget#watchlist::item {{ border: none; }}
QPlainTextEdit#log {{ background: {PANEL}; font-family: "Cascadia Mono", "Consolas"; font-size: 9pt; }}

QProgressBar {{ background: {RAISED}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {BEAM}; border-radius: 3px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {MUTED}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QSplitter::handle {{ background: {LINE}; }}
QSplitter::handle:hover {{ background: {BEAM}; }}
QMenu {{ background: {PANEL}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {RAISED}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 8px; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {LINE}; padding: 6px; }}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {LINE}; color: {MUTED}; }}
QStatusBar QLabel {{ color: {MUTED}; padding: 3px 12px; }}
QStatusBar QProgressBar {{ margin-right: 12px; }}
QStatusBar::item {{ border: none; }}
QTabWidget::pane {{ border: 1px solid {LINE}; border-radius: 6px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 7px 14px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom-color: {BEAM}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
"""


def apply(app) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    roles = {
        QPalette.Window: NIGHT, QPalette.WindowText: TEXT, QPalette.Base: PANEL, QPalette.AlternateBase: RAISED,
        QPalette.Text: TEXT, QPalette.Button: RAISED, QPalette.ButtonText: TEXT, QPalette.ToolTipBase: PANEL,
        QPalette.ToolTipText: TEXT, QPalette.Highlight: BEAM, QPalette.HighlightedText: BEAM_INK,
        QPalette.PlaceholderText: MUTED, QPalette.Link: BEAM, QPalette.Mid: LINE, QPalette.Dark: NIGHT,
        QPalette.Light: RAISED, QPalette.Midlight: LINE, QPalette.Shadow: "#0A1218",
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(MUTED))
    app.setPalette(pal)
    app.setFont(body_font(10))
    app.setStyleSheet(QSS)
