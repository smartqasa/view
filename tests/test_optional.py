"""Optional controls follow explicit current grants and never offer a Portal saver command."""

import asyncio

import pytest
from conftest import DOMAIN, settle
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio

OFF = {"finder": False, "reboot": False}
ON = {"finder": True, "reboot": False}
DISPLAY = {
    "display_mode": "Kiosk",
    "brightness": 53,
    "keep_awake": True,
    "screen_content": "Dashboard",
    "volume_assistant": 33,
}
FINDER = {"find_phone", "stop_ring"}
TIMER = {"saver_minutes", "diag_saver_minutes"}
ASSISTANT = "volume_assistant"


def fix():
    return {
        "latitude": 25.123,
        "longitude": -81.2,
        "accuracy": 20,
        "timestamp": dt_util.utcnow().isoformat(),
    }


async def send(tablet, status=DISPLAY, permissions=OFF, **fields):
    assert (
        await tablet.send(
            "report",
            status={**status, "last_check_in": dt_util.utcnow().isoformat()},
            permissions=permissions,
            **fields,
        )
    )["success"]
    await settle(tablet.lab.hass)


async def test_optional_first_use_and_no_churn(lab):
    tablet = await lab.register("tablet")
    assert not (FINDER | {"tracker"}) & tablet.entities().keys()
    await tablet.subscribe(permissions=OFF)
    await send(tablet, location=None)
    assert not (FINDER | TIMER | {"tracker", ASSISTANT}) & tablet.entities().keys()
    assert tablet.state("diag_volume_assistant").state == "33"
    await send(tablet, permissions=ON, location=fix())
    ids = tablet.entities()
    assert FINDER | {"tracker"} <= ids.keys()
    assert tablet.state("tracker").attributes["latitude"] == 25.123
    assert tablet.state("find_phone").state != "unavailable"
    await tablet.ws.close()
    await settle(lab.hass)
    assert tablet.entities() == ids
    assert tablet.state("find_phone").state == "unavailable"
    await tablet.subscribe(permissions=OFF)
    await send(tablet, location=None)
    assert tablet.entities() == ids
    assert tablet.state("find_phone") is tablet.state("stop_ring") is None
    assert tablet.state("tracker").state == "unavailable"
    assert not tablet.row.data.get("folded_optional")


async def test_display_power_preserves_dashboard_wake_and_exact_content_readout(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=OFF)
    await send(tablet)
    select = "screen_content"
    eid = tablet.controls()[select]
    assert tablet.state(select).attributes["options"] == ["Dashboard", "Blank"]
    await send(tablet, {**DISPLAY, "screen_content": "Screensaver"})
    assert tablet.controls()[select] == eid
    assert tablet.state(select).state == tablet.state("diag_screen_content").state == "Screensaver"
    assert tablet.state(select).attributes["options"] == ["Dashboard", "Screensaver", "Blank"]
    await tablet.call(select, "select_option", option="Screensaver")
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(tablet.ws.receive_json(), 0.08)
    await tablet.call(select, "select_option", option="Dashboard")
    assert (await tablet.receipt())["data"]["command"] == "screen_on"
    # Only a new tablet report can remove the saver from the current options.
    assert tablet.state(select).state == "Screensaver"
    await send(tablet)
    assert tablet.state(select).state == "Dashboard"
    assert tablet.state(select).attributes["options"] == ["Dashboard", "Blank"]
    with pytest.raises(HomeAssistantError):
        lab.view.runtime_data.entities[f"{tablet.install}_{select}"].request("Screensaver")
    await send(tablet, {**DISPLAY, "screen_content": "Screensaver"})
    await tablet.call(select, "select_option", option="Blank")
    assert (await tablet.receipt())["data"]["command"] == "screen_off"
    await send(tablet, {**DISPLAY, "screen_content": "Blank"})
    assert tablet.state(select).state == "Blank"
    assert tablet.state(select).attributes["options"] == ["Dashboard", "Blank"]
    await tablet.call(select, "select_option", option="Dashboard")
    assert (await tablet.receipt())["data"]["command"] == "screen_on"


