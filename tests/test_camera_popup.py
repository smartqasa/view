"""The packaged action sends no URL, camera token, media or lock command."""

import asyncio
import re
import time
from datetime import timedelta

import probatio as p
import pytest
from conftest import DOMAIN, Client, settle
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.auth.permissions import AbstractPermissions
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers.service import async_get_all_descriptions
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
CAMERA = "camera.front_doorbell"
LOCK = "lock.front_door_lock"
FEATURE = "camera_popup_v1"
SCREEN = {"display_mode": "Kiosk", "screen_content": "Dashboard"}


async def tablet(lab, name="Kitchen"):
    lab.hass.states.async_set(CAMERA, "idle", {"access_token": "never_sent"})
    lab.hass.states.async_set(LOCK, "locked")
    client = await lab.register(name, name=name)
    await client.subscribe(camera_popup_v1=True)
    await client.report(**SCREEN)
    return client


async def show(lab, devices, *, user=None, **options):
    await lab.hass.services.async_call(
        DOMAIN,
        "show_camera",
        {"device_id": devices, "camera": CAMERA, **options},
        context=Context(user_id=user.id) if user else None,
        blocking=True,
    )


async def receive(client, **options):
    packet = await asyncio.wait_for(client.ws.receive_json(), 2)
    event = packet["event"]
    assert packet["type"] == "event" and packet["id"] == 2
    assert event.pop("kind") == "command" and event.pop("message") == "view_camera"
    confirm = event.pop("hass_confirm_id")
    request = event["data"].pop("request_id")
    assert all(re.fullmatch("[0-9a-f]{32}", value) for value in (confirm, request))
    assert type(event["data"]["issued_at"]) is int
    assert abs(event["data"].pop("issued_at") - time.time()) < 5
    assert event == {
        "data": {
            "camera": CAMERA,
            "duration": 30,
            "wake": True,
            "fullscreen": False,
            **options,
        }
    }
    return confirm, request


async def test_translated_native_action_and_single_use_receipt(lab):
    client = await tablet(lab)
    service = (await async_get_all_descriptions(lab.hass))[DOMAIN]["show_camera"]
    fields = service["fields"]
    assert "target" not in service
    assert set(fields) == {
        "device_id",
        "camera",
        "duration",
        "wake",
        "fullscreen",
        "lock",
    }
    assert fields["device_id"]["selector"]["device"]["multiple"] is True
    assert fields["device_id"]["selector"]["device"]["filter"] == [
        {"integration": DOMAIN}
    ]
    for key in ("camera", "lock"):
        assert fields[key]["selector"]["entity"]["filter"] == [{"domain": [key]}]
    assert fields["duration"]["default"] == 30
    assert fields["wake"]["default"] is True
    assert fields["fullscreen"]["default"] is False
    translations = await async_get_translations(lab.hass, "en", "services", [DOMAIN])
    prefix = f"component.{DOMAIN}.services.show_camera"
    assert translations[f"{prefix}.name"] == "Show camera"
    for key in fields:
        assert translations[f"{prefix}.fields.{key}.name"]
    await show(lab, client.device.id)
    confirm, _ = await receive(client)
    await client.confirm(confirm)
    assert not (await client.send("confirm", confirm_id=confirm))["success"]


async def test_multiple_explicit_tablets_skip_offline_and_old_deduplicate_no_unlock(
    lab, caplog
):
    first = await tablet(lab)
    second = await tablet(lab, "Office")
    await second.report(
        display_mode="Kiosk", screen_content="Screensaver", view_remote_updates=False
    )
    old = await lab.register("old")
    await old.subscribe()
    await old.report(**SCREEN)
    offline = await lab.register("offline")
    lock_calls = []

    async def record(call):
        lock_calls.append(call)

    for action in ("lock", "unlock", "open"):
        lab.hass.services.async_register("lock", action, record)
    options = {"lock": LOCK, "wake": False, "fullscreen": True, "duration": 300}
    ids = [c.device.id for c in (offline, first, old, second, first)]
    await show(lab, ids, **options)
    assert "Skipped 2 of 4" in caplog.text
    pending = [await receive(client, **options) for client in (first, second)]
    assert len({v for pair in pending for v in pair}) == 4
    assert not (await second.send("confirm", confirm_id=pending[0][0]))["success"]
    for client, (confirm, _) in zip((first, second), pending, strict=True):
        await client.confirm(confirm)
        assert not lab.view.runtime_data.channels[client.install].pending
    assert not lab.view.runtime_data.channels[old.install].pending
    with pytest.raises(HomeAssistantError):
        await show(lab, [offline.device.id, old.device.id])
    assert not lock_calls
    assert lab.hass.states.get(LOCK).state == "locked"


