from datetime import datetime, timedelta
from typing import Annotated

import pytz
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import WithJsonSchema
from starlette.concurrency import run_in_threadpool

from app.auth.auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    verify_token,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)
from app.models.events import Event, EventMod
from app.models.users import Token, TokenData
from app.utils.cache import logger, reload_cached_events
from app.utils.file_operations import catalog_lock, load_events_sync, save_events
from app.utils.validate_data import validate_province_and_community

router = APIRouter(prefix="/v1")

madrid_tz = pytz.timezone("Europe/Madrid")


@router.post("/token", description="Create new token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/token/validate", description="Validate if the token is still valid.")
async def validate_token(token_data: TokenData = Depends(verify_token)):
    expiration_time = datetime.utcfromtimestamp(token_data.expiration)
    formatted_expiration = expiration_time.strftime("%Y-%m-%d %H:%M:%S")
    return {
        "message": "Token is valid",
        "username": token_data.username,
        "expires_at": formatted_expiration,
    }


async def write_catalog(operation, *args):
    try:
        return await run_in_threadpool(operation, *args)
    except OSError as error:
        logger.exception("Error al guardar el catálogo")
        raise HTTPException(
            status_code=500, detail="Error al guardar el catálogo"
        ) from error


async def refresh_catalog():
    try:
        await reload_cached_events()
    except Exception:
        logger.exception("El catálogo se guardó, pero la caché se recargará más tarde")


def update_catalog_event(event_id, event_update):
    with catalog_lock():
        events = load_events_sync()
        for index, event in enumerate(events):
            if event.id == event_id:
                break
        else:
            raise HTTPException(status_code=404, detail="Event not found")

        changes = event_update.model_dump(
            exclude_none=True, exclude={"create_date", "update_date", "source_key"}
        )
        if "province" in changes and "community" in changes:
            validate_location(event_update)
        changes["update_date"] = datetime.now(madrid_tz).strftime("%Y-%m-%d %H:%M:%S")
        updated = event.model_copy(update=changes)
        events[index] = updated
        save_events(events)
        return updated


@router.put(
    "/events/{event_id}/",
    response_model=Event,
    response_model_exclude_none=True,
    dependencies=[Depends(get_current_user)],
    description=(
        "Edita un evento existente. Envía solo los campos que quieras actualizar. "
        "La API conserva los valores de los campos omitidos y renueva `update_date`. "
        "Requiere un token Bearer."
    ),
    tags=["auth"],
)
async def update_event(event_id: int, event_update: EventMod):
    event = await write_catalog(update_catalog_event, event_id, event_update)
    await refresh_catalog()
    return event


_CREATE_EVENT_SCHEMA = Event.model_json_schema()
_CREATE_EVENT_SCHEMA["title"] = "EventCreate"
for _field in ("id", "create_date", "update_date"):
    del _CREATE_EVENT_SCHEMA["properties"][_field]
    _CREATE_EVENT_SCHEMA["required"].remove(_field)


def validate_location(event):
    if not validate_province_and_community(event.province, event.community):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La provincia no pertenece a la comunidad autónoma proporcionada.",
        )


def insert_catalog_event(event):
    with catalog_lock():
        events = load_events_sync()
        if event.source_key is not None:
            for existing in events:
                if existing.source_key == event.source_key:
                    return existing, False

        validate_location(event)
        new_event_id = max((existing.id for existing in events), default=0) + 1
        now = datetime.now(madrid_tz).strftime("%Y-%m-%d %H:%M:%S")
        event_data = event.model_dump()
        event_data.update(create_date=now, update_date=now)
        created = Event(id=new_event_id, **event_data)
        events.append(created)
        save_events(events)
        return created, True


@router.post(
    "/events/",
    response_model=Event,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_user)],
    description=(
        "Crea un evento con los campos obligatorios del esquema de entrada. "
        "La API asigna `id`, `create_date` y `update_date`. Si se repite una "
        "`source_key`, devuelve el evento existente. Requiere un token Bearer."
    ),
    responses={200: {"model": Event, "description": "La clave de origen ya existe."}},
    tags=["auth"],
)
async def create_event(
    event: Annotated[EventMod, WithJsonSchema(_CREATE_EVENT_SCHEMA, mode="validation")],
    response: Response,
):
    stored, created = await write_catalog(insert_catalog_event, event)
    if created:
        await refresh_catalog()
    else:
        response.status_code = status.HTTP_200_OK
    return stored


def delete_catalog_event(event_id):
    with catalog_lock():
        events = load_events_sync()
        for index, event in enumerate(events):
            if event.id == event_id:
                del events[index]
                save_events(events)
                return
        raise HTTPException(status_code=404, detail="Evento no encontrado")


@router.delete(
    "/events/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_user)],
    description="Delete event by id. Auth is required.",
    tags=["auth"],
)
async def delete_event(event_id: int):
    await write_catalog(delete_catalog_event, event_id)
    await refresh_catalog()
