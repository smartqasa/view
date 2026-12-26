"""Exercise the packaged component with Home Assistant's own registries and services."""

import asyncio
import re
import time
from datetime import timedelta

import pytest
from conftest import DOMAIN, run_core, settle
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio


MANAGED = {
    "display_mode": "Kiosk",
    "view_installed": "0.1.0-beta.4",
    "view_latest": "0.1.0-beta.5",
    "view_available": True,
    "view_channel": "Beta",
    "view_overnight": False,
    "view_remote_updates": True,
    "view_update_status": "Update available",
    "view_remote_maintenance": True,
}


async def test_native_actions_target_only_selected_registration(lab):
    other = await lab.register("phone")
    kiosk = await lab.register("tablet")
    await other.subscribe()
    await other.report(display_mode="Phone", volume_media=35, view_installed="0.1.0-beta.5")
    await kiosk.subscribe()
    await kiosk.report(
        **MANAGED,
        brightness=62,
        volume_media=40,
        volume_alarm=80,
        keep_awake=True,
        browser_recovery=False,
        screen_content="Dashboard",
        saver_minutes=10,
    )
    assert other.row.title != kiosk.row.title
    assert set(other.controls()) == {"push_connected", "volume_media", "find_phone", "stop_ring"}
    assert other.state("volume_media").state == "unavailable"
    await other.call("volume_media", "set_value", value=42)
    assert kiosk.state("brightness").state == "62"
    assert kiosk.state("view_channel").state == "Beta"
    assert kiosk.state("keep_awake").state == "on"
    assert kiosk.state("update_view").state == "on"
    assert kiosk.state("update_view").attributes["installed_version"] == "0.1.0-beta.4"
    assert {"restart", "clear_cache", "reboot"} <= kiosk.controls().keys()
    seen = set()
    for key, action, args, expected in [
        ("brightness", "set_value", {"value": 0}, {"command": "brightness", "value": 0}),
        (
            "volume_media",
            "set_value",
            {"value": 55},
            {"command": "volume", "channel": "media", "value": 55},
        ),
        (
            "volume_alarm",
            "set_value",
            {"value": 100},
            {"command": "volume", "channel": "alarm", "value": 100},
        ),
        ("browser_recovery", "turn_on", {}, {"command": "browser_recovery", "value": 1}),
        ("keep_awake", "turn_off", {}, {"command": "keep_awake", "value": 0}),
        ("screen_content", "select_option", {"option": "Blank"}, {"command": "screen_off"}),
        (
            "saver_minutes",
            "select_option",
            {"option": "30"},
            {"command": "saver_minutes", "value": 30},
        ),
        ("view_channel", "select_option", {"option": "Stable"}, {"command": "channel_stable"}),
        ("check_update", "press", {}, {"command": "check_update"}),
        ("update_view", "install", {}, {"command": "update_view"}),
        ("restart", "press", {}, {"command": "restart"}),
        ("clear_cache", "press", {}, {"command": "clear_cache"}),
        ("reboot", "press", {}, {"command": "reboot"}),
    ]:
        await kiosk.call(key, action, **args)
        msg = await kiosk.receipt()
        assert msg["message"] == "view_maintenance"
        command = msg["data"]
        request_id = command.pop("request_id")
        assert re.fullmatch("[a-zA-Z0-9_-]{8,80}", request_id) and request_id not in seen
        seen.add(request_id)
        assert abs(time.time() - command.pop("issued_at")) < 5
        assert command == expected
        if "value" in command:
            assert type(command["value"]) is int
    for key in ("find_phone", "stop_ring"):
        await kiosk.call(key, "press")
        assert await kiosk.receipt() == {"message": f"view_{key}"}
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(other.ws.receive_json(), 0.05)
    # Even a confirmed delivery on a delivery channel proves no change.
    assert kiosk.state("brightness").state == "62"
    assert kiosk.state("volume_media").state == "40"
    assert kiosk.state("keep_awake").state == "on"
    assert kiosk.state("update_view").state == "on"
    await kiosk.report(**MANAGED, brightness=0, volume_media=53, keep_awake=False)
    assert kiosk.state("brightness").state == "0"
    assert kiosk.state("volume_media").state == "53"
    assert kiosk.state("keep_awake").state == "off"


