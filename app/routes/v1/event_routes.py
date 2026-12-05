import os
import re
from datetime import date, datetime
from email.utils import formatdate

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from unidecode import unidecode

from app.models.events import Event, EventListResponse
from app.utils.cache import get_cached_events  # Importar desde cache.py
from app.utils.file_operations import EVENTS_FILE

router = APIRouter(prefix="/v1")
events_file_path = EVENTS_FILE


def parse_datetime_or_date(value: str) -> datetime:
    """Permite formatos YYYY-MM-DD o YYYY-MM-DD HH:MM:SS"""
    # Start with most complete format
    formatos = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d"]
    for fmt in formatos:
        try:
            dt = datetime.strptime(value, fmt)
            if fmt == "%Y-%m-%d":
                dt = dt.replace(hour=0, minute=0, second=0)
            return dt
        except ValueError:
            continue
    raise HTTPException(
        status_code=400,
        detail="Invalid date format. Use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS.",
    )


@router.get(
    "/events/",
    response_model=EventListResponse,
    response_model_exclude_none=True,
    description="List events sorted by id.",
    tags=["events"],
)
async def read_events(
    limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)
):
    events = await get_cached_events()
    sorted_events = sorted(events, key=lambda event: event.id, reverse=True)
    total_events = len(events)
    modification_time = os.path.getmtime(events_file_path)
    last_updated = datetime.utcfromtimestamp(modification_time).isoformat() + "Z"
    return {
        "total": total_events,
        "last_updated": last_updated,
        "events": sorted_events[offset : offset + limit],
    }


_EXPORT_ETAG_HEADER = {
    "ETag": {
        "description": "Identificador de la versión del catálogo.",
        "schema": {"type": "string"},
    }
}


def open_catalog_snapshot():
    catalog = open(EVENTS_FILE, "rb")
    try:
        return catalog, os.fstat(catalog.fileno())
    except OSError:
        catalog.close()
        raise


def catalog_chunks(catalog):
    while chunk := catalog.read(64 * 1024):
        yield chunk


@router.get(
    "/events/export",
    response_class=StreamingResponse,
    description=(
        "Descarga el catálogo completo como un array JSON de eventos, sin paginación. "
        "Envía el `ETag` de la descarga anterior en `If-None-Match` "
        "para obtener un `304` sin cuerpo si el catálogo sigue igual."
    ),
    responses={
        200: {
            "description": "Catálogo completo de eventos.",
            "content": {
                "application/json": {
                    "schema": {"type": "array", "items": {"type": "object"}}
                }
            },
            "headers": _EXPORT_ETAG_HEADER,
        },
        304: {
            "description": "El catálogo conserva la misma versión. Respuesta sin cuerpo.",
            "headers": _EXPORT_ETAG_HEADER,
        },
    },
    openapi_extra={
        "parameters": [
            {
                "name": "If-None-Match",
                "in": "header",
                "required": False,
                "description": "ETag recibido en una descarga anterior.",
                "schema": {"type": "string"},
            }
        ]
    },
)
async def export_events(request: Request) -> Response:
    catalog, metadata = await run_in_threadpool(open_catalog_snapshot)
    version = f'"{metadata.st_mtime_ns:x}-{metadata.st_size:x}"'
    headers = {
        "Cache-Control": "public, no-cache",
        "ETag": f"W/{version}",
        "Vary": "Accept-Encoding",
    }

    condition = ",".join(request.headers.getlist("if-none-match")).strip()
    tags = re.findall(r'(?:W/)?"[^"]*"', condition)
    if condition == "*" or any(tag.removeprefix("W/") == version for tag in tags):
        catalog.close()
        return Response(status_code=304, headers=headers)

    headers["Content-Length"] = str(metadata.st_size)
    headers["Last-Modified"] = formatdate(metadata.st_mtime, usegmt=True)
    return StreamingResponse(
        catalog_chunks(catalog),
        headers=headers,
        media_type="application/json",
        background=BackgroundTask(catalog.close),
    )


@router.get(
    "/events/{event_id}",
    response_model=Event,
    response_model_exclude_none=True,
    description="Search event by id.",
    tags=["events"],
)
async def read_event(event_id: int):
    events = await get_cached_events()
    event = next((event for event in events if event.id == event_id), None)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


@router.get(
    "/events/search/",
    response_model=EventListResponse,
    response_model_exclude_none=True,
    description=(
        "Devuelve una página de eventos ordenados por fecha de inicio descendente. "
        "Al omitir los filtros, la búsqueda abarca todo el catálogo. "
        "El rango de fechas incluye los eventos que se solapan con él, "
        "incluidos los días de inicio y fin indicados."
    ),
    responses={404: {"description": "La búsqueda no tiene coincidencias."}},
    tags=["events"],
)
async def search_events(
    summary: str = None,
    province: str = None,
    community: str = None,
    city: str = None,
    type: str = None,
    start_date: str = Query(None, description="Format: YYYY-MM-DD"),
    end_date: str = Query(None, description="Format: YYYY-MM-DD"),
    create_date: str = Query(
        None,
        description="Format: YYYY-MM-DD or YYYY-MM-DD HH:MM:SS (defaults to 00:00:00 if time not specified)",
    ),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    events = await get_cached_events()
    filtered_events = events

    # --- Filtrar por fecha de creación ---
    if create_date:
        create_date_dt = parse_datetime_or_date(create_date)
        filtered_events = [
            event
            for event in filtered_events
            if create_date_dt
            <= datetime.fromisoformat(event.create_date.replace("Z", ""))
        ]
    # --- Filtrar por rango de fechas ---
    if start_date or end_date:
        range_start = (
            datetime.fromisoformat(start_date).date() if start_date else date.min
        )
        range_end = datetime.fromisoformat(end_date).date() if end_date else date.max
        filtered_events = [
            event
            for event in filtered_events
            if range_start <= range_end
            and datetime.fromisoformat(event.start_date).date() <= range_end
            and datetime.fromisoformat(event.end_date).date() >= range_start
        ]

    # --- Filtrar por otros campos ---
    if summary:
        normalized_summary = unidecode(summary).lower()
        filtered_events = [
            event
            for event in filtered_events
            if normalized_summary in unidecode(event.summary).lower()
        ]
    if province:
        normalized_province = unidecode(province).lower()
        filtered_events = [
            event
            for event in filtered_events
            if normalized_province in unidecode(event.province).lower()
        ]
    if community:
        normalized_community = unidecode(community).lower()
        filtered_events = [
            event
            for event in filtered_events
            if normalized_community in unidecode(event.community).lower()
        ]
    if city:
        normalized_city = unidecode(city).lower()
        filtered_events = [
            event
            for event in filtered_events
            if normalized_city in unidecode(event.city).lower()
        ]
    if type:
        filtered_events = [
            event for event in filtered_events if type.lower() in event.type.lower()
        ]
    if not filtered_events:
        raise HTTPException(
            status_code=404, detail="No events found for the given criteria"
        )

    sorted_events = sorted(
        filtered_events, key=lambda event: event.start_date, reverse=True
    )
    total_events = len(filtered_events)
    modification_time = os.path.getmtime(events_file_path)
    last_updated = datetime.utcfromtimestamp(modification_time).isoformat() + "Z"
    return {
        "total": total_events,
        "last_updated": last_updated,
        "events": sorted_events[offset : offset + limit],
    }
