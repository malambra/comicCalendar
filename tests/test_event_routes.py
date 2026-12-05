import json
import os

import pytest


def test_read_events(client, events):
    response = client.get("/v1/events/")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == len(events)
    assert len(data["events"]) == len(events)
    event_ids = [event["id"] for event in events]
    response_event_ids = [event["id"] for event in data["events"]]
    assert set(event_ids) == set(
        response_event_ids
    )  # Verifica que los eventos estén presentes


def test_read_event(client, events):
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


def test_read_event_not_found(client):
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
def test_search_overlapping_dates(client, events, bounds, status):
    response = client.get("/v1/events/search/", params=bounds)

    assert response.status_code == status
    if status == 200:
        assert [row["id"] for row in response.json()["events"]] == [events[0]["id"]]


@pytest.mark.parametrize("route", ["/v1/events/export", "/static-events"])
@pytest.mark.parametrize("encoding", ["gzip", "identity"])
def test_export_revalidates_catalog(client, route, encoding, catalog, events):
    body = json.dumps([{**events[0], "description": "a" * 1200}]).encode()
    catalog.write_bytes(body)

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


def test_export_is_documented(client):
    paths = client.get("/openapi.json").json()["paths"]
    responses = paths["/v1/events/export"]["get"]["responses"]
    assert "application/json" in responses["200"]["content"]
    assert "304" in responses
    assert "/static-events" not in paths


def test_export_reads_the_snapshot_that_supplied_its_etag(
    client, catalog, events, monkeypatch
):
    from app.routes.v1 import event_routes
    from app.utils.atomic_files import atomic_write

    original = client.get("/v1/events/export")
    open_snapshot = event_routes.open_catalog_snapshot
    updated = [{**events[0], "summary": "Modificado al abrir el fichero"}]

    def open_before_replace():
        snapshot = open_snapshot()
        with atomic_write(catalog) as output:
            json.dump(updated, output)
        return snapshot

    with monkeypatch.context() as replace_during_export:
        replace_during_export.setattr(
            event_routes, "open_catalog_snapshot", open_before_replace
        )
        download = client.get("/v1/events/export")

    assert download.content == original.content
    assert download.headers["etag"] == original.headers["etag"]
    next_download = client.get(
        "/v1/events/export", headers={"If-None-Match": original.headers["etag"]}
    )
    assert next_download.status_code == 200
    assert next_download.json() == updated
    assert next_download.headers["etag"] != original.headers["etag"]