async def test_timer_is_never_advertised_or_accepted(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=OFF)
    status = {**DISPLAY, "saver_minutes": 5, "last_check_in": dt_util.utcnow().isoformat()}
    assert (await tablet.send("report", status=status))["error"]["code"] == "invalid_report"
    assert not TIMER & tablet.entities().keys()

LOCATION = {
    "mode": "off", "remote": False, "zones": False, "live": False,
    "minutes": 30, "interval": 5, "reasons": [],
}


async def test_populated_device_preserves_preferences_and_retires_obsolete_controls(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=ON)
    await send(tablet, permissions=ON, location=fix())
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    device = tablet.device.id
    row = tablet.row.subentry_id
    registry.async_update_entity(ids["find_phone"], name="Find the tablet")
    registry.async_update_entity(ids["stop_ring"], disabled_by=er.RegistryEntryDisabler.USER)
    registry.async_update_entity(ids["tracker"], new_entity_id="device_tracker.study")
    await settle(lab.hass)
    assert await lab.hass.config_entries.async_unload(lab.view.entry_id)
    registry.async_update_entity(
        ids["diag_brightness"], original_name="View brightness", hidden_by=None
    )
    registry.async_update_entity(
        ids["diag_keep_awake"], original_name="Keep awake", hidden_by=None, name="Nighttime"
    )
    for key, domain in (
        ("volume_assistant", "number"),
        ("saver_minutes", "select"),
        ("diag_saver_minutes", "sensor"),
    ):
        registry.async_get_or_create(
            domain, DOMAIN, f"{tablet.install}_{key}", config_entry=lab.view,
            config_subentry_id=row, device_id=device, suggested_object_id=f"office_{key}",
        )
    ids = tablet.entities()
    registry.async_update_entity(ids["diag_saver_minutes"], disabled_by=er.RegistryEntryDisabler.USER)
    registry.async_update_entity(ids[ASSISTANT], name="Custom assistant")
    original = {k: registry.async_get(eid).id for k, eid in ids.items()}
    assert await lab.hass.config_entries.async_setup(lab.view.entry_id)
    await settle(lab.hass)
    for key in TIMER | {ASSISTANT}:
        assert registry.async_get(ids[key]).disabled
        assert tablet.state(key) is None
        assert f"{tablet.install}_{key}" not in lab.view.runtime_data.entities
    assert registry.async_get(ids["diag_saver_minutes"]).disabled_by is er.RegistryEntryDisabler.USER
    assert registry.async_get(ids[ASSISTANT]).name == "Custom assistant"
    assert registry.async_get(ids["diag_brightness"]).hidden_by is er.RegistryEntryHider.INTEGRATION
    assert not registry.async_get(ids["diag_keep_awake"]).hidden
    registry.async_update_entity(ids["diag_brightness"], hidden_by=None)
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert not registry.async_get(ids["diag_brightness"]).hidden
    for key in ("tracker", "find_phone"):
        assert not registry.async_get(ids[key]).disabled
    await tablet.subscribe(permissions=OFF)
    await send(tablet, location=None, location_v1=LOCATION)
    for key in ("tracker", "find_phone"):
        assert tablet.state(key) is None
        assert registry.async_get(ids[key]).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert tablet.state("diag_volume_assistant").state == "33"
    await tablet.subscribe(permissions=ON)
    await send(tablet, permissions=ON, location_v1={**LOCATION, "mode": "exact"}, location=fix())
    assert tablet.state("find_phone").state != "unavailable"
    assert tablet.state("tracker").attributes["latitude"] == 25.123
    assert tablet.state("stop_ring") is None
    assert registry.async_get(ids["stop_ring"]).disabled_by is er.RegistryEntryDisabler.USER
    assert registry.async_get(ids["find_phone"]).name == "Find the tablet"
    assert tablet.entities()["tracker"] == "device_tracker.study"
    assert tablet.device.id == device and tablet.row.subentry_id == row
    assert original == {k: registry.async_get(eid).id for k, eid in ids.items()}


