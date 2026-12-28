"""Exercise face records against HA's signed View transport, with synthetic vectors."""

import logging
from pathlib import Path

import pytest
import pytest_asyncio
from conftest import Client, settle
from homeassistant.components.person.const import DATA_PERSON
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from lab_tls import LabTLS
from test_face_profiles import PEOPLE, REQUEST
from test_managed import account, denied, result, secure_core

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def secure(release, tmp_path, unused_tcp_port):
    tls = LabTLS(tmp_path / "tls")
    async with secure_core(release, tmp_path, unused_tcp_port, tls) as core:
        yield core


async def setup_people(lab):
    """Create real Home Assistant people using stable, synthetic IDs."""
    config = {"person": [{"id": uid, "name": name} for uid, name in PEOPLE.items()]}
    assert await async_setup_component(lab.hass, "person", config)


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
    await setup_people(secure)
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
        {
            "id": saved["profile_id"],
            "templates": REQUEST["templates"],
            "initial": "A",
            "person_entity_id": "person.alex_sample",
        }
    ]
    await request(client, "delete", profile_id=saved["profile_id"])
    assert not (await sync(client))["profiles"]


async def test_enabling_another_tablet_cannot_expand_prior_consent(secure):
    await setup_people(secure)
    first = await kiosk(secure)
    ready = await request(first, "enable")
    saved = await request(first, "enroll", revision=ready["revision"], **REQUEST)
    _, token = await account(secure)
    other = await kiosk(secure, token)
    denied(
        await other.send("faces", action="enable", tablet_id=first.install),
        "invalid_format",
    )
    other_status = await request(other, "enable")
    assert not other_status["profiles"]
    assert other_status["people"] == [{"id": "second", "name": PEOPLE["second"]}]
    assert not (await sync(other))["profiles"]
    denied(
        await other.send("faces", action="delete", profile_id=saved["profile_id"]),
        "invalid_format",
    )
    assert (await sync(first))["profiles"]


async def test_saved_profile_has_no_share_option_or_command(secure):
    await setup_people(secure)
    first = await kiosk(secure)
    ready = await request(first, "enable")
    saved = await request(first, "enroll", revision=ready["revision"], **REQUEST)
    assert saved["household"] and "household" not in saved["profiles"][0]
    second = await kiosk(secure)
    current = await request(second, "enable")
    for device in (first, second):
        denied(
            await device.send(
                "faces",
                action="share",
                profile_id=saved["profile_id"],
                consent=True,
                revision=current["revision"],
            ),
            "invalid_format",
        )
    assert (await request(first, "status"))["revision"] == current["revision"]
    assert (await sync(first))["profiles"][0]["id"] == saved["profile_id"]
    assert not (await sync(second))["profiles"]


async def test_household_enrollment_cannot_bypass_pause_or_change_existing_grants(
    secure,
):
    await setup_people(secure)
    first = await kiosk(secure)
    ready = await request(first, "enable")
    original = await request(first, "enroll", revision=ready["revision"], **REQUEST)
    saved = await request(
        first,
        "enroll",
        revision=original["revision"],
        household=True,
        **(REQUEST | {"person_id": "second"}),
    )
    assert saved["people"] == []
    other = await kiosk(secure)
    assert not (await request(other, "enable"))["people"]
    assert [p["id"] for p in (await sync(other))["profiles"]] == [saved["profile_id"]]
    before = await sync(first)
    paused = await request(first, "disable")
    assert not paused["enabled"] and not paused["remote_enabled"]
    assert paused == await request(first, "disable")
    assert {"people", "tablets", "profiles"}.isdisjoint(paused)
    denied(await first.send("faces", action="sync", model=REQUEST["model"]))
    denied(await first.send("faces", action="delete", profile_id=saved["profile_id"]))
    resumed = await request(first, "enable")
    assert resumed == await request(first, "enable")
    assert (await sync(first))["profiles"] == before["profiles"]
    await request(first, "disable")
    handler = secure.view.runtime_data.faces
    assert first.install in handler.data["profiles"][0]["tablets"]
    secure.hass.config_entries.async_remove_subentry(secure.view, first.row.subentry_id)
    await settle(secure.hass)
    await handler.maintain()
    assert all(first.install not in p["tablets"] for p in handler.data["profiles"])
    with pytest.raises(HomeAssistantError):
        await handler.set_enabled(first.install, True)


