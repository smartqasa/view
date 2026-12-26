"""Exercise first use and the one-time 0.4.2 stock-entity cleanup in real Core."""

import asyncio
from datetime import timedelta

import pytest
from conftest import DOMAIN, settle
from homeassistant import config_entries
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
LEGACY = {**DISPLAY, "saver_minutes": 5}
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


async def old_tablet(lab):
    """Seed the registry exactly as an older installation did before activation."""
    tablet = await lab.register("tablet", name="Office Tablet")
    await tablet.subscribe(permissions=ON)
    await send(tablet, LEGACY, ON)
    registry = er.async_get(lab.hass)
    for key, domain, base in (
        ("tracker", "device_tracker", None),
        (ASSISTANT, "number", "Assistant volume"),
    ):
        registry.async_get_or_create(
            domain,
            DOMAIN,
            f"{tablet.install}_{key}",
            config_entry=lab.view,
            config_subentry_id=tablet.row.subentry_id,
            device_id=tablet.device.id,
            has_entity_name=True,
            original_name=base,
            object_id_base=base,
            translation_key=key,
        )
    data = dict(tablet.row.data)
    data.pop("review_optional")
    lab.hass.config_entries.async_update_subentry(lab.view, tablet.row, data=data)
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    await tablet.subscribe(permissions=OFF)
    assert FINDER | TIMER | {"tracker", ASSISTANT} <= tablet.entities().keys()
    return tablet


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
    assert tablet.state("find_phone").state == tablet.state("tracker").state == "unavailable"
    assert not tablet.row.data.get("folded_optional")


async def test_display_power_preserves_dashboard_wake_and_exact_content_readout(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=OFF)
    await send(tablet, LEGACY)
    select = "screen_content"
    eid = tablet.controls()[select]
    assert tablet.state(select).attributes["options"] == ["Dashboard", "Screensaver", "Blank"]
    await tablet.call(select, "select_option", option="Screensaver")
    assert (await tablet.receipt())["data"]["command"] == "screensaver"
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


async def test_stock_retirement_only_on_complete_report_and_one_time_restore(lab, monkeypatch):
    tablet = await old_tablet(lab)
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    folded = FINDER | TIMER | {"tracker"}
    review = folded | {ASSISTANT}
    identities = {key: registry.async_get(ids[key]).id for key in review}
    # A missing fix or subscription, backgrounding and stale credentials do not retire anything.
    assert (await tablet.send("report", status=None, permissions=OFF))["success"]
    await tablet.report(display_mode="Kiosk", brightness=80)
    fleet = lab.view.runtime_data
    fleet.batches[tablet.install].last -= timedelta(minutes=8)
    fleet.channels[tablet.install].grants_until = 0
    fleet.schedule()
    await settle(lab.hass)
    await tablet.subscribe(permissions=OFF)
    assert all(not registry.async_get(ids[key]).disabled for key in review)

    await send(tablet)
    assert not registry.async_get(ids["tracker"]).disabled  # Missing is not withdrawal.
    await send(tablet, location=None)
    assert set(tablet.row.data["folded_optional"]) == folded
    assert all(
        registry.async_get(ids[key]).disabled_by is er.RegistryEntryDisabler.INTEGRATION
        for key in review
    )
    assert all(tablet.state(key) is None for key in review)
    assert tablet.state("diag_volume_assistant").state == "33"
    assert tablet.state("brightness").state == "53"
    # Exercise Core's coalesced reload, just shortening the standard delay.
    monkeypatch.setattr(config_entries, "RELOAD_AFTER_UPDATE_DELAY", 0.3)
    await send(tablet, LEGACY, ON, location=fix())
    assert all(not registry.async_get(ids[key]).disabled for key in folded)
    assert not tablet.row.data.get("folded_optional")
    async with asyncio.timeout(3):
        while getattr(lab.view, "runtime_data", None) in (None, fleet):
            await asyncio.sleep(0.025)
    await settle(lab.hass)
    await tablet.subscribe(permissions=ON)
    await send(tablet, LEGACY, ON, location=fix())
    assert {key: registry.async_get(ids[key]).id for key in review} == identities
    assert tablet.entities() == ids
    assert all(tablet.state(key).state != "unavailable" for key in folded)
    assert registry.async_get(ids[ASSISTANT]).disabled
    fleet = lab.view.runtime_data
    await send(tablet, location=None)
    await tablet.subscribe(permissions=OFF)
    await send(tablet, location=None)
    await asyncio.sleep(0.4)
    assert lab.view.runtime_data is fleet
    assert all(not registry.async_get(ids[key]).disabled for key in folded)


async def test_reenabled_and_custom_entries_survive(lab):
    tablet = await old_tablet(lab)
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    registry.async_update_entity(ids["tracker"], name="My tracker")
    registry.async_update_entity(ids["stop_ring"], hidden_by=er.RegistryEntryHider.USER)
    registry.async_update_entity(
        ids["diag_saver_minutes"], disabled_by=er.RegistryEntryDisabler.USER
    )
    registry.async_update_entity(ids[ASSISTANT], new_entity_id="number.custom_assistant")
    await settle(lab.hass)
    await send(tablet, location=None)
    assert set(tablet.row.data["folded_optional"]) == {"find_phone", "saver_minutes"}
    registry.async_update_entity(ids["find_phone"], disabled_by=None)
    registry.async_update_entity(ids["saver_minutes"], disabled_by=None)
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    await tablet.subscribe(permissions=OFF)
    await send(tablet, location=None)
    assert not tablet.row.data.get("folded_optional")
    assert not registry.async_get(ids["find_phone"]).disabled
    assert not registry.async_get(ids["saver_minutes"]).disabled
    assert not registry.async_get(ids["tracker"]).disabled
    assert registry.async_get(ids["tracker"]).name == "My tracker"
    assert registry.async_get(ids["stop_ring"]).hidden_by is er.RegistryEntryHider.USER
    assert (
        registry.async_get(ids["diag_saver_minutes"]).disabled_by is er.RegistryEntryDisabler.USER
    )
    assert not registry.async_get("number.custom_assistant").disabled
    assert tablet.state(ASSISTANT).state == "unavailable"
    assert tablet.state("diag_volume_assistant").state == "33"
