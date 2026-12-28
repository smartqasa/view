"""Exercise face records against HA's signed View transport, with synthetic vectors."""

import logging
import time
from pathlib import Path

import pytest
import pytest_asyncio
from conftest import Client, settle
from homeassistant.components.person.const import DATA_PERSON
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from lab_tls import LabTLS
from test_face_profiles import REQUEST
from test_managed import account, denied, result, secure_core

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def secure(release, tmp_path, unused_tcp_port):
    tls = LabTLS(tmp_path / "tls")
    async with secure_core(release, tmp_path, unused_tcp_port, tls) as core:
        yield core


async def kiosk(lab, token=None):
    if lab.view is None:
        await lab.setup()
    client = Client(lab, "Test tablet", "Tablet", "0.1.3")
    if token:
        client.token = token
    result(await client.open(enroll=True))
    denied(await client.send("faces", action="enable"))
    await client.subscribe()
    await client.report(display_mode="Kiosk")
    denied(await client.send("faces", action="enable"))
    result(await client.open())
    return client


async def request(client, action, **fields):
    return result(await client.send("faces", action=action, **fields))


async def sync(client, **fields):
    return await request(client, "sync", model=REQUEST["model"], **fields)


async def test_requires_authenticated_https(lab):
    client = await kiosk(lab)
    denied(await client.send("faces", action="enable"))
    assert not list(
        Path(lab.hass.config.path(".storage")).glob("smartqasa_view.faces.*")
    )


async def test_regular_account_manages_faces_on_its_signed_kiosk(secure):
    _, token = await account(secure)
    client = await kiosk(secure, token)
    status = await request(client, "status")
    assert not status["enabled"]
    assert {"people", "tablets", "profiles"}.isdisjoint(status)
    for action in ("enroll", "delete", "sync"):
        denied(await client.send("faces", action=action))
    ready = await request(client, "enable")
    assert ready["enabled"]
    saved = await request(client, "enroll", revision=ready["revision"], **REQUEST)
    assert (await sync(client))["profiles"] == [
        {"id": saved["profile_id"], "templates": REQUEST["templates"], "initial": "G"}
    ]
    await request(client, "delete", profile_id=saved["profile_id"])
    assert not (await sync(client))["profiles"]


async def test_enabling_another_tablet_cannot_expand_prior_consent(secure):
    first = await kiosk(secure)
    ready = await request(first, "enable")
    saved = await request(first, "enroll", revision=ready["revision"], **REQUEST)
    _, token = await account(secure)
    other = await kiosk(secure, token)
    denied(
        await other.send("faces", action="enable", tablet_id=first.install),
        "invalid_format",
    )
    assert not (await request(other, "enable"))["profiles"]
    assert not (await sync(other))["profiles"]
    denied(
        await other.send("faces", action="delete", profile_id=saved["profile_id"]),
        "invalid_format",
    )
    assert (await sync(first))["profiles"]


async def test_consent_and_delete(secure):
    first = await kiosk(secure)
    second = await kiosk(secure)
    one = await request(first, "enable")
    two = await request(second, "enable")
    assert two["revision"] != one["revision"]
    denied(
        await first.send("faces", action="enroll", **REQUEST, revision=one["revision"]),
        "stale_revision",
    )
    saved = await request(first, "enroll", revision=two["revision"], **REQUEST)
    assert len(saved["tablets"]) == 2
    record = await sync(second)
    assert record["profiles"] == [
        {"id": saved["profile_id"], "templates": REQUEST["templates"], "initial": "G"}
    ]
    assert "profiles" not in await sync(first, revision=record["revision"])
    await request(first, "delete", profile_id=saved["profile_id"])
    assert not (await sync(first))["profiles"]
    assert not (await sync(second))["profiles"]


