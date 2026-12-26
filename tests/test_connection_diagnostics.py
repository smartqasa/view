"""Live diagnostics and Android delivery receipts on signed View sessions."""

import asyncio

import pytest
from conftest import Client, settle
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.core import Context
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
FEATURE = "connection_diagnostics_v1"
GRANTS = {"finder": False, "reboot": False}
DIAGNOSTICS = {
    "method": "internal",
    "attempts": 3,
    "successes": 2,
    "background_restricted": True,
    "last_error": "timeout",
    "notifications": True,
}
RELIABILITY = "connection_reliability"
METHOD = "connection_method"
LAST = "last_successful_notification"
TEST = "test_notification"
RESTRICTED = "background_operation_restricted"
ERROR = "last_connection_error"


async def report(client, diagnostics=DIAGNOSTICS, **fields):
    result = await client.send("report", **{FEATURE: diagnostics}, **fields)
    assert result["success"], result
    await settle(client.lab.hass)


async def press(client):
    await client.call(TEST, "press")
    event = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]
    assert event["kind"] == "notification"
    assert event["data"] == {"confirmation": True}
    return event["hass_confirm_id"]


@pytest.mark.parametrize("mode", ["Phone", "Kiosk", "Managed"])
async def test_profile_reports_no_grants_and_current_session_only(lab, mode):
    client = await lab.register(mode)
    await client.subscribe(permissions=GRANTS, notifications_v1=True)
    assert TEST not in client.entities()
    status = {
        "last_check_in": dt_util.utcnow().isoformat(),
        "display_mode": "Phone" if mode == "Phone" else "Kiosk",
    }
    if mode == "Managed":
        status["view_remote_updates"] = False
    await report(client, status=status)
    assert client.state(METHOD).state == "internal"
    assert client.state(RESTRICTED).state == "on"
    assert client.state(ERROR).state == "timeout"
    state = client.state(RELIABILITY)
    assert state.state == "66.7"
    assert state.attributes["attempts"] == 3
    assert state.attributes["successes"] == 2
    assert state.attributes["unit_of_measurement"] == "%"
    assert client.state(LAST).state == "unavailable"
    assert client.state(TEST).state != "unavailable"
    assert client.row.data[FEATURE] is True
    assert "timeout" not in repr(client.row.data)
    assert not lab.view.runtime_data.channels[client.install].grants
    await report(client, dict(DIAGNOSTICS, attempts=0, successes=0, last_error="none"))
    assert client.state(RELIABILITY).state == "unavailable"
    assert client.state(ERROR).state == "none"
    await client.subscribe(permissions=GRANTS, notifications_v1=True)
    assert client.state(METHOD).state == "unavailable"
    await report(
        client,
        dict(DIAGNOSTICS, method="link", attempts=20, successes=0),
        status=None,
        permissions=GRANTS,
        retain_battery=True,
    )
    assert client.state(METHOD).state == "link"
    assert float(client.state(RELIABILITY).state) == 0
    await report(client, dict(DIAGNOSTICS, method="external"), permissions=GRANTS)
    assert client.state(METHOD).state == "external"
    await client.ws.close()
    await settle(lab.hass)
    for key in (METHOD, ERROR, RELIABILITY, RESTRICTED, LAST, TEST):
        assert client.state(key).state == "unavailable"


async def test_malformed_unknown_or_unauthorized_diagnostics_fail_closed(lab):
    client = await lab.register("Phone")
    await client.subscribe(permissions=GRANTS, notifications_v1=True)
    await report(client)
    intruder = Client(lab, "Other", "Pixel", "1.0", client.key)
    assert (await intruder.open())["success"]
    assert not (await intruder.send("report", **{FEATURE: DIAGNOSTICS}))["success"]
    await settle(lab.hass)
    assert client.state(METHOD).state == "internal"
    for value in [
        {},
        False,
        dict(DIAGNOSTICS, attempts=True),
        dict(DIAGNOSTICS, successes=4),
        dict(DIAGNOSTICS, attempts=21),
        dict(DIAGNOSTICS, successes=-1),
        dict(DIAGNOSTICS, background_restricted=1),
        dict(DIAGNOSTICS, notifications="yes"),
        dict(DIAGNOSTICS, method=["internal"]),
        dict(DIAGNOSTICS, last_error="https://secret.invalid/"),
        dict(DIAGNOSTICS, address="https://secret.invalid/"),
    ]:
        result = await client.send("report", **{FEATURE: value})
        assert not result["success"] and "secret" not in str(result)
        await settle(lab.hass)
        assert client.state(TEST).state == "unavailable"
        assert client.state(METHOD).state == "unavailable"
        await report(client)
    assert not (await client.send("report", **{FEATURE: DIAGNOSTICS}, status=None))[
        "success"
    ]
    await settle(lab.hass)
    assert client.state(TEST).state == "unavailable"


async def test_service_outage_is_a_reading_on_a_connected_tablet(lab):
    client = await lab.register("Managed")
    await client.subscribe(permissions=GRANTS)
    await report(client, dict(DIAGNOSTICS, last_error="unavailable"))
    error = client.state(ERROR)
    assert error.state == "service_unavailable"
    assert error.state in error.attributes["options"]
    assert "unavailable" not in error.attributes["options"]
    await report(client, None)
    assert client.state(ERROR).state == "unavailable"


