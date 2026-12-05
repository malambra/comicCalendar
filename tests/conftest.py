import json
import sys
from pathlib import Path

import dotenv
import pytest
from fastapi.testclient import TestClient
from passlib.apache import HtpasswdFile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def test_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
    return tmp_path


@pytest.fixture
def event_payload():
    return {
        "summary": "Evento de prueba",
        "start_date": "2026-12-04 00:00:00",
        "end_date": "2026-12-06 23:59:59",
        "province": "Madrid",
        "community": "Comunidad de Madrid",
        "city": "Madrid",
        "type": "Feria",
        "address": "Lugar de prueba",
        "description": "Descripción de prueba",
    }


@pytest.fixture
def events(event_payload):
    return [
        {
            **event_payload,
            "id": 1,
            "create_date": "2026-12-01 10:00:00",
            "update_date": "2026-12-01 10:00:00",
        }
    ]


@pytest.fixture
def catalog(test_directory, events):
    path = test_directory / "events.json"
    path.write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def auth_module(test_directory, monkeypatch):
    secret_key = "comiccalendar-test-key"
    monkeypatch.setenv("SECRET_KEY", secret_key)
    users = HtpasswdFile(default_scheme="apr_md5_crypt")
    users.set_password("admin", "password")
    users.save(str(test_directory / ".htpasswd"))

    from app.auth import auth

    monkeypatch.setattr(auth, "SECRET_KEY", secret_key)
    monkeypatch.setattr(auth, "htpasswd", users)
    return auth


@pytest.fixture
def application(auth_module, catalog, test_directory, monkeypatch):
    (test_directory / "app" / "static").mkdir(parents=True)

    from app.main import app
    from app.routes.v1 import event_routes
    from app.utils import cache, file_operations

    monkeypatch.setattr(file_operations, "EVENTS_FILE", catalog)
    monkeypatch.setattr(event_routes, "EVENTS_FILE", catalog)
    monkeypatch.setattr(event_routes, "events_file_path", catalog)
    monkeypatch.setattr(cache, "EVENTS_FILE", catalog)
    monkeypatch.setattr(cache, "cached_events", [])
    monkeypatch.setattr(cache, "events_mtime_ns", None)
    monkeypatch.setattr(cache, "_reload_lock", None)
    return app


@pytest.fixture
def client(application):
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture
def auth_headers(auth_module):
    token = auth_module.create_access_token({"sub": "admin"})
    return {"Authorization": f"Bearer {token}"}
