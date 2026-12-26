"""Effective device permissions and automatic native controls on real Core."""

import asyncio
from datetime import timedelta

import pytest
from conftest import Client, settle
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
ON = {"finder": True, "reboot": True}
OFF = {"finder": False, "reboot": False}
KIOSK = {
    "display_mode": "Kiosk",
    "view_remote_updates": False,
    "view_remote_maintenance": False,
    "kiosk_protection": True,
    "view_remote_kiosk_protection": False,
    "kiosk_mode": True,
    "view_device_owner": True,
}
ADMIN = {**KIOSK, "view_remote_maintenance": True, "dashboard_capture": True}
OPTIONAL = {
    "find_phone",
    "stop_ring",
    "restart",
    "clear_cache",
    "reboot",
    "capture_dashboard",
    "last_dashboard",
}


def status(**data):
    return {**data, "last_check_in": dt_util.utcnow().isoformat()}


async def silent(client):
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(client.ws.receive_json(), 0.05)


async def test_subscriptions_require_exact_explicit_grants(lab):
    await lab.setup()
    client = Client(lab, "Test", "Tablet", "Test")
    assert not (await client.open(enroll=True, subscribe=True, permissions=OFF))["success"]
    assert not (await client.open(enroll=True, permissions=ON))["success"]
    assert not lab.view.subentries
    assert (await client.open(enroll=True))["success"]
    for invalid in (
        None,
        {},
        True,
        {"finder": True},
        {**ON, "extra": False},
        {**ON, "finder": 1},
        {**OFF, "reboot": "true"},
        {"find_phone": True, "reboot": False},
    ):
        result = await client.open(subscribe=True, permissions=invalid)
        assert result["error"]["code"] == "not_authorized"
    await client.subscribe(permissions=OFF)
    assert not {"find_phone", "stop_ring"} & client.controls().keys()
    await client.report(**ADMIN)
    assert client.state("restart").state != "unavailable"
    assert client.state("reboot").state == "unavailable"
    assert "device_permissions" not in client.row.data
    assert not {"permissions", "finder", "reboot"} & client.row.data.keys()
    await silent(client)


async def test_phone_and_play_kiosk_permissions_are_independent_of_managed(lab):
    phone = await lab.register("personal")
    tablet = await lab.register("kiosk")
    for client in (phone, tablet):
        await client.subscribe(permissions={"finder": True, "reboot": False})
    await phone.report(display_mode="Phone", dashboard_capture=False, view_remote_maintenance=False)
    await tablet.report(display_mode="Kiosk", dashboard_capture=True, view_remote_maintenance=True)
    assert set(phone.controls()) == {"push_connected", "find_phone", "stop_ring"}
    assert OPTIONAL - set(tablet.controls()) == {"reboot"}
    for client in (phone, tablet):
        assert not set(client.controls()) & {"view_channel", "check_update", "kiosk_protection"}
        assert client.state("find_phone").state != "unavailable"
    assert (await tablet.send("report", status=None, permissions=OFF))["success"]
    assert (await phone.send("report", status=None))["success"]
    await settle(lab.hass)
    assert tablet.state("find_phone") is None
    for key in ("restart", "capture_dashboard"):
        assert tablet.state(key).state == "unavailable"
    assert phone.state("find_phone").state == "unavailable"
    assert (await phone.send("report", permissions={"finder": True, "reboot": False}))["success"]
    await settle(lab.hass)
    await phone.call("find_phone", "press")
    assert await phone.receipt() == {"message": "view_find_phone"}
    assert (await phone.send("report", permissions=OFF))["success"]
    await settle(lab.hass)
    assert phone.state("stop_ring") is None
    await phone.call("notify", "send_message", message="view_find_phone")
    assert (await phone.receipt("notification"))["message"] == "view_find_phone"
    await silent(tablet)


@pytest.mark.parametrize(
    "missing", ["app_version", "permissions", "notifications_v1", "notifications_v2"]
)
async def test_missing_subscription_fields_fail_closed(lab, missing):
    client = await lab.register("testing", version="0.1.3-beta.3")
    await client.connect()
    nonce = (await client.raw("challenge"))["result"]["nonce"]
    request = dict(client.proof(nonce, subscribe=True), permissions=ON,
                   app_version="0.1.3-beta.3", notifications_v1=True, notifications_v2=True)
    del request[missing]
    assert not (await client.raw("open", **request))["success"]
    assert client.install not in lab.view.runtime_data.channels
    assert not OPTIONAL & client.controls().keys()


async def test_grants_only_on_active_socket_and_current_status(lab):
    client = await lab.register("tablet", version="0.1.3-beta.3")
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    assert client.state("reboot").state != "unavailable"
    reporter = Client(lab, "Test", "Tablet", "0.1.3-beta.3", client.key)
    assert (await reporter.open())["success"]
    assert not (await reporter.send("report", permissions=ON))["success"]
    assert not (await reporter.send("report", status=status(**ADMIN)))["success"]
    assert client.state("reboot").state != "unavailable"
    assert not (await client.raw("report", status=status(**ADMIN)))["success"]
    await settle(lab.hass)
    for key in ("reboot", "find_phone", "restart", "capture_dashboard"):
        assert client.state(key).state == "unavailable"
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    await client.subscribe(permissions=OFF)
    await client.report(**ADMIN)
    assert client.state("reboot").state == "unavailable"
    assert client.state("find_phone") is None
    await silent(client)


