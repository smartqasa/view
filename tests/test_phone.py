"""Personal View reports on the authenticated channel, with real Core registries."""

from datetime import timedelta

import pytest
from conftest import Client, run_core, settle
from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
PERMISSIONS = {"finder": True, "reboot": False}
DEFAULTS = {
    "display_mode": "Phone",
    "interactive": True,
    "view_installed": "0.1.0-internal.7",
    "battery_level": 73,
    "charging": False,
}
EXTRA = {
    "phone_wifi_connected": True,
    "phone_wifi_signal": -53,
    "phone_wifi_link_speed": 650,
    "phone_screen_timeout": 30,
    "phone_brightness_auto": False,
    "phone_volume_media": 0,
    "phone_ringer_mode": "vibrate",
    "phone_battery_state": "discharging",
    "phone_charger_type": "none",
    "phone_battery_temperature": 31.2,
}


async def register(lab):
    client = await lab.register(
        "personal", name="Test Phone", version=DEFAULTS["view_installed"]
    )
    await client.subscribe(phone_sensors_v2=True, permissions=PERMISSIONS)
    return client


async def pause(client, keys):
    await client.subscribe(phone_sensors_v2=True, permissions=PERMISSIONS)
    assert (
        await client.send(
            "report",
            permissions=PERMISSIONS,
            status=None,
            retain_battery=True,
            retain_phone_sensors=sorted(keys),
        )
    )["success"]
    await settle(client.lab.hass)


def check(client, sent):
    assert client.state("diag_battery_level").state == "73"
    assert client.state("diag_charging").state == "off"
    assert client.state("diag_interactive").state == "on"
    assert client.state("diag_display_mode").state == "Phone"
    assert client.state("diag_view_installed").state == DEFAULTS["view_installed"]
    assert dt_util.parse_datetime(
        client.state("diag_last_check_in").state
    ) == dt_util.parse_datetime(sent).replace(microsecond=0)
    for key in DEFAULTS | EXTRA:
        state = client.state("diag_" + key)
        assert state.attributes["reported_at"] == sent, key
    assert client.state("diag_phone_wifi_signal").state == "-53"
    assert client.state("diag_phone_wifi_connected").state == "on"
    assert client.state("diag_phone_brightness_auto").state == "off"
    assert client.state("diag_phone_volume_media").state == "0"
    assert client.state("diag_phone_ringer_mode").state == "vibrate"
    assert client.state("diag_phone_charger_type").state == "none"
    assert (
        client.state("diag_phone_wifi_signal").attributes["unit_of_measurement"]
        == "dBm"
    )
    assert set(client.controls()) == {"push_connected", "find_phone", "stop_ring"}
    assert "diag_dashboard_capture" not in client.entities()
    assert "diag_view_remote_maintenance" not in client.entities()


async def test_background_retains_time_not_access_across_reload(
    release, tmp_path, unused_tcp_port
):
    async with run_core(release, tmp_path, unused_tcp_port) as first:
        a = await register(first)
        sent = dt_util.utcnow().isoformat()
        await a.report(**DEFAULTS, last_check_in=sent, phone_sensors_v2=True, phone_sensors=EXTRA)
        check(a, sent)
        assert "last check-in" in a.state("diag_interactive").name.lower()
        ids = a.entities()
        assert len([k for k in ids if k.startswith("diag_phone_")]) == 108
        assert a.state("diag_phone_wifi_enabled") is None
        assert (
            er.async_get(first.hass)
            .async_get(ids["diag_phone_wifi_enabled"])
            .disabled_by
            is er.RegistryEntryDisabler.INTEGRATION
        )
        before = first.view.modified_at
        await pause(a, EXTRA)
        check(a, sent)
        assert first.view.modified_at == before
        fleet = first.view.runtime_data
        assert not fleet.report(a.row).values
        assert not fleet.report(a.row).admin_ready
        assert not fleet.report(a.row).allows("volume_media")
        assert not fleet.report(a.row).allows("restart")
        assert (await a.send("report", permissions=PERMISSIONS))["success"]
        await a.ws.close()
        await settle(first.hass)
        check(a, sent)
    async with run_core(release, tmp_path, unused_tcp_port) as second:
        b = Client(second, "Test Phone", "Model", DEFAULTS["view_installed"], a.key)
        check(b, sent)
        assert b.entities() == ids
        assert b.state("push_connected").state == "off"
        await pause(b, EXTRA)
        assert (await b.send("report", status=None))["success"]
        await settle(second.hass)
        for key in DEFAULTS | EXTRA:
            assert b.state("diag_" + key).state == "unavailable"
        assert "phone_restore" not in b.row.data
        assert await second.hass.config_entries.async_reload(second.view.entry_id)
        await settle(second.hass)
        assert b.state("diag_phone_wifi_signal").state == "unavailable"
        assert b.state("diag_view_installed").state == "unavailable"