async def test_installation_lifecycle_and_revocation(lab):
    from conftest import Client
    from homeassistant.helpers import area_registry as ar

    await lab.setup()
    config = lab.hass.config_entries
    assert "mobile_app" not in lab.hass.config.components
    assert not lab.view.subentries
    flow = await config.flow.async_init(DOMAIN, context={"source": "user"})
    assert flow["type"] == "abort"
    a = await lab.register("one")
    b = await lab.register("two")
    await a.subscribe()
    await b.subscribe()
    assert a.row.title == "Office · " + a.device.id[-6:]
    assert b.row.title == "Office · " + b.device.id[-6:]
    await a.report(display_mode="Phone", battery_level=83, charging=False)
    device_id = a.device.id
    row = a.row.subentry_id
    ids = a.entities()
    assert a.device.config_entry_id == lab.view.entry_id
    assert a.device.config_subentry_id == row
    assert {("smartqasa_view", a.install)} == a.device.identifiers
    assert all(
        er.async_get(lab.hass).async_get(entity_id).device_id == device_id
        for entity_id in ids.values()
    )
    area = ar.async_get(lab.hass).async_create("Kitchen")
    dr.async_get(lab.hass).async_update_device(device_id, area_id=area.id, name_by_user="New name")
    await settle(lab.hass)
    assert a.row.title == "New name" and b.row.title == "Office"
    retry = await lab.register("retry", name="Ignored", key=a.key)
    assert retry.device.id == device_id and retry.entities() == ids and a.device.area_id == area.id
    assert len(lab.view.subentries) == 2
    await a.call("find_phone", "press")
    pending = (await a.ws.receive_json())["event"]
    config.async_remove_subentry(lab.view, row)
    await settle(lab.hass)
    for client in (a, retry):
        assert (await client.ws.receive_json())["event"] == {"kind": "revoked"}
        assert not (await client.send("report", status=None))["success"]
    assert not (await a.send("confirm", confirm_id=pending["hass_confirm_id"]))["success"]
    assert not a.entities() and not a.device and not lab.hass.states.get(ids["notify"])
    for enroll in (False, True):
        response = await retry.open(enroll=enroll)
        assert response["error"]["code"] == "revoked"
    assert len(lab.view.subentries) == 1 and b.state("push_connected").state == "on"
    new = await lab.register("new", name="New name")
    assert (
        new.install != a.install and new.device.id != device_id and not new.row.data.get("finder")
    )
    other = Client(lab, "unregistered", "new", "version")
    assert (await other.open())["error"]["code"] == "not_registered"
    await config.async_remove(lab.view.entry_id)
    await settle(lab.hass)
    assert not b.device and not new.device
    await lab.setup()
    assert not lab.view.subentries and (await b.open())["error"]["code"] == "not_registered"


async def test_device_page_delete_via_native_api(lab):
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(lab.hass, "config", {})
    device = await lab.register("test")
    await device.subscribe()
    owner = await lab.session.ws_connect("/api/websocket")
    async with owner:
        await owner.receive_json()
        await owner.send_json({"type": "auth", "access_token": lab.token})
        assert (await owner.receive_json())["type"] == "auth_ok"
        await owner.send_json(
            {"id": 1, "type": "config/device_registry/remove", "device_id": device.device.id}
        )
        result = await owner.receive_json()
        assert result["success"], result
    await settle(lab.hass)
    assert not lab.view.subentries and not device.device
    assert (await device.ws.receive_json())["event"] == {"kind": "revoked"}
    assert (await device.open(enroll=True))["error"]["code"] == "revoked"


