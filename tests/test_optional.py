"""Optional controls follow explicit current grants and never offer a Portal saver command."""

import asyncio

import pytest
from conftest import settle
from homeassistant.exceptions import HomeAssistantError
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
    assert tablet.state("find_phone").state == tablet.state("tracker").state == "unavailable"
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
