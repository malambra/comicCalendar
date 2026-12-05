import asyncio
from datetime import timedelta

import httpx
import pytest


def test_authenticated_crud_is_visible_in_export(client, event_payload):
    login = client.post("/v1/token", data={"username": "admin", "password": "password"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    created = client.post("/v1/events/", json=event_payload, headers=headers)
    assert created.status_code == 201
    event = created.json()
    detail_path = f"/v1/events/{event['id']}"
    assert client.get(detail_path).json() == event
    assert event in client.get("/v1/events/export").json()

    changed = client.put(
        f"{detail_path}/", json={"summary": "Evento editado"}, headers=headers
    )
    assert changed.status_code == 200
    edited = changed.json()
    assert edited == {
        **event,
        "summary": "Evento editado",
        "update_date": edited["update_date"],
    }
    assert client.get(detail_path).json() == edited
    export = client.get("/v1/events/export").json()
    assert [row for row in export if row["id"] == event["id"]] == [edited]

    deleted = client.delete(detail_path, headers=headers)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(detail_path).status_code == 404
    assert event["id"] not in {
        row["id"] for row in client.get("/v1/events/export").json()
    }


@pytest.mark.parametrize(
    "expired", [False, True], ids=["missing-token", "expired-token"]
)
def test_missing_or_expired_token_cannot_write(client, auth_module, catalog, expired):
    original = catalog.read_bytes()
    headers = {}
    if expired:
        token = auth_module.create_access_token({"sub": "admin"}, timedelta(minutes=-1))
        headers["Authorization"] = f"Bearer {token}"

    response = client.put(
        "/v1/events/1/", json={"summary": "Intento de edición"}, headers=headers
    )

    assert response.status_code == 401
    assert catalog.read_bytes() == original


@pytest.mark.parametrize(
    "repeat_source", [False, True], ids=["distinct", "same-source"]
)
def test_concurrent_creates(application, auth_headers, event_payload, repeat_source):
    if repeat_source:
        event_payload = {**event_payload, "source_key": "test-uid"}

    async def create_and_export():
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            created = await asyncio.gather(
                client.post(
                    "/v1/events/",
                    json={**event_payload, "summary": "Alta A"},
                    headers=auth_headers,
                ),
                client.post(
                    "/v1/events/",
                    json={**event_payload, "summary": "Alta B"},
                    headers=auth_headers,
                ),
            )
            return created, await client.get("/v1/events/export")

    created, exported = asyncio.run(create_and_export())
    added = [response.json() for response in created]
    assert exported.status_code == 200
    assert all(event in exported.json() for event in added)
    if repeat_source:
        assert sorted(response.status_code for response in created) == [200, 201]
        assert added[0] == added[1]
        assert (
            sum(event.get("source_key") == "test-uid" for event in exported.json()) == 1
        )
    else:
        assert [response.status_code for response in created] == [201, 201]
        assert added[0]["id"] != added[1]["id"]


def test_failed_save_preserves_catalog(
    client, auth_headers, event_payload, catalog, monkeypatch
):
    from app.utils import file_operations

    original = catalog.read_bytes()

    def fail_during_write(data, output, **kwargs):
        output.write("[")
        raise OSError("Escritura interrumpida en la prueba")

    with monkeypatch.context() as broken_write:
        broken_write.setattr(file_operations.json, "dump", fail_during_write)
        response = client.post("/v1/events/", json=event_payload, headers=auth_headers)

    assert response.status_code == 500
    assert catalog.read_bytes() == original
    exported = client.get("/v1/events/export")
    assert exported.status_code == 200
    assert exported.content == original


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="La edición guarda fechas ilegibles y rangos invertidos",
)
@pytest.mark.parametrize(
    "changes",
    [
        {"start_date": "fecha inválida"},
        {"end_date": "2026-12-03 23:59:59"},
    ],
    ids=["invalid-date", "reversed-range"],
)
def test_invalid_dates_do_not_change_catalog(client, auth_headers, catalog, changes):
    original = catalog.read_bytes()

    response = client.put("/v1/events/1/", json=changes, headers=auth_headers)

    assert response.status_code in {400, 422}
    assert catalog.read_bytes() == original
