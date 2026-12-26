"""The native battery pair retains readings, never authorizations."""

from datetime import timedelta

import pytest
from conftest import Client, run_core, settle
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
OFF = {"finder": False, "reboot": False}
ON = {"finder": True, "reboot": True}
LEVEL, FLAG = "diag_battery_level", "diag_charging"
PAUSE = {"permissions": OFF, "status": None, "retain_battery": True}


def check(client, level, charging, when):
    battery = client.state(LEVEL)
    flag = client.state(FLAG)
    assert battery.state == str(level) and flag.state == ("on" if charging else "off")
    assert battery.attributes["device_class"] == "battery"
    assert battery.attributes["unit_of_measurement"] == "%"
    assert flag.attributes["device_class"] == "battery_charging"
    assert battery.attributes["reported_at"] == flag.attributes["reported_at"] == when
    for key in (LEVEL, FLAG):
        item = er.async_get(client.lab.hass).async_get(client.entities()[key])
        assert item.device_id == client.device.id and not item.disabled


def withdrawn(client):
    for key in (LEVEL, FLAG):
        assert client.state(key).state == "unavailable"
        assert "reported_at" not in client.state(key).attributes
    assert "battery_restore" not in client.row.data


@pytest.mark.parametrize("mode", ["Phone", "Kiosk"])
async def test_battery_outlives_authority_and_updates_at_both_limits(lab, mode):
    client = await lab.register(mode, version="0.1.0-beta.11")
    await client.subscribe(permissions=ON)
    sent = dt_util.utcnow().isoformat()
    await client.report(
        display_mode=mode,
        battery_level=0,
        charging=True,
        last_check_in=sent,
        brightness=56,
        dashboard_capture=True,
        view_installed="0.1.0-beta.11",
        view_remote_maintenance=True,
        view_remote_updates=True,
        **({
            "kiosk_protection": True,
            "view_remote_kiosk_protection": True,
            "kiosk_mode": True,
            "view_device_owner": True,
        } if mode == "Kiosk" else {}),
    )
    check(client, 0, True, sent)
    ids = client.entities()
    fleet = lab.view.runtime_data
    if mode == "Kiosk":
        assert client.state("kiosk_protection").state == "on"
        assert client.state("reboot").state != "unavailable"
    fleet.batches[client.install].last -= timedelta(minutes=8)
    fleet.channels[client.install].grants_until = lab.hass.loop.time()
    fleet.schedule()
    await settle(lab.hass)
    check(client, 0, True, sent)
    assert client.state("push_connected").state == "on"
    assert client.state("diag_last_check_in").state != "unavailable"
    for key in (
        "diag_brightness",
        "diag_view_installed",
        "diag_display_mode",
        "brightness",
        "find_phone",
    ):
        assert client.state(key).state == "unavailable"
    if mode == "Kiosk":
        for key in ("restart", "capture_dashboard", "reboot", "kiosk_protection"):
            assert client.state(key).state == "unavailable"
    await client.ws.close()
    await settle(lab.hass)
    check(client, 0, True, sent)
    assert client.state("push_connected").state == "off"
    await client.subscribe(permissions=OFF, app_version="0.2.0")
    assert (await client.send("report", **PAUSE))["success"]
    await settle(lab.hass)
    check(client, 0, True, sent)
    assert client.state("diag_last_check_in").state == "unavailable"
    assert client.device.sw_version == "Android 17 · View 0.2.0"
    changed = lab.view.modified_at
    later = dt_util.utcnow().isoformat()
    await client.report(display_mode=mode, battery_level=100, charging=False, last_check_in=later)
    check(client, 100, False, later)
    assert client.entities() == ids and lab.view.modified_at == changed
    await client.report(display_mode=mode, battery_level=91)
    assert client.state(LEVEL).state == "91" and client.state(FLAG).state == "unavailable"
    await client.report(display_mode=mode)
    withdrawn(client)