async def test_real_restart_restores_only_identity_and_settings(release, tmp_path, unused_tcp_port):
    from conftest import Client

    async with run_core(release, tmp_path, unused_tcp_port) as first:
        tablet = await first.register("persist")
        await tablet.subscribe()
        await tablet.report(
            display_mode="Kiosk",
            volume_media=71,
            view_remote_maintenance=True,
            kiosk_protection=True,
            view_remote_kiosk_protection=True,
        )
        assert tablet.state("kiosk_protection").state == "on"
        install, key, row, device, ids = (
            tablet.install,
            tablet.key,
            tablet.row.subentry_id,
            tablet.device.id,
            tablet.entities(),
        )
        retired = await first.register("retired")
        first.hass.config_entries.async_remove_subentry(first.view, retired.row.subentry_id)
        await settle(first.hass)
    async with run_core(release, tmp_path, unused_tcp_port) as second:
        assert "maintenance" in second.view.subentries[row].data["control_groups"]
        assert len(dr.async_get(second.hass).devices) == 1
        client = Client(second, "reconnected", "model", "version", key=key)
        assert client.install == install and client.device.id == device and client.entities() == ids
        assert client.state("push_connected").state == "off"
        assert client.state("kiosk_protection").state == "unavailable"
        await client.subscribe()
        assert (
            client.state("restart").state == "unavailable"
            and client.state("volume_media").state == "unavailable"
            and client.state("kiosk_protection").state == "unavailable"
        )
        await client.report(display_mode="Kiosk", view_remote_maintenance=True, volume_media=32)
        assert (
            client.state("restart").state != "unavailable"
            and client.state("volume_media").state == "32"
            and client.state("kiosk_protection").state == "unavailable"
        )
        assert (await Client(second, "old", "model", "version", key=retired.key).open(enroll=True))[
            "error"
        ]["code"] == "revoked"


async def test_signed_enrollment_bound_to_challenge_and_account(lab):
    from conftest import Client
    from homeassistant.auth.const import GROUP_ID_USER

    await lab.setup()
    a = Client(lab, "device", "Model", "Test")
    b = Client(lab, "same login", "Model", "Test")
    await a.connect()
    await b.connect()
    nonce = (await a.send("challenge"))["result"]["nonce"]
    proof = a.proof(nonce, enroll=True)
    await b.send("challenge")
    assert not (await b.send("open", **proof))["success"]
    assert not (await a.send("open", **{**proof, "enroll": False}))["success"]
    assert not (await a.send("open", **proof))["success"]
    assert not lab.view.subentries
    for field, value in (
        ("signature", "x" * 200),
        ("public_key", "." * 124),
        ("platform", "Linux"),
        ("name", "x" * 81),
    ):
        nonce = (await a.send("challenge"))["result"]["nonce"]
        forged = {**a.proof(nonce, enroll=True), field: value}
        assert not (await a.send("open", **forged))["success"]
    assert not lab.view.subentries
    nonce = (await a.send("challenge"))["result"]["nonce"]
    proof = a.proof(nonce, enroll=True)
    assert (await a.send("open", **proof))["success"]
    assert not (await a.send("open", **proof))["success"]
    await a.subscribe()
    another = await lab.hass.auth.async_create_user("Other", group_ids=[GROUP_ID_USER])
    refresh = await lab.hass.auth.async_create_refresh_token(another, client_id="http://127.0.0.1/")
    b.token = lab.hass.auth.async_create_access_token(refresh)
    thief = Client(lab, "other", "model", "test", key=a.key)
    thief.token = b.token
    for enroll in (False, True):
        assert (await thief.open(enroll=enroll, subscribe=True))["error"][
            "code"
        ] == "not_authorized"
    assert not (await thief.send("report", status=None))["success"]
    assert a.state("push_connected").state == "on"
    assert len(lab.view.subentries) == 1


