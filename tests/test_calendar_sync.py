import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import openai
import pytest
import requests
from icalendar import Calendar, Event

from auto_update import enrich_ia, new_events


def make_event(uid, title, start=date(2026, 12, 4), recurrence=None):
    event = Event()
    event.add("uid", uid)
    event.add("summary", title)
    event.add("dtstart", start)
    if recurrence is not None:
        event.add("recurrence-id", recurrence)
    return event


def make_calendar(*events):
    calendar = Calendar()
    calendar.add("version", "2.0")
    calendar.add("prodid", "-//ComicPlan//Tests//ES")
    for event in events:
        calendar.add_component(event)
    return calendar.to_ical()


@pytest.fixture
def local_api(client, monkeypatch):
    monkeypatch.setattr(new_events, "get_server_url", lambda: "http://testserver/v1")
    monkeypatch.setenv("USER_API", "admin")
    monkeypatch.setenv("PASSWORD_API", "password")
    api = SimpleNamespace(uploads=[], fail=None)

    class LocalSession:
        def __enter__(self):
            self.headers = {}
            return self

        def __exit__(self, *exc):
            pass

        def post(self, url, *, timeout, **kwargs):
            upload = kwargs.get("json")
            if upload is not None:
                api.uploads.append(upload["summary"])
                if api.fail == (upload["summary"], "rejected"):
                    api.fail = None
                    unavailable = requests.Response()
                    unavailable.status_code = 503
                    return unavailable
            response = client.post(url, headers=self.headers, **kwargs)
            if upload is not None and api.fail == (upload["summary"], "lost-response"):
                assert response.status_code == 201
                api.fail = None
                raise requests.ReadTimeout("Respuesta perdida tras guardar el alta")
            return response

    monkeypatch.setattr(new_events, "requests", SimpleNamespace(Session=LocalSession))
    return api


@pytest.mark.parametrize(
    "updated",
    [
        make_event("same-uid", "Mismo título", date(2026, 12, 5)),
        make_event("same-uid", "Título editado"),
        None,
    ],
    ids=["changed-date", "changed-title", "removed"],
)
def test_existing_event_is_not_created_again(test_directory, monkeypatch, updated):
    snapshot = test_directory / "basic.ics"
    unchanged = make_event("unchanged", "Evento que sigue en origen")
    snapshot.write_bytes(
        make_calendar(make_event("same-uid", "Mismo título"), unchanged)
    )
    candidate = (
        make_calendar(updated, unchanged)
        if updated is not None
        else make_calendar(unchanged)
    )
    monkeypatch.setattr(new_events, "download_calendar", lambda: candidate)
    get_server_url = Mock(side_effect=AssertionError("No hay eventos nuevos"))
    monkeypatch.setattr(new_events, "get_server_url", get_server_url)

    new_events.main(test_directory)

    get_server_url.assert_not_called()
    assert snapshot.read_bytes() == candidate


def test_recurrence_override_has_its_own_source_key():
    calendar = make_calendar(
        make_event("series", "Serie"),
        make_event("series", "Instancia editada", recurrence=date(2026, 12, 5)),
    )

    assert len(new_events.calendar_events(calendar)) == 2


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [(503, b"", requests.HTTPError), (200, b"<html>Error</html>", ValueError)],
    ids=["http-error", "invalid-calendar"],
)
def test_failed_calendar_download_preserves_snapshot(
    test_directory, monkeypatch, status, body, error
):
    snapshot = test_directory / "basic.ics"
    original = make_calendar(make_event("existing", "Evento de prueba"))
    snapshot.write_bytes(original)
    unavailable = requests.Response()
    unavailable.status_code = status
    unavailable._content = body
    monkeypatch.setattr(
        new_events, "requests", SimpleNamespace(get=Mock(return_value=unavailable))
    )
    send = Mock()
    monkeypatch.setattr(new_events, "send_event", send)

    with pytest.raises(error):
        new_events.main(test_directory)

    send.assert_not_called()
    assert snapshot.read_bytes() == original
    assert not (test_directory / "pending.ics").exists()