async def test_incomplete_kiosk_state_never_grants_owner_or_mode_commands(lab):
    client = await lab.register("managed", version="0.1.3-beta.3")
    await client.subscribe(permissions=ON)
    values = {
        **ADMIN,
        "view_remote_kiosk_protection": True,
        "view_installed": "0.1.3-beta.3",
        "view_remote_updates": True,
    }
    await client.report(**values)
    for key in ("kiosk_protection", "reboot", "check_update"):
        assert client.state(key).state != "unavailable"
    del values["kiosk_mode"], values["view_device_owner"]
    assert (await client.raw("report", status=status(**values), permissions=ON))["success"]
    await settle(lab.hass)
    assert client.state("restart").state != "unavailable"
    assert client.state("find_phone").state != "unavailable"
    for key in ("kiosk_protection", "reboot", "check_update"):
        assert client.state(key).state == "unavailable"
    # A real standard kiosk reports app mode separately from Android lock task.
    await client.report(**{**values, "kiosk_protection": False,
                           "kiosk_mode": True, "view_device_owner": False})
    assert client.state("kiosk_protection").state == "on"
    assert client.state("reboot").state == client.state("check_update").state == "unavailable"
    # Dashboard recovery can only offer a maintenance command.
    await client.report(display_mode="Kiosk", view_remote_maintenance=True)
    assert client.state("restart").state != "unavailable"
    assert client.state("reboot").state == client.state("check_update").state == "unavailable"
    await silent(client)


async def test_phone_subscription_cannot_elevate_via_kiosk_snapshot(lab):
    client = await lab.register("phone")
    await client.subscribe(phone_sensors_v2=True, permissions=ON)
    await client.report(**ADMIN)
    assert not lab.view.runtime_data.report(client.row).admin_ready
    for key in ("restart", "capture_dashboard", "reboot"):
        assert client.state(key).state == "unavailable"
    assert "kiosk_protection" not in client.entities()
    assert not (await client.send("apk_state", enabled=True))["success"]
    await silent(client)


async def test_revocation_expiry_and_failed_reports_cancel_deliveries(lab):
    client = await lab.register("managed")
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    channel = lab.view.runtime_data.channels[client.install]
    remaining = channel.grants_until - lab.hass.loop.time()
    assert 400 < remaining <= 420
    deadline = channel.grants_until
    assert (await client.send("report", location=None))["success"]
    assert channel.grants_until == deadline
    await client.report(**ADMIN)
    assert channel.grants_until > deadline
    for key, losing_access in [
        ("find_phone", {"permissions": OFF}),
        ("reboot", {"permissions": None}),
        ("find_phone", {"permissions": {"finder": 1, "reboot": True}}),
        ("reboot", {"permissions": OFF, "location": {}}),
        ("reboot", {"status": status(display_mode="Phone")}),
        ("reboot", {"status": None}),
        ("reboot", {"status": status(display_mode="Kiosk", view_remote_maintenance=True)}),
        ("reboot", {"status": {"display_mode": "Kiosk"}}),
    ]:
        await client.call(key, "press")
        receipt = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]["hass_confirm_id"]
        result = await client.send("report", **losing_access)
        if not result["success"]:
            assert result["error"]["code"] == "invalid_report"
        assert not channel.pending
        await settle(lab.hass)
        if losing_access == {"permissions": OFF}:
            assert client.state(key) is None
        else:
            assert client.state(key).state == "unavailable"
        assert not (await client.send("confirm", confirm_id=receipt))["success"]
        assert (await client.send("report", permissions=ON, status=status(**ADMIN)))["success"]
        await settle(lab.hass)
    await client.call("find_phone", "press")
    old = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]["hass_confirm_id"]
    channel.grants_until = lab.hass.loop.time()
    for key in ("reboot", "find_phone", "stop_ring"):
        with pytest.raises(HomeAssistantError):
            lab.view.runtime_data.entities[f"{client.install}_{key}"].request()
    assert (await client.send("report", permissions=OFF, status=status(**ADMIN)))["success"]
    await settle(lab.hass)
    assert client.state("restart").state != "unavailable"
    assert client.state("find_phone") is None and client.state("reboot").state == "unavailable"
    assert (await client.send("report", permissions=ON))["success"]
    assert not (await client.send("confirm", confirm_id=old))["success"]
    lab.view.runtime_data.batches[client.install].last -= timedelta(minutes=8)
    lab.view.runtime_data.schedule()
    await settle(lab.hass)
    assert client.state("restart").state == client.state("reboot").state == "unavailable"
    assert client.state("find_phone").state != "unavailable"
    await client.ws.close()
    await settle(lab.hass)
    assert client.state("find_phone").state == "unavailable"