async def test_notifications_and_finder_are_separate_from_controls(lab):
    phone = await lab.register("personal")
    other = await lab.register("other")
    for client in (phone, other):
        await client.subscribe()
    for key in ("find_phone", "stop_ring"):
        await phone.call(key, "press")
        assert await phone.receipt() == {"message": "view_" + key}
    for value in ("view_capture_dashboard", "view_maintenance", "view_find_phone", "hello"):
        await phone.call("notify", "send_message", message=value, title="Notice")
        event = (await phone.ws.receive_json())["event"]
        confirm_id = event.pop("hass_confirm_id")
        assert event == {"kind": "notification", "message": value, "title": "Notice"}
        assert not (await other.send("confirm", confirm_id=confirm_id))["success"]
        await phone.confirm(confirm_id)
        assert not (await phone.send("confirm", confirm_id=confirm_id))["success"]
    assert phone.state("notify").state != "unknown"
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(other.ws.receive_json(), 0.06)
    await phone.ws.close()
    await settle(lab.hass)
    assert phone.state("notify").state == "unavailable"


async def test_location_and_diagnostics_are_independent(lab):
    client = await lab.register("phone")
    assert "tracker" not in client.entities()
    fix = {
        "latitude": 25.123,
        "longitude": -80.456,
        "accuracy": 17.5,
        "timestamp": dt_util.utcnow().isoformat(),
    }
    assert (await client.send("report", location=fix))["success"]
    await settle(lab.hass)
    tracker = client.state("tracker")
    assert tracker.attributes["latitude"] == 25.123 and tracker.attributes["longitude"] == -80.456
    assert tracker.attributes["gps_accuracy"] == 17.5
    assert "latitude" not in str(client.row.data)
    await client.report(display_mode="Phone", charging=False, battery_level=81, interactive=True)
    assert (
        client.state("diag_charging").state == "off"
        and client.state("diag_battery_level").state == "81"
    )
    assert (await client.send("report", status=None))["success"]
    await settle(lab.hass)
    assert (
        client.state("diag_battery_level").state == "unavailable"
        and client.state("tracker").attributes["latitude"] == 25.123
    )
    assert (await client.send("report", location=None))["success"]
    await settle(lab.hass)
    assert "latitude" not in client.state("tracker").attributes
    assert not (await client.send("report", location=fix))["success"]
    for key, bad in (
        ("latitude", 99),
        ("longitude", 182),
        ("accuracy", -1),
        ("accuracy", False),
        ("extra", "no"),
        ("timestamp", "bad"),
    ):
        assert not (
            await client.send(
                "report", location={**fix, "timestamp": dt_util.utcnow().isoformat(), key: bad}
            )
        )["success"]


@pytest.mark.parametrize(
    "bad",
    [
        {"battery_level": True},
        {"charging": 1},
        {"volume_alarm": -1},
        {"brightness": 101},
        {"saver_minutes": 4},
        {"view_update_status": "a" * 300},
        {"view_latest": None},
        {"screen_content": "Settings"},
        {"display_mode": "unknown"},
        {"sensitive": "do not retain"},
        {"last_check_in": "yesterday"},
    ],
)
async def test_reject_malformed_diagnostics(lab, bad):
    phone = await lab.register("no")
    result = await phone.send(
        "report",
        status={"display_mode": "Phone", "last_check_in": dt_util.utcnow().isoformat(), **bad},
    )
    assert result["error"]["code"] == "invalid_report"
    assert not any(key.startswith("diag_") for key in phone.entities())


