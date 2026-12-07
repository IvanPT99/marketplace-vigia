"""Decide cuándo comprobar cada vigilancia y lanza las comprobaciones en segundo plano (una a la vez)."""
from __future__ import annotations

import random
import threading
import time

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from . import notifier, paths
from .checker import run_watch
from .db import Database
from .scraper import BlockedError, Browser

TICK_MS = 60_000                 # cada minuto se mira si toca alguna vigilancia
BLOCK_PAUSE_HOURS = 6            # si Facebook se pone pesado, se para todo este tiempo
BETWEEN_WATCHES = (30, 90)       # segundos entre una vigilancia y la siguiente


class _Cancelled(Exception):
    pass


class CheckWorker(QThread):
    progress = Signal(str)
    watch_done = Signal(int)
    current = Signal(int)  # id de la vigilancia en curso, -1 al acabar

    def __init__(self, db: Database, watch_ids: list[int], parent=None):
        super().__init__(parent)
        self.db = db
        self.watch_ids = watch_ids
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _sleep(self, seconds: float) -> None:
        if self._stop.wait(seconds):
            raise _Cancelled()

    def _log(self, msg: str, level: str = "info") -> None:
        self.db.add_log(level, msg)
        self.progress.emit(msg)

    def run(self) -> None:
        try:
            with Browser(paths.profile_dir()) as browser:
                for i, wid in enumerate(self.watch_ids):
                    if i:
                        self._sleep(random.uniform(*BETWEEN_WATCHES))
                    watch = self.db.get_watch(wid)
                    if not watch or not watch.keywords:
                        continue
                    self.current.emit(wid)
                    self._log(f"Comprobando «{watch.name}»…")
                    try:
                        res = run_watch(self.db, browser, watch, self._sleep, self._log)
                        for it in res.matches:
                            thumb = notifier.download_thumb(it.photo_url, it.id)
                            if thumb:
                                self.db.set_thumb(wid, it.id, thumb)
                        notifier.notify_matches(self.db, watch, res.matches, self._log)
                        self.db.mark_checked(wid)
                    except BlockedError as e:
                        until = time.time() + BLOCK_PAUSE_HOURS * 3600
                        self.db.set_setting("paused_until", until)
                        self.db.mark_checked(wid, error=str(e))
                        msg = (f"Facebook ha pedido iniciar sesión o verificar. Pauso las búsquedas "
                               f"{BLOCK_PAUSE_HOURS} h por precaución.")
                        self._log(msg, "warn")
                        notifier.notify_problem(self.db, msg, self._log)
                        self.watch_done.emit(wid)
                        break
                    except _Cancelled:
                        raise
                    except Exception as e:
                        self.db.mark_checked(wid, error=str(e))
                        self._log(f"[{watch.name}] error: {e}", "error")
                    self.watch_done.emit(wid)
        except _Cancelled:
            self._log("Comprobación cancelada.")
        except Exception as e:
            self._log(f"No se pudo abrir el navegador: {e}", "error")
        finally:
            self.current.emit(-1)


class Scheduler(QObject):
    progress = Signal(str)
    watch_updated = Signal(int)
    running_changed = Signal(bool)
    current_changed = Signal(int)

    def __init__(self, db: Database, start_delay_ms: int = 60_000, parent=None):
        super().__init__(parent)
        self.db = db
        self.worker: CheckWorker | None = None
        self.current_id: int | None = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(TICK_MS)
        QTimer.singleShot(start_delay_ms, self.tick)

    def paused_until(self) -> float:
        return float(self.db.get_setting("paused_until") or 0)

    def resume(self) -> None:
        self.db.set_setting("paused_until", 0)

    def is_running(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def tick(self) -> None:
        if self.is_running() or self.paused_until() > time.time():
            return
        now = time.time()
        due = [w.id for w in self.db.list_watches() if w.keywords and w.is_due(now)]
        if due:
            self._start(due)

    def run_now(self, watch_ids: list[int]) -> bool:
        if self.is_running() or not watch_ids:
            return False
        self._start(watch_ids)
        return True

    def _start(self, ids: list[int]) -> None:
        self.worker = CheckWorker(self.db, ids)
        self.worker.progress.connect(self.progress)
        self.worker.watch_done.connect(self.watch_updated)
        self.worker.current.connect(self._set_current)
        self.worker.finished.connect(lambda: self.running_changed.emit(False))
        self.running_changed.emit(True)
        self.worker.start()

    def _set_current(self, wid: int) -> None:
        self.current_id = None if wid < 0 else wid
        self.current_changed.emit(wid)

    def shutdown(self, timeout_ms: int = 8000) -> bool:
        """Para la comprobación en curso. Devuelve False si no terminó a tiempo."""
        self.timer.stop()
        if self.is_running():
            self.worker.stop()
            return self.worker.wait(timeout_ms)
        return True