async def test_bulk_press_does_not_pick_up_new_buttons(lab):
    from homeassistant.helpers import area_registry as ar
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers.script import Script

    client = await lab.register("managed")
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    area = ar.async_get(lab.hass).async_create("Kitchen")
    dr.async_get(lab.hass).async_update_device(client.device.id, area_id=area.id)
    await settle(lab.hass)
    for target in ({"device_id": client.device.id}, {"area_id": area.id}, {"entity_id": "all"}):
        with pytest.raises(HomeAssistantError):
            await lab.hass.services.async_call("button", "press", target, blocking=True)
    await silent(client)
    await lab.hass.services.async_call(
        "button",
        "press",
        {"entity_id": [client.entities()["restart"]]},
        blocking=True,
        context=Context(parent_id="automation"),
    )
    assert (await client.receipt())["data"]["command"] == "restart"
    script = Script(
        lab.hass,
        [{"action": "button.press", "target": {"entity_id": client.entities()["stop_ring"]}}],
        "Stop alarm",
        "script",
    )
    await script.async_run(context=Context())
    assert await client.receipt() == {"message": "view_stop_ring"}
    await silent(client)


async def test_pre_subscription_status_and_phone_do_not_authorize_reboot(lab):
    client = await lab.register("managed")
    await client.subscribe(permissions=ON)
    await client.report(
        **ADMIN, last_check_in=(dt_util.utcnow() - timedelta(minutes=2)).isoformat()
    )
    assert client.state("restart").state == client.state("reboot").state == "unavailable"
    assert (await client.send("report", status=status(**ADMIN),
                              permissions={"finder": True, "reboot": False}))["success"]
    await settle(lab.hass)
    assert client.state("reboot").state == "unavailable"
    assert (await client.send("report", permissions=ON, status=status(**ADMIN)))["success"]
    await settle(lab.hass)
    assert client.state("reboot").state != "unavailable"
    await client.report(
        display_mode="Phone", view_remote_updates=True, view_remote_maintenance=True
    )
    assert client.state("restart").state == client.state("reboot").state == "unavailable"
    assert (await client.send("report", status=status(**ADMIN),
                              permissions={"finder": True, "reboot": False}))["success"]
    await settle(lab.hass)
    assert client.state("reboot").state == "unavailable"
    assert client.state("find_phone").state != "unavailable"
    await silent(client)


@pytest.mark.parametrize("flag", ["maintenance", "capture", "finder", "reboot"])
async def test_retired_registration_settings_never_become_active(lab, flag):
    client = await lab.register("old")
    config = lab.hass.config_entries
    ids, device, row = client.entities(), client.device.id, client.row
    assert await config.async_unload(lab.view.entry_id)
    saved = {**row.data, flag: False}
    config.async_update_subentry(lab.view, row, data=saved)
    assert await config.async_setup(lab.view.entry_id)
    await settle(lab.hass)
    assert not (await client.open(subscribe=True, permissions=ON))["success"]
    assert not (await client.open(enroll=True))["success"]
    assert client.install not in lab.view.runtime_data.channels
    assert client.device.id == device and client.entities() == ids
    assert client.row.data == saved
    assert not OPTIONAL & client.controls().keys()


async def test_native_entity_preferences_win_on_reload(lab):
    client = await lab.register("active")
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    registry = er.async_get(lab.hass)
    ids = client.entities()
    registry.async_update_entity(ids["stop_ring"], hidden_by=er.RegistryEntryHider.USER)
    await client.call("reboot", "press")
    event = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]
    await client.disable("reboot")
    assert not (await client.send("confirm", confirm_id=event["hass_confirm_id"]))["success"]
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    assert client.entities() == ids
    assert registry.async_get(ids["reboot"]).disabled_by == er.RegistryEntryDisabler.USER
    assert registry.async_get(ids["stop_ring"]).hidden_by == er.RegistryEntryHider.USER
    assert client.state("reboot") is None and client.state("stop_ring").state != "unavailable"
    await silent(client)


async def test_separate_grants_and_reboot_without_maintenance(lab):
    tablet = await lab.register("managed")
    await tablet.subscribe(permissions=OFF)
    await tablet.report(**KIOSK, dashboard_capture=True)
    assert tablet.state("capture_dashboard").state != "unavailable"
    assert not {"find_phone", "stop_ring"} & tablet.controls().keys()
    for key in ("restart", "clear_cache", "reboot", "check_update"):
        assert tablet.state(key).state == "unavailable"
    assert (await tablet.send("report", permissions=ON))["success"]
    await settle(lab.hass)
    for key in ("find_phone", "stop_ring", "reboot"):
        assert tablet.state(key).state != "unavailable"
        await tablet.call(key, "press")
        delivery = await tablet.receipt()
        if key == "reboot":
            assert delivery["data"]["command"] == key
        else:
            assert delivery == {"message": "view_" + key}
    assert tablet.state("restart").state == "unavailable"
    assert (await tablet.send("report", permissions=None))["success"]
    await settle(lab.hass)
    assert tablet.state("reboot").state == tablet.state("find_phone").state == "unavailable"