async def test_phone_cancels_pending_commands_and_reentry_preserves_revocation(lab):
    client = await lab.register("kiosk")
    await client.subscribe()
    now = dt_util.utcnow()
    old = {
        **MANAGED,
        "last_check_in": now.isoformat(),
        "dashboard_capture": True,
        "brightness": 50,
        "volume_media": 11,
    }
    await client.report(**old)
    await client.call("restart", "press")
    receipt = (await client.ws.receive_json())["event"]["hass_confirm_id"]
    previous = lab.view.runtime_data.entities[client.install + "_restart"]
    await client.report(
        display_mode="Phone",
        view_remote_maintenance=True,
        dashboard_capture=True,
        brightness=70,
        volume_media=30,
    )
    for key in (
        "restart",
        "reboot",
        "capture_dashboard",
        "last_dashboard",
        "volume_media",
        "brightness",
        "view_channel",
        "update_view",
    ):
        assert client.state(key).state == "unavailable"
    await client.call("find_phone", "press")
    assert await client.receipt() == {"message": "view_find_phone"}
    assert not (await client.send("report", status=old))["success"]
    await client.report(display_mode="Kiosk")
    assert client.state("restart").state == "unavailable"
    with pytest.raises(HomeAssistantError):
        await previous.async_press()
    await client.report(**MANAGED)
    assert not (await client.send("confirm", confirm_id=receipt))["success"]
    assert client.state("restart").state != "unavailable"
    await client.report(display_mode="Kiosk")
    assert client.state("restart").state == "unavailable"
    await client.report(display_mode="Kiosk", view_remote_maintenance=True)
    lab.view.runtime_data.batches[client.install].last -= timedelta(minutes=8)
    with pytest.raises(HomeAssistantError):
        lab.view.runtime_data.entities[client.install + "_restart"].request()
    lab.view.runtime_data.schedule()
    await settle(lab.hass)
    assert client.state("restart").state == "unavailable"


async def test_official_companion_and_legacy_registration_untouched_on_cutover(lab):
    """Exercise HA's real migration hook with a 0.2.2-style shortcut under View."""
    from types import MappingProxyType

    from homeassistant.config_entries import ConfigSubentry
    from homeassistant.setup import async_setup_component

    hass = lab.hass
    assert await async_setup_component(hass, "mobile_app", {})
    config = hass.config_entries
    devices = dr.async_get(hass)
    registry = er.async_get(hass)
    official = []
    for device_id, app_id in (
        ("companion", "io.homeassistant.companion.android"),
        ("legacy", "com.smartqasa.view"),
    ):
        async with lab.session.post(
            "/api/mobile_app/registrations",
            headers={"Authorization": "Bearer " + lab.token},
            json={
                "app_id": app_id,
                "app_name": "Application",
                "app_version": "0.1.0-beta.7",
                "device_id": device_id,
                "device_name": "Office",
                "manufacturer": "Google",
                "model": "Pixel Tablet",
                "os_name": "Android",
                "os_version": "17",
                "supports_encryption": False,
                "app_data": {"push_websocket_channel": True},
            },
        ) as response:
            assert response.status == 201
            hook = (await response.json())["webhook_id"]
        await settle(hass)
        async with lab.session.post(
            "/api/webhook/" + hook,
            json={
                "type": "register_sensor",
                "data": {
                    "type": "sensor",
                    "unique_id": "battery_level",
                    "name": "Battery level",
                    "state": 80,
                },
            },
        ) as response:
            assert (await response.json())["success"]
        await settle(hass)
        entry = config.async_entry_for_domain_unique_id("mobile_app", f"{app_id}-{device_id}")
        device = devices.async_get_device_by_identifier(("mobile_app", device_id), entry.entry_id)
        official.append(
            (
                entry,
                dict(entry.data),
                device,
                list(er.async_entries_for_device(registry, device.id)),
            )
        )
    await lab.setup()
    assert not lab.view.subentries
    assert await config.async_unload(lab.view.entry_id)
    config.async_update_entry(lab.view, version=1)
    legacy = official[1][0]
    old = ConfigSubentry(
        subentry_type="registration",
        unique_id=legacy.entry_id,
        title="Office",
        data=MappingProxyType({"default_title": "Office", "maintenance": True}),
    )
    config.async_add_subentry(lab.view, old)
    registry.async_get_or_create(
        "button",
        DOMAIN,
        legacy.entry_id + "_restart",
        config_entry=lab.view,
        config_subentry_id=old.subentry_id,
        device_id=official[1][2].id,
    )
    assert await config.async_setup(lab.view.entry_id)
    await settle(hass)
    assert lab.view.version == 2 and not lab.view.subentries
    assert not er.async_entries_for_config_entry(registry, lab.view.entry_id)
    assert len(devices.devices) == 2
    own = await lab.register("view", name="Office")
    assert len(devices.devices) == 3 and len(lab.view.subentries) == 1
    assert own.device.config_entry_id == lab.view.entry_id and not own.row.data.get("maintenance")
    await config.async_remove(lab.view.entry_id)
    await settle(hass)
    assert len(devices.devices) == 2
    for entry, original, device, entities in official:
        assert config.async_get_entry(entry.entry_id).data == original
        assert devices.async_get(device.id) == device
        assert {e.domain for e in entities} >= {"device_tracker", "notify", "sensor"}
        assert all(registry.async_get(e.entity_id) == e for e in entities)


