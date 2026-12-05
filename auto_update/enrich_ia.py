import argparse
import json
import os
import sys
import time
from pathlib import Path

import openai
from dotenv import load_dotenv

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.utils.atomic_files import atomic_write
from app.utils.validate_data import provinces, validate_province_and_community


def request_json(messages, **options):
    if not openai.api_key:
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        openai.api_key = os.getenv("OPENAI_API_KEY")

    for attempt in range(5):
        try:
            response = openai.ChatCompletion.create(
                model="gpt-6-luna",
                messages=messages,
                response_format={"type": "json_object"},
                reasoning_effort="none",
                request_timeout=30,
                **options,
            )
        except openai.error.RateLimitError as error:
            if error.code == "insufficient_quota" or attempt == 4:
                raise
            delay = 2**attempt
            print(
                f"Límite temporal al enriquecer. Reintento en {delay} segundos.",
                flush=True,
            )
            time.sleep(delay)
        else:
            result = json.loads(response["choices"][0]["message"]["content"])
            if not isinstance(result, dict):
                raise ValueError("El enriquecimiento debe devolver un objeto JSON")
            return result


def get_type(description):
    messages = [
        {
            "role": "system",
            "content": (
                "Eres un asistente experto en eventos relacionados con el mundo del cómic. "
                "Tu tarea es analizar descripciones de eventos y clasificarlos con precisión "
                "en una de las siguientes categorías, devolviendo el resultado en formato JSON "
                "con un solo campo 'type'."
            ),
        },
        {
            "role": "user",
            "content": (
                "Clasifica el siguiente evento de cómic en una de estas categorías:\n\n"
                "1. **Convención**: Grandes eventos o salones dedicados al cómic, manga o cultura pop "
                "(por ejemplo: Salón del Cómic, Comic-Con, Japan Weekend).\n"
                "2. **Feria**: Eventos de venta o intercambio de cómics, fanzines o merchandising, "
                "normalmente con puestos o stands comerciales.\n"
                "3. **Firma**: Sesión de firmas o encuentro con autores/as donde firman ejemplares de sus obras.\n"
                "4. **Presentación**: Acto formal en el que se presenta una obra, cómic o libro, generalmente con los autores presentes.\n"
                "5. **Taller**: Actividad formativa o práctica (por ejemplo, dibujo, guion, ilustración, creación de cómics, etc.).\n"
                "6. **Exposición**: Muestra artística o exhibición de obras relacionadas con el cómic (originales, ilustraciones, etc.).\n"
                "7. **Club de lectura**: Actividad donde un grupo de personas, con o sin moderación, se reúne para leer y/o discutir cómics.\n"
                "8. **Otros**: Cualquier evento que no encaje claramente en las categorías anteriores.\n\n"
                "Devuelve únicamente un JSON con el formato:\n"
                '{ "type": "<categoría>" }\n\n'
                "Descripción del evento:\n"
                f"{description}"
            ),
        },
    ]

    result = request_json(messages, max_completion_tokens=60, temperature=0.2)
    event_type = result.get("type")
    if not isinstance(event_type, str) or not event_type.strip():
        raise ValueError("El enriquecimiento no devolvió un tipo de evento válido")
    return event_type


def get_location_info(address):
    # Convertir la lista de provincias y comunidades a un formato JSON
    provinces_json = json.dumps(provinces, ensure_ascii=False)

    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {
            "role": "user",
            "content": f"Determina la provincia, comunidad y ciudad del siguiente evento basado en su descripción:\n\n{address}\n\nUsa la siguiente lista de provincias y comunidades:\n\n{provinces_json}\n\nProporciona el resultado en el formato JSON con los campos 'province', 'community' y 'city'.",
        },
    ]

    result = request_json(messages, max_completion_tokens=100)
    location = {field: result.get(field) for field in ("province", "community", "city")}
    if not all(isinstance(value, str) and value.strip() for value in location.values()):
        raise ValueError("El enriquecimiento devolvió una ubicación incompleta")
    if not validate_province_and_community(location["province"], location["community"]):
        raise ValueError(
            "El enriquecimiento devolvió una provincia y comunidad incompatibles"
        )
    return location


def enrich_event(event):
    return {
        **event,
        "type": get_type(event.get("description", "")),
        **get_location_info(event.get("address", "")),
    }


def enrich_events(input_file_path, output_file_path):
    with open(input_file_path, encoding="utf-8") as file:
        events = json.load(file)

    enriched = [enrich_event(event) for event in events]
    with atomic_write(output_file_path) as file:
        json.dump(enriched, file, ensure_ascii=False, indent=4)


def main():
    parser = argparse.ArgumentParser(
        description="Procesa un archivo JSON y genera un archivo JSON con información enriquecida."
    )
    parser.add_argument(
        "input_json", type=str, help="El archivo JSON de entrada a procesar"
    )
    parser.add_argument(
        "output_json",
        type=str,
        help="El archivo JSON de salida con la información enriquecida",
    )
    args = parser.parse_args()

    input_file_path = args.input_json
    output_file_path = args.output_json

    enrich_events(input_file_path, output_file_path)


if __name__ == "__main__":
    main()