async def test_schema_accepts_only_explicit_devices_and_strict_fields(lab):
    client = await tablet(lab)
    for options in (
        {"device_id": "all"},
        {"device_id": ""},
        {"device_id": []},
        {"device_id": [client.device.id, "all"]},
        {"entity_id": "all"},
        {"area_id": "kitchen"},
        {"floor_id": "upstairs"},
        {"label_id": "everything"},
        {"target": {"device_id": client.device.id}},
        {"camera": "https://example.invalid"},
        {"camera": "camera.front?token=123"},
        {"camera": [CAMERA]},
        {"camera": "camera.a,camera.b"},
        {"camera": "image.photo"},
        {"lock": "switch.lock"},
        {"lock": [LOCK]},
        {"lock": None},
        {"lock": "all"},
        {"unlock": True},
        {"url": "https://example.invalid"},
        {"muted": False},
        {"issued_at": 0},
        {"request_id": "0" * 32},
        {"duration": 4},
        {"duration": 301},
        {"duration": True},
        {"duration": 30.5},
        {"duration": "30"},
        {"wake": 1},
        {"fullscreen": "true"},
    ):
        with pytest.raises(p.Invalid):
            await show(lab, client.device.id, **options)
    for options in (
        {"camera": "camera.unknown"},
        {"lock": "lock.unknown"},
        {"device_id": "0" * 32},
    ):
        with pytest.raises(HomeAssistantError):
            await show(lab, client.device.id, **options)
    for options in ({}, {"camera": CAMERA}, {"device_id": client.device.id}):
        with pytest.raises(p.Invalid):
            await lab.hass.services.async_call(
                DOMAIN, "show_camera", options, blocking=True
            )
    assert not lab.view.runtime_data.channels[client.install].pending
    await show(lab, [client.device.id], duration=5)
    confirm, _ = await receive(client, duration=5)
    await client.confirm(confirm)


async def test_capability_is_per_signed_android_tablet_subscription_only(lab):
    await lab.setup()
    client = Client(lab, "Tablet", "Lab", "Test")
    await client.connect()
    assert FEATURE in (await client.send("challenge"))["result"]["features"]
    response = await client.open(enroll=True, subscribe=True, camera_popup_v1=True)
    assert not response["success"] and not lab.view.subentries
    assert (await client.open(enroll=True))["success"]
    for fields in (
        {"subscribe": False},
        {"phone_sensors_v2": True},
        {FEATURE: None},
        {FEATURE: False},
        {FEATURE: "true"},
        {FEATURE: 1},
    ):
        assert not (await client.open(**{"subscribe": True, FEATURE: True, **fields}))[
            "success"
        ]
    ios = Client(lab, "iPad", "iOS", "Test")
    ios.metadata["platform"] = "iOS"
    assert (await ios.open(enroll=True))["success"]
    assert not (await ios.open(subscribe=True, camera_popup_v1=True))["success"]
    lab.hass.states.async_set(CAMERA, "idle")
    await client.subscribe(camera_popup_v1=True)
    await client.report(display_mode="Phone", screen_content="Dashboard")
    with pytest.raises(HomeAssistantError):
        await show(lab, client.device.id)
    assert not (await client.open(subscribe=True, camera_popup_v1=True))["success"]


