import json
import os
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.models.events import Event
from app.routes.v1 import event_routes

client = TestClient(app)

@pytest.fixture
def events_file_path():
    return os.path.join(os.path.dirname(__file__), 'events.json')

@pytest.fixture
def events(events_file_path):
    with open(events_file_path, 'r') as file:
        return json.load(file)

@pytest.fixture(autouse=True)
def mock_read_events(monkeypatch, events):
    async def mock_read_events(limit: int = 20, offset: int = 0):
        return {"total": len(events), "events": events}
    monkeypatch.setattr("app.routes.v1.event_routes.read_events", mock_read_events)

def test_read_events(events):
    response = client.get("/v1/events/")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == len(events)
    assert len(data["events"]) == len(events)
    event_ids = [event["id"] for event in events]
    response_event_ids = [event["id"] for event in data["events"]]
    assert set(event_ids) == set(response_event_ids)  # Verifica que los eventos estén presentes

def test_read_event(events):
    event_id = 1
    response = client.get(f"/v1/events/{event_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == event_id
    assert data["summary"] == events[0]["summary"]
    assert data["start_date"] == events[0]["start_date"]
    assert data["end_date"] == events[0]["end_date"]
    assert data["address"] == events[0]["address"]
    assert data["description"] == events[0]["description"]
    assert data["type"] == events[0]["type"]
    assert data["city"] == events[0]["city"]
    assert data["province"] == events[0]["province"]
    assert data["community"] == events[0]["community"]

def test_read_event_not_found():
    event_id = 999
    response = client.get(f"/v1/events/{event_id}")
    assert response.status_code == 404
    data = response.json()
    assert data["detail"] == "Event not found"


@pytest.mark.parametrize(
    ("bounds", "status"),
    [
        ({"start_date": "2026-12-05", "end_date": "2026-12-05"}, 200),
        ({"start_date": "2026-12-06", "end_date": "2026-12-06"}, 200),
        ({"start_date": "2026-12-07", "end_date": "2026-12-07"}, 404),
        ({"start_date": "2026-12-05"}, 200),
        ({"end_date": "2026-12-05"}, 200),
        ({"start_date": "2026-12-06", "end_date": "2026-12-04"}, 404),
    ],
)
def test_search_overlapping_dates(events, monkeypatch, bounds, status):
    event = Event(
        **{
            **events[0],
            "start_date": "2026-12-04 00:00:00",
            "end_date": "2026-12-06 23:59:59",
            "create_date": "2026-12-04 00:00:00",
            "update_date": "2026-12-04 00:00:00",
        }
    )

    async def get_events():
        return [event]

    monkeypatch.setattr(event_routes, "get_cached_events", get_events)
    response = client.get("/v1/events/search/", params=bounds)

    assert response.status_code == status
    if status == 200:
        assert [row["id"] for row in response.json()["events"]] == [event.id]


@pytest.mark.parametrize("route", ["/v1/events/export", "/static-events"])
@pytest.mark.parametrize("encoding", ["gzip", "identity"])
def test_export_revalidates_catalog(route, encoding, tmp_path, monkeypatch):
    catalog = tmp_path / "events.json"
    body = json.dumps([{"id": 1, "description": "a" * 1200}]).encode()
    catalog.write_bytes(body)
    monkeypatch.setattr(event_routes, "EVENTS_FILE", catalog)

    headers = {"Accept-Encoding": encoding}
    first = client.get(route, headers=headers)
    assert first.status_code == 200
    assert first.content == body
    assert first.headers["content-type"] == "application/json"
    assert first.headers["cache-control"] == "public, no-cache"
    assert first.headers.get("content-encoding", "identity") == encoding
    assert "accept-encoding" in first.headers["vary"].lower()
    etag = first.headers["etag"]
    assert etag.startswith("W/")

    headers["If-None-Match"] = f'"previous,version", {etag}'
    cached = client.get(route, headers=headers)
    assert cached.status_code == 304
    assert cached.content == b""
    assert cached.headers["etag"] == etag
    assert cached.headers["cache-control"] == first.headers["cache-control"]

    metadata = catalog.stat()
    updated_body = body.replace(b"a" * 1200, b"b" * 1200)
    catalog.write_bytes(updated_body)
    os.utime(catalog, ns=(metadata.st_atime_ns, metadata.st_mtime_ns + 1_000_000_000))

    updated = client.get(route, headers=headers)
    assert updated.status_code == 200
    assert updated.content == updated_body
    assert updated.headers["etag"] != etag


def test_export_is_documented():
    paths = client.get("/openapi.json").json()["paths"]
    responses = paths["/v1/events/export"]["get"]["responses"]
    assert "application/json" in responses["200"]["content"]
    assert "304" in responses
    assert "/static-events" not in paths
