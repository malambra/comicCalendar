import json
import datetime
import pytz
from app.models.events import Event

madrid_tz = pytz.timezone("Europe/Madrid")

EVENTS_FILE = "events.json"


async def load_events():
    return load_events_sync()


def load_events_sync():
    """Lee y valida events.json. Es bloqueante: desde código async usar
    load_events() o ejecutarla en un hilo con asyncio.to_thread()."""
    with open(EVENTS_FILE, "r") as file:
        events_data = json.load(file)
        events = []
        for event_data in events_data:
            if "update_date" not in event_data:
                event_data["update_date"] = datetime.datetime(
                    1970, 1, 1, 0, 0, 0, tzinfo=madrid_tz
                ).strftime("%Y-%m-%d %H:%M:%S")
            events.append(Event(**event_data))
        return events


async def save_events(events):
    with open(EVENTS_FILE, "w") as f:
        json.dump([event.dict() for event in events], f, ensure_ascii=False, indent=4)
