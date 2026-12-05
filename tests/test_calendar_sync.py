import json
from contextlib import suppress
from datetime import date
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
from icalendar import Calendar, Event

from auto_update import new_events


def make_calendar(title, start_date):
    event = Event()
    event.add("uid", "test-calendar-uid")
    event.add("summary", title)
    event.add("dtstart", start_date)
    calendar = Calendar()
    calendar.add_component(event)
    return calendar


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="El comparador ignora cambios de fecha y duplica los cambios de título",
)
@pytest.mark.parametrize(
    ("title", "start_date"),
    [("Evento de prueba", date(2026, 12, 5)), ("Título editado", date(2026, 12, 4))],
    ids=["changed-date", "changed-title"],
)
def test_import_detects_updates_by_uid(title, start_date):
    previous = make_calendar("Evento de prueba", date(2026, 12, 4))
    current = make_calendar(title, start_date)

    changes = new_events.find_discrepant_events(previous, current)

    assert len(changes) == 1
    assert str(changes[0]["uid"]) == "test-calendar-uid"
    assert str(changes[0]["summary"]) == title
    assert changes[0].decoded("dtstart") == start_date


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="La rotación mueve basic.ics antes de confirmar la descarga",
)
def test_failed_calendar_download_preserves_snapshot(test_directory, monkeypatch):
    snapshot = test_directory / "basic.ics"
    original = make_calendar("Evento de prueba", date(2026, 12, 4)).to_ical()
    snapshot.write_bytes(original)
    unavailable = requests.Response()
    unavailable.status_code = 503
    monkeypatch.setattr(
        new_events, "requests", SimpleNamespace(get=Mock(return_value=unavailable))
    )
    run = Mock()
    monkeypatch.setattr(new_events, "subprocess", SimpleNamespace(run=run))

    with suppress(FileNotFoundError, requests.HTTPError):
        new_events.main()

    run.assert_not_called()
    assert snapshot.exists() and snapshot.read_bytes() == original


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Repetir un lote parcial vuelve a crear los eventos ya guardados",
)
def test_import_retry_does_not_duplicate_events(
    client, auth_headers, event_payload, test_directory, monkeypatch
):
    from auto_update import add_events

    batch = test_directory / "events_to_add.json"
    batch.write_text(
        json.dumps(
            [
                {**event_payload, "uid": "batch-a", "summary": "Importado A"},
                {**event_payload, "uid": "batch-b", "summary": "Importado B"},
            ]
        ),
        encoding="utf-8",
    )
    temporary_failure = True

    def post_locally(command, **kwargs):
        nonlocal temporary_failure
        payload = json.loads(command[command.index("-d") + 1])
        if payload["summary"] == "Importado B" and temporary_failure:
            temporary_failure = False
            return CompletedProcess(
                command,
                0,
                stdout='{"detail": "Temporalmente no disponible"}',
                stderr="HTTP 503",
            )
        response = client.post("/v1/events/", json=payload, headers=auth_headers)
        return CompletedProcess(
            command, 0, stdout=response.text, stderr=f"HTTP {response.status_code}"
        )

    monkeypatch.setattr(add_events, "get_access_token", lambda: "token-local")
    monkeypatch.setattr(add_events, "subprocess", SimpleNamespace(run=post_locally))

    add_events.main(batch)
    first_export = client.get("/v1/events/export").json()
    assert [event["summary"] for event in first_export] == [
        event_payload["summary"],
        "Importado A",
    ]

    add_events.main(batch)
    export = client.get("/v1/events/export").json()
    assert [
        event["summary"] for event in export if event["summary"].startswith("Importado")
    ] == [
        "Importado A",
        "Importado B",
    ]
