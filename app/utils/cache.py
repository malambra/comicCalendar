"""Caché en memoria de los eventos.

Los eventos se cargan al arrancar la API (ver lifespan en app/main.py) y una
tarea en segundo plano recarga la caché cuando cambia events.json (por ejemplo,
tras una ejecución de auto_update). Así ningún usuario paga el coste de leer y
validar el fichero completo durante su petición.
"""

import asyncio
import logging
import os
import time
from typing import List, Optional

from app.models.events import Event
from app.utils.file_operations import EVENTS_FILE, load_events_sync

logger = logging.getLogger("uvicorn.error")

# Cada cuántos segundos se comprueba si events.json ha cambiado
REFRESH_INTERVAL_SECONDS = int(os.getenv("EVENTS_REFRESH_INTERVAL", "60"))

# Variable global para almacenar los eventos
cached_events: List[Event] = []
# mtime (ns) de events.json correspondiente a los eventos en caché
events_mtime_ns: Optional[int] = None

# Se crea perezosamente para que quede ligado al event loop de uvicorn
_reload_lock: Optional[asyncio.Lock] = None


def _get_reload_lock() -> asyncio.Lock:
    global _reload_lock
    if _reload_lock is None:
        _reload_lock = asyncio.Lock()
    return _reload_lock


def _file_mtime_ns() -> int:
    return os.stat(EVENTS_FILE).st_mtime_ns


async def get_cached_events() -> List[Event]:
    # Normalmente la caché ya está cargada desde el arranque. Esta carga es
    # solo un respaldo (p. ej. si falló la precarga o en tests sin lifespan).
    if not cached_events:
        await reload_cached_events()
    return cached_events


async def reload_cached_events() -> None:
    """Relee events.json en un hilo y sustituye la caché de una vez."""
    global cached_events, events_mtime_ns
    async with _get_reload_lock():
        # El mtime se toma ANTES de leer: si el fichero cambia durante la
        # lectura, el siguiente ciclo de refresco detectará la diferencia.
        mtime_ns = _file_mtime_ns()
        start = time.perf_counter()
        events = await asyncio.to_thread(load_events_sync)
        cached_events = events
        events_mtime_ns = mtime_ns
        logger.info(
            "Caché de eventos cargada: %d eventos en %.2f s",
            len(events),
            time.perf_counter() - start,
        )


async def refresh_events_periodically() -> None:
    """Recarga la caché cuando cambia events.json. Si la lectura falla (fichero
    a medio escribir, JSON inválido...), mantiene la caché anterior y lo
    reintenta en el siguiente ciclo."""
    while True:
        await asyncio.sleep(REFRESH_INTERVAL_SECONDS)
        try:
            if _file_mtime_ns() != events_mtime_ns:
                await reload_cached_events()
        except Exception:
            logger.exception("Error recargando la caché de eventos")