async def test_disabled_diagnostic_and_disabled_device_block_commands(lab):
    k = await lab.register("managed")
    await k.subscribe()
    await k.report(**MANAGED, brightness=66)
    assert k.state("restart").state != "unavailable"
    registry = er.async_get(lab.hass)
    registry.async_update_entity(
        k.entities()["diag_view_remote_maintenance"], disabled_by=er.RegistryEntryDisabler.USER
    )
    await settle(lab.hass)
    assert k.state("restart").state == "unavailable"
    with pytest.raises(HomeAssistantError):
        lab.view.runtime_data.entities[k.install + "_restart"].request()
    device_id = k.device.id
    dr.async_get(lab.hass).async_update_device(device_id, disabled_by=dr.DeviceEntryDisabler.USER)
    await settle(lab.hass)
    assert (await k.ws.receive_json())["event"] == {"kind": "unavailable"}
    assert (await k.open(subscribe=True))["error"]["code"] == "not_authorized"


async def test_subscription_rotation_does_not_let_report_socket_control(lab):
    from conftest import Client

    phone = await lab.register("one")
    await phone.subscribe()
    reporter = Client(lab, "same", "Model", "Version", phone.key)
    assert (await reporter.open())["success"]
    await reporter.report(display_mode="Kiosk", brightness=65)
    await phone.call("brightness", "set_value", value=90)
    event = (await phone.ws.receive_json())["event"]
    assert not (await reporter.send("confirm", confirm_id=event["hass_confirm_id"]))["success"]
    await phone.confirm(event["hass_confirm_id"])
    assert phone.state("brightness").state == "65"
    assert (await reporter.send("report", status=None))["success"]
    await settle(lab.hass)
    assert phone.state("brightness").state == "unavailable"
    assert phone.state("push_connected").state == "on"
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    for client in (phone, reporter):
        assert (await client.ws.receive_json())["event"] == {"kind": "unavailable"}
        assert not (await client.send("report", status=None))["success"]


async def test_receipt_deadline_and_no_retries(lab, monkeypatch):
    client = await lab.register("one")
    await client.subscribe()
    monkeypatch.setattr("custom_components.smartqasa_view.transport.RECEIPT_SECONDS", 0.04)
    await client.call("notify", "send_message", message="Only once")
    event = (await client.ws.receive_json())["event"]
    await asyncio.sleep(0.06)
    assert not (await client.send("confirm", confirm_id=event["hass_confirm_id"]))["success"]
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(client.ws.receive_json(), 0.08)