async def test_only_confirmed_posted_result_advances_last_notification(lab):
    client = await lab.register("Android")
    await client.subscribe(
        notifications_v1=True, notifications_v2=True, notification_commands_v1=True
    )
    await report(client)
    for status in ("blocked", "failed", "posted"):
        receipt = await press(client)
        await client.confirm(receipt)
        await settle(lab.hass)
        assert client.state(LAST).state == "unavailable"
        result = await client.send(
            "notification_status", confirm_id=receipt, status=status
        )
        assert result["success"]
        await settle(lab.hass)
        if status != "posted":
            assert client.state(LAST).state == "unavailable"
    assert dt_util.parse_datetime(client.state(LAST).state)
    assert not (
        await client.send("notification_status", confirm_id=receipt, status="posted")
    )["success"]
    await report(client, None)
    assert client.state(LAST).state == "unavailable"
    await report(client)
    assert client.state(LAST).state == "unavailable"
    await client.call("notify", "send_message", message="Ordinary message")
    event = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]
    assert event["data"] == {} and "formatted" not in event
    receipt = event["hass_confirm_id"]
    await client.confirm(receipt)
    assert (
        await client.send("notification_status", confirm_id=receipt, status="posted")
    )["success"]
    await settle(lab.hass)
    assert dt_util.parse_datetime(client.state(LAST).state)
    assert not (await client.send("notification_cleared", confirm_id=receipt))[
        "success"
    ]
    for text in (
        "command_stop_tts",
        "TTS",
        "command_screen_on",
        "request_location_update",
    ):
        await client.call("notify", "send_message", message=text)
        assert await client.receipt("notification") == {"message": text}


async def test_test_button_rechecks_peers_and_cancels_on_revocation(lab, monkeypatch):
    client = await lab.register("Android")
    await client.subscribe()
    await report(client, dict(DIAGNOSTICS, notifications=False))
    assert client.state(TEST).state == "unavailable"
    await report(client)
    owner = await lab.hass.auth.async_get_owner()
    permissions = type(owner.permissions)
    check = permissions.check_entity

    def restrict(self, entity_id, policy):
        if entity_id == client.entities()["notify"] and policy == POLICY_CONTROL:
            return False
        return check(self, entity_id, policy)

    monkeypatch.setattr(permissions, "check_entity", restrict)
    with pytest.raises(Unauthorized):
        await lab.hass.services.async_call(
            "button",
            "press",
            {"entity_id": client.entities()[TEST]},
            context=Context(user_id=owner.id),
            blocking=True,
        )
    session = lab.view.runtime_data.channels[client.install]
    assert not session.pending
    receipt = await press(client)
    await report(client, dict(DIAGNOSTICS, notifications=False))
    assert client.state(TEST).state == "unavailable"
    await report(client)
    assert not (await client.send("confirm", confirm_id=receipt))["success"]
    receipt = await press(client)
    await client.confirm(receipt)
    await report(client, None)
    await report(client)
    result = await client.send(
        "notification_status", confirm_id=receipt, status="posted"
    )
    assert not result["success"]
    await settle(lab.hass)
    assert client.state(LAST).state == "unavailable"
    receipt = await press(client)
    session.diagnostics_until = lab.hass.loop.time() - 1
    lab.view.runtime_data.schedule()
    await settle(lab.hass)
    assert client.state(METHOD).state == "unavailable"
    assert not (await client.send("confirm", confirm_id=receipt))["success"]
    await report(client)
    await client.disable("notify")
    assert client.state(TEST).state == "unavailable"


async def test_tablet_empty_diagnostics_reveal_only_actual_errors_and_deliveries(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=GRANTS)
    await report(
        tablet, dict(DIAGNOSTICS, last_error="none"),
        status={"display_mode": "Kiosk", "last_check_in": dt_util.utcnow().isoformat()},
    )
    registry = er.async_get(lab.hass)
    ids = tablet.entities()
    for key in (ERROR, LAST):
        item = registry.async_get(ids[key])
        assert item.hidden_by is er.RegistryEntryHider.INTEGRATION
        assert not item.disabled
    for key in (METHOD, RELIABILITY, RESTRICTED, TEST):
        assert not registry.async_get(ids[key]).hidden
    for code, expected in (
        ("timeout", "timeout"),
        ("unavailable", "service_unavailable"),
        ("certificate", "certificate"),
    ):
        await report(tablet, dict(DIAGNOSTICS, last_error=code))
        assert tablet.state(ERROR).state == expected
        assert not registry.async_get(ids[ERROR]).hidden
    for status in ("failed", "posted"):
        receipt = await press(tablet)
        await tablet.confirm(receipt)
        assert (
            await tablet.send("notification_status", confirm_id=receipt, status=status)
        )["success"]
        await settle(lab.hass)
        assert registry.async_get(ids[LAST]).hidden is (status == "failed")
    assert dt_util.parse_datetime(tablet.state(LAST).state)
    await report(tablet, dict(DIAGNOSTICS, notifications=False, last_error="none"))
    assert registry.async_get(ids[LAST]).hidden
    assert registry.async_get(ids[ERROR]).hidden
    await report(tablet, None)
    assert registry.async_get(ids[ERROR]).hidden
    assert not registry.async_get(ids[METHOD]).hidden
    assert tablet.entities() == ids
