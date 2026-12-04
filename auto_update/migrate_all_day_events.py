"""Corrige fechas de día completo contrastando events.json con el calendario original."""

import argparse
from collections import defaultdict
from datetime import date, datetime, time, timedelta
import json
import os
from pathlib import Path
import stat
import tempfile
import unicodedata

from icalendar import Calendar
import pytz


MADRID = pytz.timezone("Europe/Madrid")
ONE_DAY = timedelta(days=1)


def normalize_title(title):
    return " ".join(unicodedata.normalize("NFKC", title).casefold().split())


def legacy_timestamp(value):
    # El importador anterior interpretaba ambos tipos como UTC, incluso con TZID.
    if type(value) is date:
        value = datetime.combine(value, time.min)
    return value.replace(tzinfo=pytz.utc).astimezone(MADRID).isoformat(sep=" ")[:19]


def corrected_dates(component, start, end):
    if type(start) is not date:
        return None
    if end is None:
        duration = component.decoded("duration", ONE_DAY)
        if not isinstance(duration, timedelta) or (
            duration.days < 1 or duration.seconds or duration.microseconds
        ):
            return None
        end = start + duration
    if type(end) is not date or end <= start:
        return None
    last_day = end - ONE_DAY
    return f"{start.isoformat()} 00:00:00", f"{last_day.isoformat()} 23:59:59"


def read_source_dates(paths):
    matches = defaultdict(set)
    for path in paths:
        for component in Calendar.from_ical(path.read_bytes()).walk("VEVENT"):
            title = component.get("summary")
            start = component.decoded("dtstart", None)
            end = component.decoded("dtend", None)
            if not title or not isinstance(start, date):
                continue
            if end is not None and not isinstance(end, date):
                continue
            before = legacy_timestamp(start), legacy_timestamp(end or start)
            key = normalize_title(str(title)), before
            # Una coincidencia con un evento con hora impide la corrección automática.
            matches[key].add(corrected_dates(component, start, end))
    return matches


def looks_like_legacy_midnight(value):
    if len(value) != 19 or value[11:] not in {"01:00:00", "02:00:00"}:
        return False
    try:
        return value == legacy_timestamp(date.fromisoformat(value[:10]))
    except ValueError:
        return False


def migrate_events(events, source_dates):
    changes = pending = 0
    for event in events:
        before = event["start_date"], event["end_date"]
        if not all(looks_like_legacy_midnight(value) for value in before):
            continue
        label = f"{event['id']} {event['summary']}"
        key = normalize_title(event["summary"]), before
        matches = source_dates.get(key, set())
        if len(matches) != 1 or None in matches:
            print(f"Pendiente {label}: {before[0]} → {before[1]}")
            pending += 1
            continue
        (after,) = matches
        print(f"{label}: {before[0]} → {before[1]} | {after[0]} → {after[1]}")
        event["start_date"], event["end_date"] = after
        changes += 1
    return changes, pending


def publish(path, original, events):
    metadata = path.stat()
    staged_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            mode="w",
            encoding="utf-8",
            delete=False,
        ) as staged:
            staged_path = Path(staged.name)
            json.dump(events, staged, ensure_ascii=False, indent=4)
            staged.write("\n")
            staged.flush()
            descriptor = staged.fileno()
            owner = os.fstat(descriptor)
            if (owner.st_uid, owner.st_gid) != (metadata.st_uid, metadata.st_gid):
                os.fchown(descriptor, metadata.st_uid, metadata.st_gid)
            os.fchmod(descriptor, stat.S_IMODE(metadata.st_mode))
            os.fsync(descriptor)

        with tempfile.NamedTemporaryFile(
            dir=path.parent,
            prefix=f"{path.name}.",
            suffix=".bak",
            delete=False,
        ) as backup:
            backup.write(original)
            backup.flush()
            os.fsync(backup.fileno())
        print(f"Copia de seguridad: {backup.name}")

        if path.read_bytes() != original:
            raise RuntimeError(
                "events.json cambió durante la migración. Vuelve a simularla."
            )
        staged_path.replace(path)
    finally:
        if staged_path is not None:
            staged_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Con --apply, ejecuta desde el host y pausa las escrituras mientras se "
            "publica el fichero. Si Docker monta el fichero individualmente, "
            "vuelve a montar los servicios para que lean el fichero sustituido."
        ),
    )
    parser.add_argument(
        "events", type=Path, help="Ruta del events.json que sirve la API"
    )
    parser.add_argument(
        "ics",
        type=Path,
        nargs="+",
        help="Calendario de origen y copias históricas opcionales",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Hace una copia de seguridad y aplica los cambios",
    )
    args = parser.parse_args()

    try:
        path = args.events.resolve(strict=True)
        original = path.read_bytes()
        events = json.loads(original)
        if len({event["id"] for event in events}) != len(events):
            raise ValueError("El fichero contiene IDs duplicados")
        changes, pending = migrate_events(events, read_source_dates(args.ics))
        print(
            f"Correcciones verificadas: {changes}. Pendientes de revisión: {pending}."
        )
        if changes and args.apply:
            publish(path, original, events)
            print(f"Migración aplicada a {path}")
        elif not args.apply:
            print("Simulación: el fichero no se ha modificado.")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