async def test_non_admin_enrolls_but_cannot_delete_device_or_registration(lab):
    from homeassistant.auth.const import GROUP_ID_USER
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(lab.hass, "config", {})
    account = await lab.hass.auth.async_create_user("Shared tablet", group_ids=[GROUP_ID_USER])
    refresh = await lab.hass.auth.async_create_refresh_token(account, client_id="http://127.0.0.1/")
    lab.token = lab.hass.auth.async_create_access_token(refresh)
    client = await lab.register("tablet")
    assert client.row.data["owner"] == account.id
    for action in (
        {"type": "config/device_registry/remove", "device_id": client.device.id},
        {
            "type": "config_entries/subentries/delete",
            "entry_id": lab.view.entry_id,
            "subentry_id": client.row.subentry_id,
        },
    ):
        client.sequence += 1
        await client.ws.send_json({"id": client.sequence, **action})
        denied = await client.ws.receive_json()
        assert not denied["success"] and denied["error"]["code"] == "unauthorized"
    await client.report(display_mode="Phone", battery_level=42)
    assert client.state("diag_battery_level").state == "42"


async def test_wrong_key_and_missing_challenge(lab):
    from conftest import Client

    await lab.setup()
    client = Client(lab, "Phone", "Model", "Version")
    peer = Client(lab, "Phone", "Model", "Version")
    await client.connect()
    assert not (await client.send("open", **client.proof("a" * 64, enroll=True)))["success"]
    nonce = (await client.send("challenge"))["result"]["nonce"]
    own = client.proof(nonce, enroll=True)
    own["signature"] = peer.proof(nonce, enroll=True)["signature"]
    assert not (await client.send("open", **own))["success"]
    assert not (await client.send("report", status=None))["success"]
    assert not lab.view.subentries


async def test_no_grant_reuse_after_invalid_report(lab):
    device = await lab.register("kiosk")
    await device.subscribe()
    await device.report(display_mode="Kiosk", view_remote_maintenance=True, brightness=70)
    await device.call("restart", "press")
    receipt = (await device.ws.receive_json())["event"]["hass_confirm_id"]
    invalid = await device.send(
        "report",
        status={"last_check_in": dt_util.utcnow().isoformat(), "view_remote_maintenance": True},
    )
    assert invalid["error"]["code"] == "invalid_report"
    await settle(lab.hass)
    assert device.state("brightness").state == "unavailable"
    assert device.state("restart").state == "unavailable"
    await device.report(display_mode="Kiosk", view_remote_maintenance=True)
    assert not (await device.send("confirm", confirm_id=receipt))["success"]
    assert not (await device.send("report", status={"display_mode": "Phone", "brightness": -1}))[
        "success"
    ]
    await settle(lab.hass)
    assert device.state("restart").state == "unavailable"


async def test_duplicate_enrollment_and_simultaneous_reconnect(lab):
    from conftest import Client

    await lab.setup()
    a = Client(lab, "Shared", "Model", "Version")
    b = Client(lab, "Shared", "Model", "Version", key=a.key)
    results = await asyncio.gather(a.open(enroll=True), b.open(enroll=True))
    assert all(r["success"] for r in results)
    assert a.row == b.row and len(dr.async_get(lab.hass).devices) == 1
    await a.subscribe()
    await b.report(display_mode="Kiosk", brightness=55)
    assert a.state("brightness").state == "55"
    assert await lab.hass.config_entries.async_unload(lab.view.entry_id)
    lab.hass.config_entries.async_remove_subentry(lab.view, a.row.subentry_id)
    assert await lab.hass.config_entries.async_setup(lab.view.entry_id)
    await settle(lab.hass)
    assert (await b.open(enroll=True))["error"]["code"] == "revoked"
    assert not lab.view.subentries and not dr.async_get(lab.hass).devices


async def test_independent_archive_and_no_legacy_transport(release):
    import json

    component = release / "custom_components" / DOMAIN
    assert json.loads((component / "manifest.json").read_text())["dependencies"] == [
        "http",
        "tag",
        "websocket_api",
    ]
    assert not (component / "links.js").exists() and not (component / "mobile.py").exists()
    assert all(
        "homeassistant.components.mobile_app" not in p.read_text() for p in component.glob("*.py")
    )
