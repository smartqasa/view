"""Automatic updates must reflect a confirmed schedule, even during update checks."""

import asyncio

import pytest
import pytest_asyncio
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio

GRANTS = {"finder": False, "reboot": False}
SCHEDULE = "view_overnight"
STATUS = {
    "display_mode": "Kiosk",
    "kiosk_mode": True,
    "view_device_owner": True,
    "kiosk_protection": True,
    "view_remote_kiosk_protection": False,
    "view_installed": "0.1.0-beta.12",
    "view_latest": "0.1.0-beta.12",
    "view_channel": "Beta",
    "view_remote_updates": True,
    "view_available": False,
    "view_update_status": "Up to date",
    SCHEDULE: False,
}


@pytest_asyncio.fixture
async def managed(lab):
    client = await lab.register("managed")
    await client.subscribe(permissions=GRANTS)
    await client.report(**STATUS)
    assert client.state(SCHEDULE).state == "off"
    return client


async def intermediate(client, **changes):
    # The HA service is intentionally still waiting. Do not wait for all tasks to finish.
    status = {**STATUS, **changes, "last_check_in": dt_util.utcnow().isoformat()}
    assert (await client.send("report", status=status))["success"]
    await asyncio.sleep(0)


async def request(client):
    task = asyncio.create_task(client.call(SCHEDULE, "turn_on"))
    event = await asyncio.wait_for(client.ws.receive_json(), 2)
    message = event["event"]
    assert message["message"] == "view_maintenance"
    assert message["data"]["command"] == "overnight_on"
    return task, message["hass_confirm_id"]


async def test_schedule_timeout_retry_and_unrelated_status(managed, monkeypatch):
    from custom_components.smartqasa_view import switch

    monkeypatch.setattr(switch, "SCHEDULE_TIMEOUT", 0.25)
    task, receipt = await request(managed)
    await managed.confirm(receipt)
    assert not task.done()
    # A delivery receipt, renewed grant, and old setting cannot acknowledge the request.
    assert (await managed.send("report", permissions=GRANTS))["success"]
    await intermediate(managed)
    assert managed.state(SCHEDULE).state == "off"
    with pytest.raises(HomeAssistantError, match="did not confirm"):
        await asyncio.wait_for(task, 1)
    assert managed.state(SCHEDULE).state == "off"
    channel = managed.lab.view.runtime_data.channels[managed.install]
    assert not channel.pending and channel.schedule_change is None

    monkeypatch.setattr(switch, "SCHEDULE_TIMEOUT", 2)
    task, receipt = await request(managed)
    await managed.confirm(receipt)
    await intermediate(managed, view_update_status="Checking")
    assert managed.state(SCHEDULE).state == "off"
    assert managed.state("check_update").state == "unavailable"
    assert not task.done()
    await managed.report(**{**STATUS, SCHEDULE: True, "view_update_status": "Checking"})
    await asyncio.wait_for(task, 1)
    assert managed.state(SCHEDULE).state == "on"
    assert managed.state("diag_view_overnight").state == "on"
    await managed.report(**{**STATUS, SCHEDULE: True})
    assert managed.state("update_view").attributes["auto_update"] is True
    assert not channel.pending and channel.schedule_change is None


async def test_schedule_wait_is_bound_to_this_receipt_channel_and_grant(managed):
    task, receipt = await request(managed)
    # A prior local edit reaching HA before our receipt is meaningful state,
    # but cannot acknowledge the request or be reused by later permission refreshes.
    await intermediate(managed, view_overnight=True)
    assert managed.state(SCHEDULE).state == "on"
    assert not task.done()
    await managed.confirm(receipt)
    assert (await managed.send("report", permissions=GRANTS))["success"]
    await asyncio.sleep(0)
    assert not task.done()
    await managed.subscribe(permissions=GRANTS)
    await managed.report(**{**STATUS, SCHEDULE: True})
    with pytest.raises(HomeAssistantError, match="did not confirm"):
        await asyncio.wait_for(task, 1)

    await managed.report(**STATUS)
    task, receipt = await request(managed)
    await managed.report(**{**STATUS, "view_remote_updates": False})
    with pytest.raises(HomeAssistantError, match="did not confirm"):
        await asyncio.wait_for(task, 1)
    assert not (await managed.send("confirm", confirm_id=receipt))["success"]
    assert managed.state(SCHEDULE).state == "unavailable"
    assert managed.state("diag_view_overnight").state == "off"
    await managed.report(**{**STATUS, "view_update_status": "Downloading 3%"})
    assert managed.state(SCHEDULE).state == "unavailable"


async def test_schedule_ignored_receipt_expires_and_concurrent_request_rejected(
    managed, monkeypatch
):
    from custom_components.smartqasa_view import switch

    monkeypatch.setattr(switch, "SCHEDULE_TIMEOUT", 0.3)
    task, receipt = await request(managed)
    with pytest.raises(HomeAssistantError, match="Wait for View"):
        await managed.call(SCHEDULE, "turn_on")
    with pytest.raises(HomeAssistantError, match="did not confirm"):
        await asyncio.wait_for(task, 1)
    assert not (await managed.send("confirm", confirm_id=receipt))["success"]
    assert managed.state(SCHEDULE).state == "off"
    channel = managed.lab.view.runtime_data.channels[managed.install]
    assert not channel.pending and channel.schedule_change is None
