"""Decide cuándo comprobar cada vigilancia y lanza las comprobaciones en segundo plano (una a la vez)."""
from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field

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


@dataclass
class RunState:
    """Lo que está pasando ahora mismo, para enseñarlo en la ventana."""
    active: bool = False
    watch_id: int | None = None
    fraction: float = 0.0
    text: str = ""
    wait_until: float = 0.0          # >0 mientras hay una pausa de seguridad
    queue: list[int] = field(default_factory=list)   # vigilancias que esperan turno
    position: int = 0                # 1-based dentro de esta ronda
    total: int = 0


class CheckWorker(QThread):
    progress = Signal(str)                 # mensajes para el registro
    watch_done = Signal(int)
    step = Signal(int, float, str)         # (vigilancia, fracción 0-1, texto)
    waiting = Signal(float)                # segundos de pausa (0 = fin de la pausa)

    def __init__(self, db: Database, watch_ids: list[int], parent=None):
        super().__init__(parent)
        self.db = db
        self.watch_ids = watch_ids
        self._stop = threading.Event()
        self._current = -1

    def stop(self) -> None:
        self._stop.set()

    def _sleep(self, seconds: float) -> None:
        self.waiting.emit(seconds)
        cancelled = self._stop.wait(seconds)
        self.waiting.emit(0.0)
        if cancelled:
            raise _Cancelled()

    def _log(self, msg: str, level: str = "info") -> None:
        self.db.add_log(level, msg)
        self.progress.emit(msg)

    def _step(self, text: str, fraction: float) -> None:
        self.step.emit(self._current, fraction, text)

    def run(self) -> None:
        try:
            self.step.emit(self.watch_ids[0], 0.0, "Abriendo el navegador…")
            with Browser(paths.profile_dir()) as browser:
                for i, wid in enumerate(self.watch_ids):
                    if i:
                        self.step.emit(wid, 0.0, "En espera para empezar")
                        self._current = wid
                        self._sleep(random.uniform(*BETWEEN_WATCHES))
                    watch = self.db.get_watch(wid)
                    if not watch or not watch.keywords:
                        continue
                    self._current = wid
                    self._log(f"Comprobando «{watch.name}»…")
                    try:
                        res = run_watch(self.db, browser, watch, self._sleep, self._log, self._step)
                        if res.matches:
                            self._step("Avisando…", 1.0)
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


class Scheduler(QObject):
    progress = Signal(str)
    watch_updated = Signal(int)
    running_changed = Signal(bool)
    state_changed = Signal()

    def __init__(self, db: Database, start_delay_ms: int = 60_000, parent=None):
        super().__init__(parent)
        self.db = db
        self.worker: CheckWorker | None = None
        self.state = RunState()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(TICK_MS)
        QTimer.singleShot(start_delay_ms, self.tick)

    @property
    def current_id(self) -> int | None:
        return self.state.watch_id if self.state.active else None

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
        self.state = RunState(active=True, watch_id=ids[0], queue=list(ids[1:]), position=1, total=len(ids),
                              text="Preparando…")
        self.worker = CheckWorker(self.db, ids)
        self.worker.progress.connect(self.progress)
        self.worker.watch_done.connect(self.watch_updated)
        self.worker.step.connect(self._on_step)
        self.worker.waiting.connect(self._on_waiting)
        self.worker.finished.connect(self._on_finished)
        self.running_changed.emit(True)
        self.state_changed.emit()
        self.worker.start()

    def _on_step(self, wid: int, fraction: float, text: str) -> None:
        s = self.state
        if wid != s.watch_id and wid >= 0:
            s.watch_id = wid
            if wid in s.queue:
                s.queue.remove(wid)
            s.position = s.total - len(s.queue)
        s.fraction, s.text = fraction, text
        self.state_changed.emit()

    def _on_waiting(self, seconds: float) -> None:
        self.state.wait_until = time.time() + seconds if seconds > 0 else 0.0
        self.state_changed.emit()

    def _on_finished(self) -> None:
        self.state = RunState()
        self.running_changed.emit(False)
        self.state_changed.emit()

    def shutdown(self, timeout_ms: int = 8000) -> bool:
        """Para la comprobación en curso. Devuelve False si no terminó a tiempo."""
        self.timer.stop()
        if self.is_running():
            self.worker.stop()
            return self.worker.wait(timeout_ms)
        return True