async def test_offline_and_invalid_messages_are_not_withdrawals(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=ON)
    await send(tablet, permissions=ON, location=fix())
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    assert not (await tablet.send("report", permissions=OFF, location={}))["success"]
    await settle(lab.hass)
    assert tablet.state("find_phone").state == "unavailable"
    await tablet.ws.close()
    await settle(lab.hass)
    for key in FINDER | {"tracker"}:
        assert not registry.async_get(ids[key]).disabled
    assert tablet.entities() == ids
    await tablet.subscribe(permissions=ON)
    await send(tablet, permissions=ON, location_v1=LOCATION)
    assert tablet.state("tracker") is None
    await send(tablet, permissions=ON, location_v1={**LOCATION, "mode": "zones"},
               location={"zones": [], "timestamp": dt_util.utcnow().isoformat(), "accuracy": 10})
    assert tablet.state("tracker").state == "not_home"
    assert tablet.entities()["tracker"] == ids["tracker"]


async def test_grouped_labels_keep_object_ids_and_active_diagnostics(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=ON)
    await send(tablet, {**DISPLAY, "volume_media": 65, "volume_notification": 24,
                       "view_remote_maintenance": True, "view_remote_updates": True,
                       "view_channel": "Beta", "view_overnight": True}, ON)
    registry = er.async_get(lab.hass)
    for key, label, entity_id in (
        ("volume_media", "Volume · Media", "number.office_media_volume"),
        ("volume_notification", "Volume · Notifications", "number.office_notification_volume"),
        ("diag_volume_assistant", "Volume · Assistant", "sensor.office_assistant_volume"),
        ("view_overnight", "Updates · Automatic", "switch.office_automatic_updates"),
        ("view_channel", "Updates · Release channel", "select.office_view_release_channel"),
        ("restart", "Maintenance · Restart View", "button.office_restart_view"),
    ):
        assert tablet.entities()[key] == entity_id
        assert registry.async_get(entity_id).original_name == label
    assert registry.async_get(tablet.entities()["diag_volume_media"]).hidden
    assert not registry.async_get(tablet.entities()["diag_volume_assistant"]).hidden
    assert tablet.state("diag_volume_media").state == "65"
    registry.async_update_entity(tablet.entities()["volume_media"], name="Movie level")
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert registry.async_get("number.office_media_volume").name == "Movie level"


def exposure_defaults(registry, eid):
    """Core's out-of-box options on a home with voice assistants."""
    for domain in ("conversation", "cloud.google_assistant", "cloud.alexa"):
        registry.async_update_entity_options(eid, domain, {"should_expose": False})


async def test_grouped_mirrors_with_core_options_and_explicit_preferences(lab):
    tablet = await lab.register("tablet", name="Office Tablet")
    await tablet.subscribe(permissions=OFF)
    await send(tablet, {**DISPLAY, "volume_media": 60, "volume_system": 40, "volume_ring": 37})
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    assert await lab.hass.config_entries.async_unload(lab.view.entry_id)
    for key in ("diag_volume_media", "diag_volume_system", "diag_volume_ring", "diag_keep_awake"):
        registry.async_update_entity(ids[key], hidden_by=None)
        exposure_defaults(registry, ids[key])
    media = ids["diag_volume_media"]
    assert registry.async_get(media).original_name == "Volume · Media"
    registry.async_update_entity_options(ids["diag_volume_system"], "conversation", {"should_expose": True})
    registry.async_update_entity(ids["diag_volume_ring"], name="Doorbell")
    registry.async_update_entity(ids["keep_awake"], disabled_by=er.RegistryEntryDisabler.USER)
    assert await lab.hass.config_entries.async_setup(lab.view.entry_id)
    await settle(lab.hass)
    assert registry.async_get(media).hidden_by is er.RegistryEntryHider.INTEGRATION
    for key in ("diag_volume_system", "diag_volume_ring", "diag_keep_awake"):
        assert not registry.async_get(ids[key]).hidden
    assert not registry.async_get(ids["volume_media"]).hidden
    assert not registry.async_get(ids["diag_volume_assistant"]).hidden
    registry.async_update_entity(media, hidden_by=None)
    await settle(lab.hass)
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert not registry.async_get(media).hidden
    assert registry.async_get(ids["diag_volume_ring"]).name == "Doorbell"


