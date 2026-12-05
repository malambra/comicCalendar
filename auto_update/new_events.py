import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from icalendar import Calendar

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.utils.atomic_files import atomic_write, file_lock, sync_directory
from auto_update.add_events import get_server_url, send_event
from auto_update.enrich_ia import enrich_event
from auto_update.ics_to_json import event_to_payload


CALENDAR_URL = (
    "https://calendar.google.com/calendar/ical/"
    "8crhqvvts7t9ll97v62adearug%40group.calendar.google.com/public/basic.ics"
)


def download_calendar():
    response = requests.get(CALENDAR_URL, timeout=(5, 60))
    response.raise_for_status()
    return response.content


def calendar_events(snapshot):
    calendar = Calendar.from_ical(snapshot)
    if not isinstance(calendar, Calendar):
        raise ValueError("La descarga no contiene un calendario iCalendar")
    events = {}
    for event in calendar.walk("VEVENT"):
        uid = event.get("uid")
        if not uid:
            raise ValueError("Hay un evento sin UID en el calendario")
        recurrence = event.decoded("recurrence-id", None)
        if isinstance(recurrence, datetime) and recurrence.utcoffset() is not None:
            recurrence = recurrence.astimezone(timezone.utc)
        key = json.dumps(
            [str(uid), recurrence.isoformat() if recurrence is not None else None],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if key in events:
            raise ValueError(
                f"El calendario contiene una clave de evento duplicada: {key}"
            )
        events[key] = event
    return events


def save_pending(path, pending):
    with atomic_write(path) as output:
        json.dump(pending, output, ensure_ascii=False, indent=2)


def process_pending(pending, candidates, pending_file):
    if all("api_id" in event for event in pending.values()):
        return

    server_url = get_server_url()
    with requests.Session() as session:
        for key, event in pending.items():
            if "api_id" in event:
                continue
            if "payload" not in event:
                event["payload"] = enrich_event(event_to_payload(candidates[key]))
                save_pending(pending_file, pending)
            event["api_id"] = send_event(
                {**event["payload"], "source_key": key}, session, server_url
            )
            save_pending(pending_file, pending)
            print(f"Alta confirmada para {key}: {event['api_id']}", flush=True)


def main(directory=Path(__file__).resolve().parent):
    directory = Path(directory)
    applied_file = directory / "basic.ics"
    candidate_file = directory / "pending.ics"
    pending_file = directory / "pending.json"

    with file_lock(directory / ".import.lock", blocking=False):
        if pending_file.exists():
            snapshot = candidate_file.read_bytes()
            candidates = calendar_events(snapshot)
            pending = json.loads(pending_file.read_text(encoding="utf-8"))
        else:
            previous = applied_file.read_bytes() if applied_file.exists() else None
            if candidate_file.exists():
                snapshot = candidate_file.read_bytes()
                candidates = calendar_events(snapshot)
            else:
                snapshot = download_calendar()
                if snapshot == previous:
                    print(
                        "El calendario coincide con la última importación confirmada."
                    )
                    return
                candidates = calendar_events(snapshot)
                with atomic_write(candidate_file, "wb") as output:
                    output.write(snapshot)
            applied = calendar_events(previous) if previous is not None else {}
            pending = {key: {} for key in candidates if key not in applied}
            save_pending(pending_file, pending)

        remaining = sum("api_id" not in event for event in pending.values())
        print(f"Altas pendientes de confirmación: {remaining}", flush=True)
        process_pending(pending, candidates, pending_file)

        with atomic_write(applied_file, "wb") as output:
            output.write(snapshot)
        pending_file.unlink()
        sync_directory(directory)
        candidate_file.unlink()
        sync_directory(directory)


if __name__ == "__main__":
    main()
