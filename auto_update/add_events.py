import argparse
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv


def get_server_url():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    server_url = os.getenv("SERVER_URL")
    if not server_url:
        raise RuntimeError("Falta SERVER_URL para insertar los eventos")
    return server_url.rstrip("/")


def get_access_token(session, server_url):
    response = session.post(
        f"{server_url}/token",
        data={"username": os.getenv("USER_API"), "password": os.getenv("PASSWORD_API")},
        timeout=(5, 30),
    )
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise ValueError("La API no devolvió un token de acceso")
    return token


def send_event(event, session, server_url):
    if "Authorization" not in session.headers:
        token = get_access_token(session, server_url)
        session.headers["Authorization"] = f"Bearer {token}"

    payload = event.copy()
    payload.pop("id", None)
    response = session.post(f"{server_url}/events/", json=payload, timeout=(5, 30))
    response.raise_for_status()
    if response.status_code not in (200, 201):
        raise RuntimeError(
            f"Respuesta inesperada al insertar: HTTP {response.status_code}"
        )
    saved = response.json()
    event_id = saved.get("id")
    if type(event_id) is not int:
        raise ValueError("La API no devolvió el ID del evento")
    if "source_key" in payload and saved.get("source_key") != payload["source_key"]:
        raise ValueError("La API no confirmó la clave de origen del evento")
    return event_id


def main(input_file_path):
    events = json.loads(Path(input_file_path).read_text(encoding="utf-8"))
    if events:
        server_url = get_server_url()
        with requests.Session() as session:
            for event in events:
                event_id = send_event(event, session, server_url)
                print(f"Evento confirmado: {event_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Enviar eventos a ComicPlan.")
    parser.add_argument("input_file_path", type=Path, help="JSON de eventos a enviar")
    main(parser.parse_args().input_file_path)