def test_empty_download_preserves_reference_and_only_new_event_is_uploaded(
    client, local_api, test_directory, monkeypatch, event_payload
):
    existing = make_event("existing", "Evento de prueba")
    original = make_calendar(existing)
    recovered = make_calendar(existing, make_event("new", "Nuevo evento"))
    snapshot = test_directory / "basic.ics"
    snapshot.write_bytes(original)
    monkeypatch.setattr(
        new_events, "download_calendar", Mock(side_effect=[make_calendar(), recovered])
    )
    monkeypatch.setattr(
        new_events,
        "enrich_event",
        lambda event: {**event_payload, "summary": event["summary"]},
    )

    with pytest.raises(ValueError, match="La descarga contiene cero eventos"):
        new_events.main(test_directory)

    assert snapshot.read_bytes() == original
    assert not (test_directory / "pending.ics").exists()
    assert not (test_directory / "pending.json").exists()
    assert local_api.uploads == []

    new_events.main(test_directory)

    assert local_api.uploads == ["Nuevo evento"]
    assert [event["summary"] for event in client.get("/v1/events/export").json()] == [
        "Evento de prueba",
        "Nuevo evento",
    ]
    assert snapshot.read_bytes() == recovered


@pytest.mark.parametrize(
    ("reference", "initial_import", "error", "message"),
    [
        pytest.param(None, False, RuntimeError, "Falta basic.ics", id="missing"),
        pytest.param(
            make_calendar(),
            False,
            ValueError,
            "basic.ics contiene cero eventos",
            id="empty",
        ),
        pytest.param(
            b"<html>Error</html>",
            False,
            ValueError,
            "basic.ics no contiene",
            id="invalid",
        ),
        pytest.param(
            make_calendar(make_event("existing", "Evento de prueba")),
            True,
            RuntimeError,
            "Ya existe basic.ics",
            id="initial-import-with-reference",
        ),
    ],
)
def test_rejected_reference_does_not_prepare_batch(
    test_directory, monkeypatch, reference, initial_import, error, message
):
    snapshot = test_directory / "basic.ics"
    if reference is not None:
        snapshot.write_bytes(reference)
    download = Mock()
    send = Mock()
    monkeypatch.setattr(new_events, "download_calendar", download)
    monkeypatch.setattr(new_events, "send_event", send)

    with pytest.raises(error, match=message):
        new_events.main(test_directory, initial_import=initial_import)

    download.assert_not_called()
    send.assert_not_called()
    if reference is None:
        assert not snapshot.exists()
    else:
        assert snapshot.read_bytes() == reference
    assert not (test_directory / "pending.ics").exists()
    assert not (test_directory / "pending.json").exists()


@pytest.mark.parametrize("prepared", [False, True], ids=["downloaded", "prepared"])
def test_empty_saved_download_is_not_published(test_directory, monkeypatch, prepared):
    snapshot = test_directory / "basic.ics"
    original = make_calendar(make_event("existing", "Evento de prueba"))
    snapshot.write_bytes(original)
    candidate_file = test_directory / "pending.ics"
    candidate = make_calendar()
    candidate_file.write_bytes(candidate)
    pending_file = test_directory / "pending.json"
    if prepared:
        pending_file.write_text("{}", encoding="utf-8")
    download = Mock()
    send = Mock()
    monkeypatch.setattr(new_events, "download_calendar", download)
    monkeypatch.setattr(new_events, "send_event", send)

    with pytest.raises(ValueError, match="pending.ics contiene cero eventos"):
        new_events.main(test_directory)

    download.assert_not_called()
    send.assert_not_called()
    assert snapshot.read_bytes() == original
    assert candidate_file.read_bytes() == candidate
    if prepared:
        assert pending_file.read_text(encoding="utf-8") == "{}"
    else:
        assert not pending_file.exists()


def test_initial_import_can_resume_after_api_error(
    client, local_api, test_directory, catalog, monkeypatch, event_payload
):
    catalog.write_text("[]", encoding="utf-8")
    snapshot = test_directory / "basic.ics"
    candidate = make_calendar(make_event("first", "Primera alta"))
    download = Mock(return_value=candidate)
    monkeypatch.setattr(new_events, "download_calendar", download)
    monkeypatch.setattr(
        new_events,
        "enrich_event",
        lambda event: {**event_payload, "summary": event["summary"]},
    )
    local_api.fail = ("Primera alta", "rejected")

    with pytest.raises(requests.HTTPError):
        new_events.main(test_directory, initial_import=True)

    assert not snapshot.exists()
    assert (test_directory / "pending.ics").read_bytes() == candidate
    assert (test_directory / "pending.json").exists()

    new_events.main(test_directory)

    assert local_api.uploads == ["Primera alta", "Primera alta"]
    assert [event["summary"] for event in client.get("/v1/events/export").json()] == [
        "Primera alta"
    ]
    download.assert_called_once()
    assert snapshot.read_bytes() == candidate
    assert not (test_directory / "pending.ics").exists()
    assert not (test_directory / "pending.json").exists()