async def test_switch_marks_only_explicit_remote_enable_and_never_exposes_profiles(
    secure,
):
    await setup_people(secure)
    device = await kiosk(secure)
    handler = secure.view.runtime_data.faces
    # HTTPS adds the normal transport marker. The encrypted LAN reply has no envelope field.
    off = {
        "faces_v1": True,
        "enabled": False,
        "remote_enabled": False,
        "household": True,
    }
    local = off | {"enabled": True}
    remote = local | {"remote_enabled": True}
    assert await request(device, "setting") == off
    for install, value in [("missing", True), (device.install, 1)]:
        with pytest.raises(HomeAssistantError):
            await handler.set_enabled(install, value)
    ready = await request(device, "enable")
    saved = await request(device, "enroll", revision=ready["revision"], **REQUEST)
    assert await request(device, "setting") == local
    await handler.set_enabled(device.install, True)
    marked = await request(device, "status")
    assert marked["revision"] > saved["revision"] and marked["remote_enabled"]
    assert await request(device, "setting") == remote
    await handler.set_enabled(device.install, True)
    assert marked == await request(device, "status")
    assert not (await request(device, "enable"))["remote_enabled"]
    assert await request(device, "setting") == local
    await handler.set_enabled(device.install, True)
    assert not (await request(device, "disable"))["remote_enabled"]
    assert await request(device, "setting") == off
    await handler.set_enabled(device.install, True)
    assert (await sync(device))["profiles"][0]["id"] == saved["profile_id"]
    await handler.set_enabled(device.install, False)
    assert await request(device, "setting") == off
    denied(await device.send("faces", action="sync", model=REQUEST["model"]))
    await handler.set_enabled(device.install, True)
    registry = dr.async_get(secure.hass)
    registry.async_update_device(
        device.device.id, disabled_by=dr.DeviceEntryDisabler.USER
    )
    await settle(secure.hass)
    with pytest.raises(HomeAssistantError):
        await handler.set_enabled(device.install, True)
    secure.hass.config_entries.async_remove_subentry(
        secure.view, device.row.subentry_id
    )
    await settle(secure.hass)
    await handler.maintain()
    assert device.install not in handler.data["remote_enabled"]
    assert device.install not in handler.data["enabled"]


async def test_participation_rejects_unreported_tablets_and_phones(secure):
    phone = await secure.register("phone")
    handler = secure.view.runtime_data.faces
    with pytest.raises(HomeAssistantError):
        await handler.set_enabled(phone.install, True)
    await phone.subscribe()
    await phone.report(display_mode="Phone")
    with pytest.raises(HomeAssistantError):
        await handler.set_enabled(phone.install, True)
    result(await phone.open())
    denied(await phone.send("faces", action="setting"))
    assert handler.data["enabled"] == []


async def test_consent_and_delete(secure):
    await setup_people(secure)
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
        {
            "id": saved["profile_id"],
            "templates": REQUEST["templates"],
            "initial": "A",
            "person_entity_id": "person.alex_sample",
        }
    ]
    assert "profiles" not in await sync(first, revision=record["revision"])
    await request(first, "delete", profile_id=saved["profile_id"])
    assert not (await sync(first))["profiles"]
    assert not (await sync(second))["profiles"]


async def test_private_store_ack_reload_delete_and_debug_redaction(
    secure, caplog, monkeypatch
):
    await setup_people(secure)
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
    with pytest.raises(HomeAssistantError):
        await fleet.faces.set_enabled(device.install, True)
    assert not (await request(device, "setting"))["remote_enabled"]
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
    await fleet.faces.set_enabled(device.install, True)
    root = Path(secure.hass.config.path(".storage"))
    private = list(root.glob("smartqasa_view.faces.*"))
    assert len(private) == 2
    for path in private:
        assert path.stat().st_mode & 0o077 == 0
    for text in (caplog.text, *(path.read_text() for path in private)):
        assert PEOPLE[REQUEST["person_id"]] not in text
        assert REQUEST["templates"][0] not in text
        assert saved["profile_id"] not in text
    manager = secure.hass.config_entries
    assert await manager.async_reload(secure.view.entry_id)
    result(await device.open())
    assert (await request(device, "setting"))["remote_enabled"]
    assert (await sync(device))["profiles"][0]["id"] == saved["profile_id"]
    await manager.async_remove(secure.view.entry_id)
    await settle(secure.hass)
    assert all(not path.exists() for path in private)


async def test_registration_only_accepts_a_home_assistant_person(secure):
    device = await kiosk(secure)
    initial = await request(device, "enable")
    assert initial["people"] == initial["profiles"] == []
    fields = {key: value for key, value in REQUEST.items() if key != "person_id"}
    for extra in [{}, {"person_id": "stable"}, {"name": "Alex"}]:
        denied(
            await device.send(
                "faces",
                action="enroll",
                revision=initial["revision"],
                **fields,
                **extra,
            ),
            "invalid_format",
        )
    assert await request(device, "status") == initial
    await setup_people(secure)
    ready = await request(device, "status")
    assert {p["id"] for p in ready["people"]} == set(PEOPLE)
    enrolled = await request(device, "enroll", revision=ready["revision"], **REQUEST)
    assert enrolled["people"] == [{"id": "second", "name": PEOPLE["second"]}]
    denied(
        await device.send(
            "faces", action="enroll", revision=enrolled["revision"], **REQUEST
        ),
        "invalid_format",
    )
    assert (await request(device, "status"))["revision"] == enrolled["revision"]
    deleted = await request(device, "delete", profile_id=enrolled["profile_id"])
    assert deleted["people"] == ready["people"] and not deleted["profiles"]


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
    saved = await request(
        device,
        "enroll",
        revision=ready["revision"],
        **(REQUEST | {"person_id": person["id"]}),
    )
    assert not saved["people"]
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
        {
            "id": saved["profile_id"],
            "name": "New name",
            "person_id": person["id"],
        }
    ]
    await collection.async_delete_item(person["id"])
    assert not (await sync(device))["profiles"]
    assert not (await request(device, "status"))["profiles"]
