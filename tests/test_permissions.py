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
KIOSK = {"display_mode": "Kiosk", "view_remote_updates": False, "view_remote_maintenance": False}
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


async def test_exact_negotiation_and_no_upgrade_gap(lab):
    await lab.setup()
    client = Client(lab, "Test", "Tablet", "Test")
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
        result = await client.open(enroll=True, subscribe=True, permissions=invalid)
        assert result["error"]["code"] == "not_authorized"
    assert not (await client.open(enroll=True, permissions=ON))["success"]
    assert not lab.view.subentries
    assert (await client.open(enroll=True, subscribe=True, permissions=OFF))["success"]
    assert not {"find_phone", "stop_ring"} & client.controls().keys()
    await client.report(**ADMIN)
    assert client.state("restart").state != "unavailable"
    assert client.state("reboot").state == "unavailable"
    assert client.row.data.get("device_permissions") is True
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
    for key in ("find_phone", "restart", "capture_dashboard"):
        assert tablet.state(key).state == "unavailable"
    await phone.call("find_phone", "press")
    assert await phone.receipt() == {"message": "view_find_phone"}
    assert (await phone.send("report", permissions=OFF))["success"]
    await settle(lab.hass)
    assert phone.state("stop_ring").state == "unavailable"
    await phone.call("notify", "send_message", message="view_find_phone")
    assert (await phone.receipt("notification"))["message"] == "view_find_phone"
    await silent(tablet)


async def test_grants_only_on_active_socket_and_no_legacy_downgrade(lab):
    client = await lab.register("legacy", version="0.1.0-beta.10")
    await client.subscribe()
    await client.report(**KIOSK)
    assert client.state("find_phone").state != "unavailable"
    assert client.state("reboot").state == "unavailable"
    await client.report(**ADMIN)
    assert client.state("reboot").state != "unavailable"
    assert not (await client.send("report", permissions=ON))["success"]
    await client.subscribe(permissions=OFF)
    assert client.state("find_phone").state == client.state("restart").state == "unavailable"
    reporter = Client(lab, "Test", "Tablet", "Test", client.key)
    assert (await reporter.open())["success"]
    assert not (await reporter.send("report", permissions=ON))["success"]
    await reporter.report(**ADMIN)
    assert client.state("restart").state == "unavailable"
    assert (await client.send("report", permissions=ON))["success"]
    await settle(lab.hass)
    assert client.state("reboot").state == "unavailable"
    await client.report(**ADMIN)
    assert client.state("reboot").state != "unavailable"
    await client.subscribe()
    await client.report(**ADMIN)
    assert client.state("reboot").state == client.state("find_phone").state == "unavailable"
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    await client.subscribe()
    await client.report(**ADMIN)
    assert client.state("reboot").state == client.state("find_phone").state == "unavailable"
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
    await client.report(**ADMIN)
    assert channel.grants_until == deadline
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
        receipt = (await client.ws.receive_json())["event"]["hass_confirm_id"]
        result = await client.send("report", **losing_access)
        if not result["success"]:
            assert result["error"]["code"] == "invalid_report"
        assert not channel.pending
        await client.report(**ADMIN)
        assert client.state(key).state == "unavailable"
        assert (await client.send("report", permissions=ON))["success"]
        assert not (await client.send("confirm", confirm_id=receipt))["success"]
        await settle(lab.hass)
    await client.call("find_phone", "press")
    old = (await client.ws.receive_json())["event"]["hass_confirm_id"]
    channel.grants_until = lab.hass.loop.time()
    for key in ("reboot", "find_phone", "stop_ring"):
        with pytest.raises(HomeAssistantError):
            lab.view.runtime_data.entities[f"{client.install}_{key}"].request()
    await client.report(**ADMIN)
    assert client.state("restart").state != "unavailable"
    assert client.state("find_phone").state == client.state("reboot").state == "unavailable"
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
    await client.report(**ADMIN)
    assert client.state("reboot").state == "unavailable"
    assert (await client.send("report", permissions=ON, status=status(**ADMIN)))["success"]
    await settle(lab.hass)
    assert client.state("reboot").state != "unavailable"
    await client.report(
        display_mode="Phone", view_remote_updates=True, view_remote_maintenance=True
    )
    assert client.state("restart").state == client.state("reboot").state == "unavailable"
    await client.report(**ADMIN)
    assert client.state("reboot").state == "unavailable"
    assert client.state("find_phone").state != "unavailable"
    await silent(client)


@pytest.mark.parametrize("previously_enabled", [False, True])
async def test_saved_false_becomes_native_disabled_once(lab, previously_enabled):
    """Model a never-enabled entity and a customized one removed by the old gear."""
    client = await lab.register("upgrading")
    registry = er.async_get(lab.hass)
    config = lab.hass.config_entries
    await client.subscribe()
    if previously_enabled:
        await client.report(**ADMIN)
        registry.async_update_entity(
            client.entities()["restart"],
            new_entity_id="button.my_restart",
            hidden_by=er.RegistryEntryHider.USER,
            name="Restart screen",
        )
        await settle(lab.hass)
    old = client.entities()
    device_id = client.device.id
    assert await config.async_unload(lab.view.entry_id)
    for key in OPTIONAL & old.keys():
        registry.async_remove(old[key])
    row = client.row
    config.async_update_subentry(
        lab.view,
        row,
        data={**row.data, "maintenance": False, "finder": False, "capture": False, "reboot": False},
    )
    assert await config.async_setup(lab.view.entry_id)
    await settle(lab.hass)
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    ids = client.entities()
    for key in OPTIONAL:
        assert registry.async_get(ids[key]).disabled_by == er.RegistryEntryDisabler.INTEGRATION
        assert client.state(key) is None
        assert not lab.view.runtime_data.entities[f"{client.install}_{key}"].linked
    if previously_enabled:
        assert ids == old and ids["restart"] == "button.my_restart"
        item = registry.async_get(ids["restart"])
        assert item.hidden_by == er.RegistryEntryHider.USER and item.name == "Restart screen"
    await client.report(display_mode="Phone")
    await client.report(**ADMIN)
    assert all(registry.async_get(ids[key]).disabled for key in OPTIONAL)
    await silent(client)
    for key in ("restart", "find_phone"):
        registry.async_update_entity(ids[key], disabled_by=None)
    assert await config.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    assert client.device.id == device_id and client.entities() == ids
    assert not registry.async_get(ids["restart"]).disabled
    assert not registry.async_get(ids["find_phone"]).disabled
    assert all(
        registry.async_get(ids[key]).disabled for key in OPTIONAL - {"restart", "find_phone"}
    )
    await silent(client)
    await client.call("restart", "press")
    assert (await client.receipt())["data"]["command"] == "restart"


async def test_native_entity_preferences_win_on_reload(lab):
    client = await lab.register("active")
    await client.subscribe(permissions=ON)
    await client.report(**ADMIN)
    registry = er.async_get(lab.hass)
    ids = client.entities()
    registry.async_update_entity(ids["stop_ring"], hidden_by=er.RegistryEntryHider.USER)
    await client.call("reboot", "press")
    event = (await client.ws.receive_json())["event"]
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