async def test_tablet_empty_location_rows_follow_fixes_and_grants_independently(lab):
    tablet = await lab.register("tablet", name="Office Tablet")
    await tablet.subscribe(permissions=OFF)
    active = {**LOCATION, "mode": "exact", "remote": True}
    await send(tablet, location_v1=active, location={**fix(), "source": "single"})
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    readings = {"tracker", "location_accuracy", "location_source", "last_location_update"}
    commands = {"request_location", "live_tracking", "tracking_duration"}
    accuracy = {"high_accuracy_reason", "diag_phone_high_accuracy_mode",
                "diag_phone_high_accuracy_update_interval"}
    for key in readings | commands | accuracy:
        exposure_defaults(registry, ids[key])
    await settle(lab.hass)
    original = {key: registry.async_get(ids[key]).id for key in readings | commands | accuracy}

    def visible(keys):
        return {k for k in keys if not registry.async_get(ids[k]).hidden}

    assert visible(original) == original.keys()
    # No fix is distinct from withdrawing remote control. Never send a command.
    await send(tablet, location_v1=active, location=None)
    assert not visible(readings)
    assert visible(commands) == commands
    assert tablet.state("tracker").state == "unavailable"
    assert not registry.async_get(ids["tracker"]).disabled
    # Valid empty zone membership means away. No source was provided.
    zones = {**LOCATION, "mode": "zones"}
    await send(tablet, location_v1=zones, location={
        "zones": [], "timestamp": dt_util.utcnow().isoformat(), "accuracy": 12,
    })
    assert visible(readings) == readings - {"location_source"}
    assert not visible(commands)
    assert tablet.state("tracker").state == "not_home"
    await tablet.ws.close()
    await settle(lab.hass)
    assert visible(readings) == readings - {"location_source"}
    assert tablet.state("tracker").state == "not_home"
    assert not visible(commands | accuracy)
    await tablet.subscribe(permissions=OFF)
    await send(tablet, location_v1=active, location={**fix(), "source": "single"})
    assert visible(original) == original.keys()
    await send(tablet, location_v1=LOCATION, location=None)
    assert not visible((readings - {"tracker"}) | commands | accuracy)
    assert registry.async_get(ids["tracker"]).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert {key: registry.async_get(ids[key]).id for key in original} == original
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(tablet.ws.receive_json(), 0.08)


async def test_populated_tablet_visibility_preserves_user_choices(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=OFF)
    active = {**LOCATION, "mode": "exact"}
    await send(tablet, location_v1=active, location=fix())
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    exposure_defaults(registry, ids["tracker"])
    registry.async_update_entity(ids["location_accuracy"], name="Chosen accuracy")
    registry.async_update_entity(ids["last_location_update"], hidden_by=er.RegistryEntryHider.USER)
    # A stored tracker has no position after restarting HA.
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert registry.async_get(ids["tracker"]).hidden_by is er.RegistryEntryHider.INTEGRATION
    assert not registry.async_get(ids["location_accuracy"]).hidden
    registry.async_update_entity(ids["tracker"], hidden_by=None)
    await settle(lab.hass)
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    await tablet.subscribe(permissions=OFF)
    await send(tablet, location_v1=active, location=fix())
    assert tablet.state("tracker").attributes["latitude"] == 25.123
    assert registry.async_get(ids["last_location_update"]).hidden_by is er.RegistryEntryHider.USER
    await send(tablet, location_v1=active, location=None)
    assert not registry.async_get(ids["tracker"]).hidden
    assert registry.async_get(ids["location_accuracy"]).name == "Chosen accuracy"
    assert tablet.entities() == ids


async def test_tablet_visibility_never_changes_phone_location_preferences(lab):
    phone = await lab.register("phone")
    await phone.subscribe(permissions=OFF, phone_sensors_v2=True)
    active = {**LOCATION, "mode": "exact"}
    status = {"display_mode": "Phone", "phone_sensors_v2": True, "phone_sensors": {}}
    await send(phone, status, location_v1=active, location=fix())
    await send(phone, status, location_v1=active, location=None)
    registry = er.async_get(lab.hass)
    for key in ("tracker", "location_accuracy", "request_location", "tracking_duration"):
        assert not registry.async_get(phone.entities()[key]).hidden
