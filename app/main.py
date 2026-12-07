"""Punto de entrada: una sola instancia, asistente la primera vez, ventana + icono en la bandeja."""
from __future__ import annotations

import argparse
import os
import sys
import zlib

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import paths
from .db import Database
from .scheduler import Scheduler
from .ui import theme
from .ui.common import app_icon
from .ui.main_window import MainWindow
from .ui.wizard import SetupWizard

# Una sola copia por usuario y carpeta de datos (MV_DATA_DIR permite una copia de pruebas aparte).
SERVER_NAME = f"{paths.APP_NAME}-{os.environ.get('USERNAME', 'user')}" + (
    f"-{zlib.crc32(os.environ['MV_DATA_DIR'].encode()):x}" if os.environ.get("MV_DATA_DIR") else ""
)


def _already_running() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(500):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(500)
        return True
    return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minimized", action="store_true", help="arrancar solo en la bandeja (inicio de Windows)")
    args = parser.parse_args(argv)

    QCoreApplication.setApplicationName(paths.APP_TITLE)
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())
    theme.apply(app)
    translator = QTranslator(app)
    if translator.load(QLocale("es_ES"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)

    if _already_running():
        return 0
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    db = Database(paths.db_path())
    if not db.get_setting("setup_done"):
        if not SetupWizard(db).exec():
            return 0
        args.minimized = False

    scheduler = Scheduler(db, start_delay_ms=60_000 if args.minimized else 8_000)
    win = MainWindow(db, scheduler)

    tray = QSystemTrayIcon(app_icon())
    tray.setToolTip(paths.APP_TITLE)
    menu = QMenu()
    menu.addAction("Abrir", win.show_and_raise)
    menu.addAction("Buscar ahora (las que toquen)", scheduler.tick)
    menu.addSeparator()

    def quit_app():
        win._really_quit = True
        if not scheduler.shutdown():
            os._exit(0)  # el navegador seguía cargando: salida forzada
        tray.hide()
        app.quit()

    menu.addAction("Salir", quit_app)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: win.show_and_raise()
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None
    )
    tray.show()
    win.tray = tray

    def on_new_connection():
        conn = server.nextPendingConnection()
        if conn:
            conn.readyRead.connect(win.show_and_raise)

    server.newConnection.connect(on_new_connection)
    scheduler.progress.connect(lambda msg: tray.setToolTip(f"{paths.APP_TITLE}\n{msg[:100]}"))

    if not args.minimized:
        win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
