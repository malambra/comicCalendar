import json
import argparse
import os
import sys
from icalendar import Calendar
import datetime
import pytz

# Lista de provincias españolas
provincias = [
    "Álava", "Albacete", "Alicante", "Almería", "Asturias", "Ávila", "Badajoz",
    "Baleares", "Barcelona", "Burgos", "Cáceres", "Cádiz", "Cantabria", "Castellón",
    "Ciudad Real", "Córdoba", "Cuenca", "Gerona", "Granada", "Guadalajara", "Guipúzcoa",
    "Huelva", "Huesca", "Jaén", "La Coruña", "La Rioja", "Las Palmas", "León", "Lérida",
    "Lugo", "Madrid", "Málaga", "Murcia", "Navarra", "Orense", "Palencia", "Pontevedra",
    "Salamanca", "Segovia", "Sevilla", "Soria", "Tarragona", "Santa Cruz de Tenerife",
    "Teruel", "Toledo", "Valencia", "Valladolid", "Vizcaya", "Zamora", "Zaragoza",
]

madrid_tz = pytz.timezone('Europe/Madrid')

def get_province(location):
    for province in provincias:
        if province in location:
            return province
    return "Desconocida"

def convert_to_madrid_tz(dt):
    if dt.utcoffset() is None:
        # Interpretar las horas flotantes de este calendario como horas de Madrid.
        dt = madrid_tz.localize(dt)
    return dt.astimezone(madrid_tz)


def format_event_dates(component):
    start = component.decoded("dtstart", None)
    end = component.decoded("dtend", None)

    if isinstance(start, datetime.datetime):
        if end is not None and not isinstance(end, datetime.datetime):
            raise ValueError("DTEND debe incluir una hora cuando DTSTART la incluye")
        return (
            convert_to_madrid_tz(start).strftime("%Y-%m-%d %H:%M:%S"),
            convert_to_madrid_tz(end or start).strftime("%Y-%m-%d %H:%M:%S"),
        )

    if not isinstance(start, datetime.date):
        raise ValueError("DTSTART no contiene una fecha válida")
    if end is None:
        duration = component.decoded("duration", datetime.timedelta(days=1))
        if not isinstance(duration, datetime.timedelta) or (
            duration.days < 1 or duration.seconds or duration.microseconds
        ):
            raise ValueError("DURATION debe indicar un número positivo de días completos")
        end = start + duration
    if type(end) is not datetime.date or end <= start:
        raise ValueError("DTEND debe ser una fecha posterior a DTSTART")

    last_day = end - datetime.timedelta(days=1)
    return f"{start.isoformat()} 00:00:00", f"{last_day.isoformat()} 23:59:59"


def ics_to_json(ics_file):
    with open(ics_file, "rb") as f:
        gcal = Calendar.from_ical(f.read())

    events = []
    event_id = 1

    for component in gcal.walk():
        if component.name == "VEVENT":
            summary = str(component.get("summary"))

            try:
                start_date, end_date = format_event_dates(component)
            except (ValueError, OverflowError) as error:
                print(f"Se omite {summary!r}: {error}", file=sys.stderr)
                continue

            # Convertir create_dt a la zona horaria de Madrid
            create_dt = component.decoded("created", None) or datetime.datetime.now(pytz.utc)
            create_dt = convert_to_madrid_tz(create_dt)
            create_date = create_dt.strftime("%Y-%m-%d %H:%M:%S")

            location = str(component.get("location"))
            description = str(component.get("description"))

            province = get_province(location)

            community = "Desconocida"
            city = "Desconocida"
            type = "Desconocido"

            event = {
                "id": event_id,
                "summary": summary,
                "start_date": start_date,
                "end_date": end_date,
                "create_date": create_date,
                "province": province,
                "address": location,
                "description": description,
                "community": community,
                "city": city,
                "type": type,
            }
            events.append(event)
            event_id += 1

    return json.dumps(events, indent=4, ensure_ascii=False)

def main():
    parser = argparse.ArgumentParser(description="Convertir un archivo ICS a JSON.")
    parser.add_argument("ics_file", help="El archivo ICS a convertir.")
    args = parser.parse_args()

    json_output = ics_to_json(args.ics_file)

    # Crear el nombre del archivo de salida
    json_file = os.path.splitext(args.ics_file)[0] + '.json'

    # Guardar el JSON en el archivo de salida
    with open(json_file, 'w', encoding='utf-8') as f:
        f.write(json_output)

if __name__ == "__main__":
    main()