@pytest.mark.parametrize(
    ("failure", "error"),
    [("rejected", requests.HTTPError), ("lost-response", requests.ReadTimeout)],
    ids=["api-rejected", "response-lost-after-commit"],
)
def test_import_retry_does_not_duplicate_events(
    client, local_api, test_directory, monkeypatch, event_payload, failure, error
):
    existing = make_event("existing", "Evento de prueba")
    original = make_calendar(existing)
    snapshot = test_directory / "basic.ics"
    snapshot.write_bytes(original)
    candidate = make_calendar(
        existing,
        make_event("batch-a", "Importado A"),
        make_event("batch-b", "Importado B"),
    )
    download = Mock(return_value=candidate)
    monkeypatch.setattr(new_events, "download_calendar", download)

    def enrich(event):
        return {**event_payload, "summary": event["summary"]}

    enrichment = Mock(side_effect=enrich)
    monkeypatch.setattr(new_events, "enrich_event", enrichment)
    local_api.fail = ("Importado B", failure)

    with pytest.raises(error):
        new_events.main(test_directory)

    assert snapshot.read_bytes() == original
    assert (test_directory / "pending.ics").read_bytes() == candidate
    pending_path = test_directory / "pending.json"
    confirmed, unconfirmed = json.loads(pending_path.read_text()).values()
    assert confirmed["payload"]["summary"] == "Importado A"
    assert "api_id" in confirmed
    assert unconfirmed["payload"]["summary"] == "Importado B"
    assert "api_id" not in unconfirmed

    new_events.main(test_directory)

    exported = client.get("/v1/events/export").json()
    assert [event["summary"] for event in exported] == [
        "Evento de prueba",
        "Importado A",
        "Importado B",
    ]
    assert exported[1]["id"] == confirmed["api_id"]
    assert local_api.uploads == ["Importado A", "Importado B", "Importado B"]
    assert enrichment.call_count == 2
    download.assert_called_once()
    assert snapshot.read_bytes() == candidate
    assert not pending_path.exists()
    assert not (test_directory / "pending.ics").exists()


def test_import_resumes_after_quota_is_restored(
    client, local_api, test_directory, monkeypatch
):
    existing = make_event("existing", "Evento de prueba")
    original = make_calendar(existing)
    snapshot = test_directory / "basic.ics"
    snapshot.write_bytes(original)
    candidate = make_calendar(existing, make_event("new", "Nuevo evento"))
    download = Mock(return_value=candidate)
    monkeypatch.setattr(new_events, "download_calendar", download)
    monkeypatch.setattr(openai, "api_key", "test-key")
    sleep = Mock()
    monkeypatch.setattr(enrich_ia, "time", SimpleNamespace(sleep=sleep))

    def answer(payload):
        return {"choices": [{"message": {"content": json.dumps(payload)}}]}

    completion = Mock(
        side_effect=[
            openai.error.RateLimitError("Cuota agotada", code="insufficient_quota"),
            answer({"type": "Feria"}),
            answer(
                {
                    "province": "Madrid",
                    "community": "Comunidad de Madrid",
                    "city": "Madrid",
                }
            ),
        ]
    )
    monkeypatch.setattr(openai.ChatCompletion, "create", completion)

    with pytest.raises(openai.error.RateLimitError):
        new_events.main(test_directory)

    assert snapshot.read_bytes() == original
    assert (test_directory / "pending.ics").read_bytes() == candidate
    assert local_api.uploads == []
    sleep.assert_not_called()

    new_events.main(test_directory)

    assert local_api.uploads == ["Nuevo evento"]
    assert [event["summary"] for event in client.get("/v1/events/export").json()] == [
        "Evento de prueba",
        "Nuevo evento",
    ]
    assert snapshot.read_bytes() == candidate
    download.assert_called_once()


def test_import_recovers_a_saved_download_before_pending_list_exists(
    local_api, test_directory, monkeypatch, event_payload
):
    existing = make_event("existing", "Evento de prueba")
    candidate = make_calendar(existing, make_event("new", "Nuevo evento"))
    (test_directory / "basic.ics").write_bytes(make_calendar(existing))
    (test_directory / "pending.ics").write_bytes(candidate)
    download = Mock(
        side_effect=AssertionError("La descarga pendiente ya está guardada")
    )
    monkeypatch.setattr(new_events, "download_calendar", download)
    monkeypatch.setattr(
        new_events,
        "enrich_event",
        lambda event: {**event_payload, "summary": event["summary"]},
    )

    new_events.main(test_directory)

    assert local_api.uploads == ["Nuevo evento"]
    assert (test_directory / "basic.ics").read_bytes() == candidate
    assert not (test_directory / "pending.ics").exists()
    download.assert_not_called()
