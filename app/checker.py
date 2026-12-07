"""Una comprobación de una vigilancia: buscar cada palabra, comparar con lo ya visto y filtrar."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable

from . import filters
from .db import Database, Watch
from .scraper import BlockedError

# Ritmo prudente: pausas al azar entre peticiones, y pocas páginas de anuncio por ronda.
KEYWORD_DELAY = (25, 70)
DETAIL_DELAY = (8, 20)
MAX_DETAILS_PER_RUN = 8
SEARCH_SHARE = 0.75  # parte de la barra de progreso que ocupa la fase de búsqueda


@dataclass
class RunResult:
    watch_id: int
    found: int = 0
    baseline: bool = False
    matches: list = field(default_factory=list)
    filtered: int = 0


def _no_progress(text: str, fraction: float) -> None:
    pass


def run_watch(
    db: Database,
    browser,
    watch: Watch,
    sleep: Callable[[float], None],
    log: Callable[[str], None],
    progress: Callable[[str, float], None] = _no_progress,
) -> RunResult:
    result = RunResult(watch_id=watch.id, baseline=watch.last_check is None)
    share = 1.0 if result.baseline else SEARCH_SHARE
    found = {}
    total = len(watch.keywords)
    for i, kw in enumerate(watch.keywords):
        if i:
            sleep(random.uniform(*KEYWORD_DELAY))
        progress(f"Buscando «{kw}» ({i + 1} de {total})", share * i / total)
        items = browser.search(watch.location, kw, watch.min_price, watch.max_price, watch.radius_km)
        log(f"[{watch.name}] palabra {i + 1}/{total} «{kw}»: {len(items)} anuncios")
        progress(f"«{kw}»: {len(items)} anuncios ({i + 1} de {total} búsquedas hechas)", share * (i + 1) / total)
        for it in items:
            found.setdefault(it.id, it)
    result.found = len(found)

    known = db.known_listing_ids(watch.id)
    new = sorted((it for it in found.values() if it.id not in known), key=lambda x: x.posted_at or 0, reverse=True)

    if result.baseline:
        for it in new:
            db.save_listing(watch.id, it, "baseline")
        log(f"[{watch.name}] primera vez: {len(new)} anuncios guardados como ya vistos")
        progress("Terminado", 1.0)
        return result

    # Primero se mira solo el título; si ya se descarta, no hace falta abrir el anuncio.
    title_ok = {
        it.id: filters.evaluate(it.title, "", it.price_amount, watch.excludes, [], watch.min_price, watch.max_price)
        for it in new
    }
    to_open = [it.id for it in new if title_ok[it.id][0]][:MAX_DETAILS_PER_RUN]
    opened = 0
    for it in new:
        ok, reason = title_ok[it.id]
        if it.id in to_open:
            opened += 1
            progress(f"Leyendo anuncio nuevo {opened} de {len(to_open)}",
                     share + (1 - share) * (opened - 1) / len(to_open))
            sleep(random.uniform(*DETAIL_DELAY))
            try:
                it.description = browser.description(it.id)
            except BlockedError:
                raise
            except Exception as e:
                log(f"[{watch.name}] no pude leer la descripción de {it.id}: {e}")
        if ok:
            ok, reason = filters.evaluate(
                it.title, it.description, it.price_amount, watch.excludes, watch.must_include,
                watch.min_price, watch.max_price,
            )
        db.save_listing(watch.id, it, "new" if ok else "filtered", reason)
        if ok:
            result.matches.append(it)
        else:
            result.filtered += 1
    log(f"[{watch.name}] {len(new)} nuevos, {len(result.matches)} pasan el filtro, {result.filtered} descartados")
    progress("Terminado", 1.0)
    return result