async def test_expiry_and_new_firmware_never_invent_a_sample(lab):
    client = await register(lab)
    sent = dt_util.utcnow().isoformat()
    await client.report(**DEFAULTS, last_check_in=sent, phone_sensors_v2=True, phone_sensors=EXTRA)
    fleet = lab.view.runtime_data
    fleet.batches[client.install].last -= timedelta(minutes=8)
    fleet.schedule()
    await settle(lab.hass)
    check(client, sent)
    await client.subscribe(phone_sensors_v2=True, permissions=PERMISSIONS, app_version="0.1.0-internal.8")
    assert client.device.sw_version.endswith("0.1.0-internal.8")
    assert client.state("diag_view_installed").state == "unavailable"
    assert client.state("diag_phone_wifi_signal").attributes["reported_at"] == sent
    await client.report(
        **{**DEFAULTS, "view_installed": "0.1.0-internal.8"},
        phone_sensors_v2=True, phone_sensors={**EXTRA, "phone_wifi_signal": None},
    )
    assert client.state("diag_view_installed").state == "0.1.0-internal.8"
    assert client.state("diag_phone_wifi_signal").state == "unavailable"
    assert client.state("diag_phone_volume_media").state == "0"


async def test_phone_choice_switches_respect_manual_overrides(lab):
    client = await register(lab)
    await client.report(**DEFAULTS, phone_sensors_v2=True, phone_sensors={})
    ids = client.entities()
    registry = er.async_get(lab.hass)
    key = "diag_phone_power_save"
    assert registry.async_get(ids[key]).disabled
    await client.report(**DEFAULTS, phone_sensors_v2=True, phone_sensors={"phone_power_save": True})
    assert not registry.async_get(ids[key]).disabled
    assert client.state(key).state == "on"
    await pause(client, ["phone_power_save"])
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert client.state(key).state == "on"
    await client.subscribe(phone_sensors_v2=True, permissions=PERMISSIONS)
    await client.report(**DEFAULTS, phone_sensors_v2=True, phone_sensors={"phone_power_save": False})
    assert client.state(key).state == "off"
    await pause(client, [])
    assert "phone_power_save" not in client.row.data["phone_restore"]
    assert registry.async_get(ids[key]).disabled
    assert client.entities() == ids
    registry.async_update_entity(ids[key], disabled_by=er.RegistryEntryDisabler.USER)
    await client.report(**DEFAULTS, phone_sensors_v2=True, phone_sensors={"phone_power_save": True})
    assert registry.async_get(ids[key]).disabled_by is er.RegistryEntryDisabler.USER
    assert client.state(key) is None


async def test_future_phone_deselection_accepts_only_exact_core_defaults(lab):
    client = await register(lab)
    registry = er.async_get(lab.hass)
    selected = {
        "phone_power_save": True,
        "phone_wifi_enabled": True,
        "phone_wifi_connected": True,
    }
    await client.report(**DEFAULTS, phone_sensors_v2=True, phone_sensors=selected)
    ids = client.entities()
    exact = ids["diag_phone_power_save"]
    extra = ids["diag_phone_wifi_enabled"]
    numeric = ids["diag_phone_wifi_connected"]
    assert not async_should_expose(lab.hass, "conversation", exact)
    registry.async_update_entity_options(
        extra, "conversation", {"should_expose": False, "x": 1}
    )
    registry.async_update_entity_options(numeric, "conversation", {"should_expose": 0})
    await client.report(**DEFAULTS, phone_sensors_v2=True, phone_sensors={})
    assert registry.async_get(exact).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert not registry.async_get(extra).disabled
    assert not registry.async_get(numeric).disabled


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {"phone_wifi_ssid": "x"},
        {"volume_media": 55},
        {"phone_wifi_connected": 1},
    ],
)
async def test_invalid_phone_extension_never_opens_controls(lab, bad):
    client = await register(lab)
    for mode, sensors in (("Phone", bad), ("Kiosk", EXTRA)):
        status = dict(
            DEFAULTS,
            last_check_in=dt_util.utcnow().isoformat(),
            display_mode=mode,
            phone_sensors_v2=True, phone_sensors=sensors,
        )
        assert not (await client.send("report", status=status))["success"]
    assert not any(client.state(k) for k in client.entities() if k.startswith("diag_"))
    reporter = Client(lab, "other", "Model", "Demo", client.key)
    assert (await reporter.open())["success"]
    assert not (
        await reporter.send("report", status={**status, "display_mode": "Phone"})
    )["success"]
    await client.report(**DEFAULTS, phone_sensors_v2=True, phone_sensors=EXTRA)
    await client.subscribe(phone_sensors_v2=True, permissions=PERMISSIONS)
    assert not (
        await client.send(
            "report",
            status=None,
            retain_battery=True,
            retain_phone_sensors=["unexpected"],
            permissions=PERMISSIONS,
        )
    )["success"]
    await settle(lab.hass)
    assert client.state("diag_phone_wifi_connected").state == "unavailable"