async def test_private_store_ack_reload_delete_and_debug_redaction(
    secure, caplog, monkeypatch
):
    caplog.set_level(
        logging.DEBUG, logger="homeassistant.components.websocket_api.http.connection"
    )
    device = await kiosk(secure)
    ready = await request(device, "enable")
    fleet = secure.view.runtime_data
    original = fleet.faces.store.async_save

    async def failed(*args):
        # Core 2026.12 can consume a write error and return normally.
        return None

    monkeypatch.setattr(fleet.faces.store, "async_save", failed)
    denied(
        await device.send(
            "faces", action="enroll", revision=ready["revision"], **REQUEST
        ),
        "unavailable",
    )
    assert not (await sync(device))["profiles"]
    monkeypatch.setattr(fleet.faces.store, "async_save", original)
    saved = await request(device, "enroll", revision=ready["revision"], **REQUEST)
    assert (await sync(device))["profiles"]
    root = Path(secure.hass.config.path(".storage"))
    private = list(root.glob("smartqasa_view.faces.*"))
    assert len(private) == 2
    for path in private:
        assert path.stat().st_mode & 0o077 == 0
    for text in (caplog.text, *(path.read_text() for path in private)):
        assert REQUEST["guest_name"] not in text
        assert REQUEST["templates"][0] not in text
        assert saved["profile_id"] not in text
    manager = secure.hass.config_entries
    assert await manager.async_reload(secure.view.entry_id)
    result(await device.open())
    assert (await sync(device))["profiles"][0]["id"] == saved["profile_id"]
    await manager.async_remove(secure.view.entry_id)
    await settle(secure.hass)
    assert all(not path.exists() for path in private)


async def test_guest_expiry_without_next_sync(secure, monkeypatch):
    device = await kiosk(secure)
    ready = await request(device, "enable")
    expires = int(time.time()) + 60
    await request(
        device, "enroll", expires_at=expires, revision=ready["revision"], **REQUEST
    )
    assert (await sync(device))["profiles"][0]["expires_at"] == expires
    monkeypatch.setattr("custom_components.smartqasa_view.faces.time", lambda: expires)
    handler = secure.view.runtime_data.faces
    await handler.maintain()
    assert not handler.data["profiles"]


async def test_person_without_account_rename_and_delete(secure):
    hass = secure.hass
    assert await async_setup_component(hass, "person", {})
    collection = hass.data[DATA_PERSON].storage_collection
    person = await collection.async_create_item(
        {"name": "Household", "device_trackers": []}
    )
    _, token = await account(secure)
    device = await kiosk(secure, token)
    ready = await request(device, "enable")
    assert {"id": person["id"], "name": "Household"} in ready["people"]
    fields = {k: v for k, v in REQUEST.items() if k != "guest_name"}
    saved = await request(
        device, "enroll", revision=ready["revision"], person_id=person["id"], **fields
    )
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("person", "person", person["id"])
    assert entity_id and entity_id.startswith("person.")
    expected = {
        "id": saved["profile_id"],
        "templates": REQUEST["templates"],
        "initial": "H",
        "person_entity_id": entity_id,
    }
    first = await sync(device)
    assert first["profiles"] == [expected]
    assert "profiles" not in await sync(device, revision=first["revision"])
    await collection.async_update_item(person["id"], {"name": "New name"})
    renamed = await sync(device, revision=first["revision"])
    expected["initial"] = "N"
    assert renamed["profiles"] == [expected]
    registry.async_update_entity(entity_id, new_entity_id="person.moved")
    await settle(hass)
    moved = await sync(device, revision=renamed["revision"])
    expected["person_entity_id"] = "person.moved"
    assert moved["profiles"] == [expected]
    _, other_token = await account(secure)
    other = await kiosk(secure, other_token)
    await request(other, "enable")
    assert not (await sync(other))["profiles"]
    hass.states.async_remove("person.moved")
    missing = await sync(device, revision=moved["revision"])
    del expected["person_entity_id"]
    assert missing["profiles"] == [expected]
    status = await request(device, "status")
    assert status["profiles"] == [
        {"id": saved["profile_id"], "name": "New name", "person_id": person["id"]}
    ]
    await collection.async_delete_item(person["id"])
    assert not (await sync(device))["profiles"]
    assert not (await request(device, "status"))["profiles"]
