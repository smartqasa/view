"""Face controls use the current kiosk registration, without publishing identities."""

import asyncio

import pytest
from conftest import Client, settle
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio

KEY = "face_recognition"
FEATURE = "face_control_v1"


async def registered(lab, name):
    if lab.view is None:
        await lab.setup()
    tablet = Client(lab, name, "Tablet", "0.1.4")
    assert (await tablet.open(enroll=True))["success"]
    await tablet.subscribe()
    return tablet


async def report(tablet, state, mode="Kiosk"):
    status = {"last_check_in": dt_util.utcnow().isoformat(), "display_mode": mode}
    return await tablet.send("report", status=status, face_control_v1=state)


async def start(tablet, action):
    changed = asyncio.create_task(tablet.call(KEY, action))
    hint = await asyncio.wait_for(tablet.ws.receive_json(), 3)
    assert hint["event"] == {"kind": FEATURE}
    assert not changed.done()
    return changed


async def test_tablet_control_is_local_and_waits_for_actual_status(lab):
    office = await registered(lab, "Office")
    room = await registered(lab, "Great Room")
    await office.report(display_mode="Kiosk")
    assert KEY not in office.entities()
    assert (await report(office, "off"))["success"]
    assert (await report(room, "off"))["success"]
    await settle(lab.hass)
    assert office.state(KEY).state == "off"
    assert office.entities()[KEY].startswith("switch.")
    assert office.entities()[KEY] != room.entities()[KEY]
    faces = lab.view.runtime_data.faces
    task = await start(office, "turn_on")
    assert faces.data["enabled"] == [office.install]
    assert faces.data["remote_enabled"] == [office.install]
    assert office.state(KEY).state == "off"
    assert (await report(office, "off"))["result"] == {FEATURE: True}
    assert not task.done()
    assert (await report(office, "on"))["success"]
    await asyncio.wait_for(task, 2)
    assert office.state(KEY).state == "on"
    assert room.state(KEY).state == "off"
    task = await start(office, "turn_off")
    assert not faces.data["enabled"]
    assert (await report(office, "on"))["result"] == {FEATURE: True}
    assert (await report(office, "off"))["success"]
    await asyncio.wait_for(task, 2)
    assert office.state(KEY).state == "off"


async def test_disabled_camera_phones_and_lost_connection(lab):
    tablet = await registered(lab, "Home")
    assert not (await report(tablet, "on", mode="Phone"))["success"]
    assert not (await report(tablet, True))["success"]
    assert KEY not in tablet.entities()
    assert (await report(tablet, "blocked"))["success"]
    await settle(lab.hass)
    assert tablet.state(KEY).state == "unavailable"
    # Core skips an unavailable entity even when directly targeted.
    await tablet.call(KEY, "turn_on")
    assert not lab.view.runtime_data.faces.data["enabled"]
    assert (await report(tablet, "off"))["success"]
    await settle(lab.hass)
    task = await start(tablet, "turn_on")
    await tablet.ws.close()
    with pytest.raises(HomeAssistantError, match="confirmed"):
        await asyncio.wait_for(task, 2)
    await tablet.subscribe()
    assert tablet.state(KEY).state == "unavailable"
    assert (await report(tablet, "off"))["result"] == {FEATURE: True}
    assert (await report(tablet, "on"))["success"]
    await settle(lab.hass)
    assert tablet.state(KEY).state == "on"
    await tablet.report(display_mode="Kiosk")
    assert tablet.state(KEY).state == "unavailable"