async def test_background_reconnect_withdrawal_and_restoration(release, tmp_path, unused_tcp_port):
    async with run_core(release, tmp_path, unused_tcp_port) as first:
        a = await first.register("a", name="Same", version="0.1.0-internal.4")
        b = await first.register("b", name="Same", version="0.1.0-internal.1")
        sent = dt_util.utcnow().isoformat()
        report = {
            "display_mode": "Phone",
            "battery_level": 37,
            "charging": False,
            "last_check_in": sent,
        }
        await a.subscribe(permissions=OFF)
        await a.report(**report)
        await b.subscribe(permissions=OFF)
        await b.report(display_mode="Kiosk", battery_level=88, charging=True, last_check_in=sent)
        await a.subscribe(permissions=OFF)
        assert (await a.send("report", **PAUSE))["success"]
        assert (await a.send("report", permissions=OFF))["success"]
        await settle(first.hass)
        ids = a.entities(), b.entities()
        assert await first.hass.config_entries.async_reload(first.view.entry_id)
        await settle(first.hass)
        check(a, 37, False, sent)
        check(b, 88, True, sent)
        # A state change from outside the protocol must not be persisted as a View reading.
        first.hass.states.async_set(a.entities()[LEVEL], "99")
    async with run_core(release, tmp_path, unused_tcp_port) as second:
        phone = Client(second, "Same", "Model", "0.1.0-internal.4", a.key)
        kiosk = Client(second, "Same", "Model", "0.1.0-internal.1", b.key)
        check(phone, 37, False, sent)
        check(kiosk, 88, True, sent)
        assert (phone.entities(), kiosk.entities()) == ids
        assert phone.state("diag_last_check_in").state == "unavailable"
        assert phone.state("push_connected").state == "off"
        assert not second.view.runtime_data.channels
        # First route after an offline opt-out may be a location-only socket.
        assert (await phone.open(app_version="0.1.0-internal.5"))["success"]
        fix = {
            "latitude": 0.0,
            "longitude": 0.0,
            "accuracy": 10,
            "timestamp": dt_util.utcnow().isoformat(),
        }
        assert (await phone.send("report", status=None, location=fix))["success"]
        await settle(second.hass)
        withdrawn(phone)
        assert phone.state("tracker").attributes["latitude"] == 0
        assert phone.device.sw_version == "Android 17 · View 0.1.0-internal.5"
    async with run_core(release, tmp_path, unused_tcp_port) as third:
        phone = Client(third, "Same", "Model", "ignored", a.key)
        kiosk = Client(third, "Same", "Model", "ignored", b.key)
        withdrawn(phone)
        check(kiosk, 88, True, sent)
        await phone.subscribe(permissions=OFF)
        assert not (await phone.send("report", status=report))["success"]
        await settle(third.hass)
        withdrawn(phone)
        third.hass.config_entries.async_remove_subentry(third.view, kiosk.row.subentry_id)
        await settle(third.hass)
        assert not kiosk.device and not kiosk.entities()
        assert (await kiosk.open())["error"]["code"] == "revoked"
        new = await third.register("new", name="Same")
        assert LEVEL not in new.entities() and FLAG not in new.entities()


async def test_disabled_and_withdrawn_cannot_reappear_on_reenable(lab):
    client = await lab.register("tablet")
    await client.subscribe(permissions=OFF)
    await client.report(display_mode="Kiosk", battery_level=52, charging=True)
    ids = client.entities()
    await client.disable(LEVEL)
    assert client.state(LEVEL) is None
    assert (await client.send("report", status=None, permissions=OFF))["success"]
    await settle(lab.hass)
    registry = er.async_get(lab.hass)
    registry.async_update_entity(ids[LEVEL], disabled_by=None)
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    withdrawn(client)
    await client.subscribe(permissions=OFF)
    when = dt_util.utcnow().isoformat()
    await client.report(display_mode="Kiosk", battery_level=13, charging=False, last_check_in=when)
    check(client, 13, False, when)


async def test_only_valid_background_handshake_can_retain(lab):
    client = await lab.register("tablet")
    for fields in (
        {"retain_battery": 1},
        {"retain_battery": "true"},
        {"permissions": ON},
        {"permissions": None},
        {"permissions": {"finder": False}},
        {"location": {}},
    ):
        await client.subscribe(permissions=OFF)
        await client.report(display_mode="Kiosk", battery_level=64, charging=True)
        await client.subscribe(permissions=OFF)
        assert not (await client.send("report", **{**PAUSE, **fields}))["success"]
        await settle(lab.hass)
        withdrawn(client)
    await client.subscribe(permissions=OFF)
    await client.report(display_mode="Kiosk", battery_level=64, charging=True)
    # A foreground report cannot be followed by a disguised withdrawal.
    assert not (await client.send("report", **PAUSE))["success"]
    await settle(lab.hass)
    withdrawn(client)
    await client.subscribe()
    await client.report(display_mode="Kiosk", battery_level=82, charging=False)
    assert (await client.send("report", status=None))["success"]
    await settle(lab.hass)
    withdrawn(client)


async def test_one_shot_reporter_and_stale_or_invalid_replacements(lab):
    client = await lab.register("battery")
    reporter = Client(lab, "ignored", "ignored", "ignored", client.key)
    assert (await reporter.open())["success"]
    when = dt_util.utcnow().isoformat()
    status = {"display_mode": "Phone", "battery_level": 12, "charging": True, "last_check_in": when}
    assert not (await reporter.send("report", status=status))["success"]
    await client.subscribe()
    await client.report(**status)
    assert (await client.send("report", location=None))["success"]
    await settle(lab.hass)
    check(client, 12, True, when)
    for fields in (
        {"battery_level": 101},
        {"charging": 1},
        {"battery_level": False},
        {"last_check_in": when},
    ):
        invalid = {
            "display_mode": "Phone",
            "last_check_in": dt_util.utcnow().isoformat(),
            "battery_level": 45,
            "charging": False,
        }
        assert not (await client.send("report", status={**invalid, **fields}))["success"]
        await settle(lab.hass)
        check(client, 12, True, when)
    assert (await client.send("report", status=None))["success"]
    assert not (await reporter.send("report", status=status))["success"]
    withdrawn(client)