async def test_recheck_sender_and_recipient_permissions_before_confirmation(
    lab, monkeypatch
):
    client = await tablet(lab)
    hass = lab.hass
    recipient = await hass.auth.async_get_owner()
    sender = await hass.auth.async_create_user("Caller", group_ids=[GROUP_ID_USER])
    screen = client.entities()["screen_content"]
    forbidden = set()
    permission_type = AbstractPermissions
    check = permission_type.check_entity

    def restricted(self, entity_id, policy):
        if (id(self), entity_id, policy) in forbidden:
            return False
        return check(self, entity_id, policy)

    monkeypatch.setattr(permission_type, "check_entity", restricted)
    for actor, entity_id, permission in (
        (sender, screen, POLICY_CONTROL),
        (sender, CAMERA, POLICY_READ),
        (sender, LOCK, POLICY_READ),
        (sender, LOCK, POLICY_CONTROL),
        (recipient, CAMERA, POLICY_READ),
        (recipient, LOCK, POLICY_READ),
        (recipient, LOCK, POLICY_CONTROL),
    ):
        await show(lab, client.device.id, user=sender, lock=LOCK)
        confirm, _ = await receive(client, lock=LOCK)
        forbidden.add((id(actor.permissions), entity_id, permission))
        assert not (await client.send("confirm", confirm_id=confirm))["success"]
        with pytest.raises(Unauthorized):
            await show(lab, client.device.id, user=sender, lock=LOCK)
        if actor is recipient:
            with pytest.raises(Unauthorized):
                await show(lab, client.device.id, lock=LOCK)
        if entity_id == LOCK:
            await show(lab, client.device.id, user=sender)
            await client.receipt()
        forbidden.clear()
        assert not (await client.send("confirm", confirm_id=confirm))["success"]
    assert not lab.view.runtime_data.channels[client.install].pending


async def test_no_reuse_after_revoked_status_disablement_or_session_replacement(lab):
    client = await tablet(lab)
    device_id = client.device.id
    await show(lab, device_id)
    confirm, _ = await receive(client)
    await client.subscribe(camera_popup_v1=True)
    assert not (await client.send("confirm", confirm_id=confirm))["success"]
    with pytest.raises(HomeAssistantError):
        await show(lab, device_id)
    # A different signed socket must not grant this subscriber remote display.
    other = Client(lab, "Tablet", "Lab", "Test", key=client.key)
    assert (await other.open())["success"]
    assert not (await other.send(
        "report", status={**SCREEN, "last_check_in": dt_util.utcnow().isoformat()}
    ))["success"]
    with pytest.raises(HomeAssistantError):
        await show(lab, device_id)
    await client.report(**SCREEN)
    await show(lab, device_id)
    confirm, _ = await receive(client)
    assert (await client.send("report", status=None))["success"]
    with pytest.raises(HomeAssistantError):
        await show(lab, device_id)
    await client.report(**SCREEN)
    assert not (await client.send("confirm", confirm_id=confirm))["success"]
    await show(lab, device_id)
    confirm, _ = await receive(client)
    await client.disable("screen_content")
    assert not (await client.send("confirm", confirm_id=confirm))["success"]
    with pytest.raises(HomeAssistantError):
        await show(lab, device_id)


async def test_receipt_expiry_and_unavailable_camera_or_lock(lab, monkeypatch):
    from custom_components.smartqasa_view import transport

    client = await tablet(lab)
    for entity_id, state in ((LOCK, "locked"), (CAMERA, "streaming")):
        await show(lab, client.device.id, lock=LOCK)
        confirm, _ = await receive(client, lock=LOCK)
        lab.hass.states.async_set(entity_id, "unavailable")
        assert not (await client.send("confirm", confirm_id=confirm))["success"]
        with pytest.raises(HomeAssistantError):
            await show(lab, client.device.id, lock=LOCK)
        lab.hass.states.async_set(entity_id, state)
    assert transport.RECEIPT_SECONDS == 10
    monkeypatch.setattr(transport, "RECEIPT_SECONDS", 0)
    await show(lab, client.device.id)
    confirm, _ = await receive(client)
    await settle(lab.hass)
    assert not (await client.send("confirm", confirm_id=confirm))["success"]
    now = dt_util.utcnow()
    monkeypatch.setattr(dt_util, "utcnow", lambda: now + timedelta(minutes=8))
    with pytest.raises(HomeAssistantError):
        await show(lab, client.device.id)
