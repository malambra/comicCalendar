import json
import datetime
import os
import pytz
from app.models.events import Event
from app.utils.atomic_files import atomic_write, file_lock

madrid_tz = pytz.timezone("Europe/Madrid")

EVENTS_FILE = os.getenv("EVENTS_FILE", "events.json")


def catalog_lock():
    return file_lock(f"{EVENTS_FILE}.lock")


def load_events_sync():
    """Lee y valida el catálogo en el hilo que realiza la operación."""
    with open(EVENTS_FILE, "r", encoding="utf-8") as file:
        events_data = json.load(file)
        events = []
        for event_data in events_data:
            if "update_date" not in event_data:
                event_data["update_date"] = datetime.datetime(
                    1970, 1, 1, 0, 0, 0, tzinfo=madrid_tz
                ).strftime("%Y-%m-%d %H:%M:%S")
            events.append(Event(**event_data))
        return events


def save_events(events):
    with atomic_write(EVENTS_FILE) as file:
        json.dump(
            [event.model_dump(exclude_none=True) for event in events],
            file,
            ensure_ascii=False,
            indent=4,
        )
