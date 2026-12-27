"""Kiosk Mode uses an explicit admin request and the reporting tablet's effective state."""

import asyncio
from datetime import timedelta

import pytest
import pytest_asyncio
from conftest import Client, settle
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio

KEY = "kiosk_protection"
GRANT = "view_remote_kiosk_protection"
KIOSK = {
    "display_mode": "Kiosk",
    KEY: False,
    GRANT: True,
    "kiosk_mode": False,
    "view_device_owner": True,
}


@pytest_asyncio.fixture
async def kiosk(lab):
    lab.operator = await lab.hass.auth.async_get_owner()
    lab.tablet_user = await lab.hass.auth.async_create_user("Tablet", group_ids=[GROUP_ID_USER])
    refresh = await lab.hass.auth.async_create_refresh_token(
        lab.tablet_user, client_id="http://127.0.0.1/"
    )
    lab.token = lab.hass.auth.async_create_access_token(refresh)
    assert lab.operator.is_admin and not lab.tablet_user.is_admin
    await lab.setup()
    client = Client(lab, "Office", "Pixel Tablet", "Demo")
    assert (await client.open(enroll=True))["success"]
    result = await client.open(subscribe=True)
    assert KEY in result["result"]["features"]
    await client.report(**KIOSK)
    assert client.row.data["owner"] == lab.tablet_user.id
    assert client.state(KEY).state == "off"
    return client


async def change(client, action="turn_on", *, context=None, target=None, domain="switch"):
    await client.lab.hass.services.async_call(
        domain,
        action,
        target or {"entity_id": client.controls()[KEY]},
        context=context or Context(user_id=client.lab.operator.id),
        blocking=True,
    )


async def dispatch(client, action="turn_on", **kwargs):
    task = asyncio.create_task(change(client, action, **kwargs))
    incoming = asyncio.create_task(client.receive_protection(action != "turn_off"))
    done, _ = await asyncio.wait([task, incoming], timeout=4, return_when=asyncio.FIRST_COMPLETED)
    if task in done:
        incoming.cancel()
        await task
        pytest.fail("The switch did not wait for the tablet")
    assert incoming in done
    return task, incoming.result()


async def test_live_admin_switch_requires_fresh_result_and_nonadmin_receiver(kiosk):
    entity = kiosk.state(KEY)
    assert entity.entity_id.startswith("switch.") and "Kiosk Mode" in entity.name
    for enable in (True, False):
        before, after = ("off", "on") if enable else ("on", "off")
        action = "turn_on" if enable else "turn_off"
        task, echo = await dispatch(kiosk, action)
        assert kiosk.state(KEY).state == before and not task.done()
        assert (await kiosk.send("confirm", **echo))["success"]
        assert not (await kiosk.send("confirm", **echo))["success"]
        assert kiosk.state(KEY).state == before and not task.done()
        await kiosk.report(**{**KIOSK, KEY: enable, "kiosk_mode": enable})
        await task
        assert kiosk.state(KEY).state == kiosk.state("diag_" + KEY).state == after
        assert kiosk.state("diag_display_mode").state == "Kiosk"
        await change(kiosk, action)
        assert not kiosk.lab.view.runtime_data.channels[kiosk.install].pending


async def refused(task):
    with pytest.raises(HomeAssistantError):
        await asyncio.wait_for(task, 1)


async def silent(client):
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(client.ws.receive_json(), 0.05)


async def test_one_direct_admin_action_only(kiosk):
    lab = kiosk.lab
    peer = await lab.register("other", name="Office")
    await peer.subscribe()
    await peer.report(**KIOSK)
    own = kiosk.controls()[KEY]
    for context in (
        Context(),
        Context(user_id=lab.tablet_user.id),
        Context(user_id="missing"),
        Context(user_id=lab.operator.id, parent_id="automation"),
    ):
        with pytest.raises(HomeAssistantError):
            await change(kiosk, context=context)
    for target in (
        {"device_id": kiosk.device.id},
        {"entity_id": "all"},
        {"entity_id": [own, peer.controls()[KEY]]},
    ):
        with pytest.raises(HomeAssistantError):
            await change(kiosk, target=target)
    # An already consumed direct context cannot authorize another change.
    context = Context(user_id=lab.operator.id)
    await change(kiosk, "turn_off", context=context)
    with pytest.raises(HomeAssistantError):
        await change(kiosk, context=context)

    # Even without a parent ID, a script forwarding its admin context is indirect.
    async def forward(call):
        await change(kiosk, context=call.context)

    lab.hass.services.async_register("script", "forward_switch", forward)
    with pytest.raises(HomeAssistantError):
        await lab.hass.services.async_call(
            "script", "forward_switch", blocking=True, context=Context(user_id=lab.operator.id)
        )
    with pytest.raises(HomeAssistantError):
        await change(kiosk, domain="homeassistant", target={"device_id": kiosk.device.id})
    switch = lab.view.runtime_data.entities[kiosk.install + "_" + KEY]
    with pytest.raises(HomeAssistantError):
        switch.request(True)
    with pytest.raises(HomeAssistantError):
        await switch.async_turn_on()
    await silent(kiosk)
    await silent(peer)


@pytest.mark.parametrize("policy", ["control", "read"])
async def test_operator_needs_entity_permissions_at_dispatch_and_confirmation(
    kiosk, monkeypatch, policy
):
    task, echo = await dispatch(kiosk)
    permissions = type(kiosk.lab.operator.permissions)
    check = permissions.check_entity
    entity = kiosk.controls()[KEY]

    def restrict(self, entity_id, requested):
        if entity_id == entity and requested == policy:
            return False
        return check(self, entity_id, requested)

    monkeypatch.setattr(permissions, "check_entity", restrict)
    assert not (await kiosk.send("confirm", **echo))["success"]
    await refused(task)
    with pytest.raises(HomeAssistantError):
        await change(kiosk)
    await silent(kiosk)


async def test_removed_operator_cannot_authorize(kiosk):
    from homeassistant.auth.const import GROUP_ID_ADMIN

    lab = kiosk.lab
    admin = await lab.hass.auth.async_create_user("Ops", group_ids=[GROUP_ID_ADMIN])
    task, echo = await dispatch(kiosk, context=Context(user_id=admin.id))
    await lab.hass.auth.async_remove_user(admin)
    assert not (await kiosk.send("confirm", **echo))["success"]
    await refused(task)


async def test_single_use_command_bound_to_exact_device_payload_and_receipt(kiosk):
    lab = kiosk.lab
    peer = await lab.register("other", name="Office")
    await peer.subscribe()
    await peer.report(**KIOSK)
    reporter = Client(lab, "same", "Model", "Version", kiosk.key)
    assert (await reporter.open())["success"]
    task, echo = await dispatch(kiosk)
    for other in (peer, reporter):
        assert not (await other.send("confirm", **echo))["success"]
    assert not (await kiosk.send("confirm", **{**echo, "confirm_id": "1" * 32}))["success"]
    with pytest.raises(HomeAssistantError):
        await change(kiosk, "toggle")
    assert (await kiosk.send("confirm", **echo))["success"]
    assert not (await kiosk.send("confirm", **echo))["success"]
    await kiosk.report(**KIOSK)  # The tablet declined. It stayed off.
    await refused(task)
    assert kiosk.state(KEY).state == peer.state(KEY).state == "off"
    await silent(peer)
    for bad in ({"request_id": "1" * 32}, {"value": 0}, None):
        task, echo = await dispatch(kiosk)
        fields = {**echo, **bad} if bad else {"confirm_id": echo["confirm_id"]}
        assert not (await kiosk.send("confirm", **fields))["success"]
        assert not (await kiosk.send("confirm", **echo))["success"]
        await refused(task)
    # A plain notification is never eligible for an extended confirmation.
    await kiosk.call("notify", "send_message", message="view_maintenance")
    message = (await kiosk.ws.receive_json())["event"]
    assert message["kind"] == "notification" and "data" not in message
    fields = {**echo, "confirm_id": message["hass_confirm_id"]}
    assert not (await kiosk.send("confirm", **fields))["success"]
    await silent(kiosk)


async def test_bad_confirmation_types_never_authorize(kiosk):
    task, echo = await dispatch(kiosk)
    for value in (True, 1.0, "1"):
        assert not (await kiosk.send("confirm", **{**echo, "value": value}))["success"]
    await kiosk.report(**{**KIOSK, GRANT: False})
    await refused(task)
    assert not (await kiosk.send("confirm", **echo))["success"]


async def test_only_supported_android_subscription_can_enable_protection(lab):
    partial = await lab.register("partial")
    await partial.subscribe()
    await partial.report(
        display_mode="Kiosk", view_remote_maintenance=True, view_remote_updates=True
    )
    assert "restart" in partial.controls() and KEY not in partial.entities()
    for data in (
        {"display_mode": "Kiosk", GRANT: True},
        {"display_mode": "Kiosk", KEY: True},
        {"display_mode": "Phone", KEY: False, GRANT: True},
    ):
        await partial.report(**data)
        assert KEY not in partial.entities()
    for client_type, platform, subscribe in (("apple", "iOS", True), ("status", "Android", False)):
        client = Client(lab, client_type, "Model", "Development")
        client.metadata["platform"] = platform
        assert (await client.open(enroll=True))["success"]
        if subscribe:
            await client.subscribe()
            await client.report(**KIOSK)
        else:
            status = {**KIOSK, "last_check_in": dt_util.utcnow().isoformat()}
            assert not (await client.send("report", status=status))["success"]
        assert KEY not in client.entities()
    client = await lab.register("dated")
    await client.subscribe()
    await client.report(
        **KIOSK, last_check_in=(dt_util.utcnow() - timedelta(minutes=2)).isoformat()
    )
    assert KEY not in client.entities()


async def test_location_does_not_refresh_or_revoke_a_grant_and_periodic_report_is_not_a_result(
    kiosk,
):
    reporter = Client(kiosk.lab, "same", "Model", "Version", kiosk.key)
    assert (await reporter.open())["success"]
    task, echo = await dispatch(kiosk)
    # Do not drain all Core tasks while a switch service is awaiting a response.
    periodic = {**KIOSK, "battery_level": 99, "last_check_in": dt_util.utcnow().isoformat()}
    assert (await kiosk.send("report", status=periodic))["success"]
    stamp = kiosk.state("diag_last_check_in").state
    assert (
        await reporter.send(
            "report",
            location={
                "latitude": 0,
                "longitude": 1,
                "accuracy": 10,
                "timestamp": dt_util.utcnow().isoformat(),
            },
        )
    )["success"]
    assert (await reporter.send("report", location=None))["success"]
    assert not task.done() and kiosk.state("diag_last_check_in").state == stamp
    assert (await kiosk.send("confirm", **echo))["success"]
    assert kiosk.state(KEY).state == "off" and not task.done()
    await kiosk.report(**{**KIOSK, KEY: True, "kiosk_mode": True})
    await task
    # A local change before authorization supersedes a pending remote operation.
    task, echo = await dispatch(kiosk, "turn_off")
    await kiosk.report(**KIOSK)
    assert kiosk.state(KEY).state == "off"
    await refused(task)
    assert not (await kiosk.send("confirm", **echo))["success"]


@pytest.mark.parametrize("after_ack", [False, True])
async def test_revocation_cancels_before_and_after_confirmation(kiosk, after_ack):
    reporter = Client(kiosk.lab, "same", "Model", "Version", kiosk.key)
    assert (await reporter.open())["success"]
    for source, changes in (
        (kiosk, {"display_mode": "Phone", KEY: True, GRANT: True}),
        (kiosk, {**KIOSK, GRANT: False}),
        (kiosk, {"display_mode": "Kiosk", "view_remote_maintenance": True}),
        (kiosk, {"display_mode": "Kiosk", KEY: True}),
        (kiosk, {"display_mode": "Kiosk", GRANT: True}),
        (kiosk, None),
        (reporter, None),
    ):
        task, echo = await dispatch(kiosk)
        if after_ack:
            assert (await kiosk.send("confirm", **echo))["success"]
        status = {**changes, "last_check_in": dt_util.utcnow().isoformat()} if changes else None
        assert (await source.send("report", status=status))["success"]
        await refused(task)
        await settle(kiosk.lab.hass)
        if changes and changes.get(GRANT) is False:
            assert kiosk.state(KEY).state == "off"
            with pytest.raises(HomeAssistantError, match="Remote Kiosk Mode"):
                await change(kiosk)
        else:
            assert kiosk.state(KEY).state == "unavailable"
            await change(kiosk)
        await silent(kiosk)
        await kiosk.report(**KIOSK)
        assert kiosk.state(KEY).state == "off"
        assert not (await kiosk.send("confirm", **echo))["success"]


async def test_invalid_replayed_and_stale_snapshots_fail_closed(kiosk):
    lab = kiosk.lab
    task, echo = await dispatch(kiosk)
    assert not (await kiosk.send("report", status="invalid"))["success"]
    await refused(task)
    assert not (await kiosk.send("confirm", **echo))["success"]
    await kiosk.report(**KIOSK)
    for invalid in (
        {KEY: 1},
        {GRANT: "true"},
        {"display_mode": "Unknown"},
        {"last_check_in": (dt_util.utcnow() - timedelta(minutes=8)).isoformat()},
        {"last_check_in": kiosk.state("diag_last_check_in").state},
    ):
        task, echo = await dispatch(kiosk)
        bad = {**KIOSK, "last_check_in": dt_util.utcnow().isoformat(), **invalid}
        assert not (await kiosk.send("report", status=bad))["success"]
        await refused(task)
        assert not (await kiosk.send("confirm", **echo))["success"]
        await settle(lab.hass)
        assert kiosk.state(KEY).state == "unavailable"
        await kiosk.report(**KIOSK)
    task, echo = await dispatch(kiosk)
    fleet = lab.view.runtime_data
    batch = fleet.batches[kiosk.install]
    batch.last -= timedelta(minutes=8)
    fleet.channels[kiosk.install].protection_stamp = batch.last
    # A new snapshot before the next periodic refresh cannot revive a stale request.
    await kiosk.report(**KIOSK)
    await refused(task)
    assert not (await kiosk.send("confirm", **echo))["success"]
    assert kiosk.state(KEY).state == "off"


async def test_delivery_timeout_no_retry_and_no_report_no_success(kiosk, monkeypatch):
    monkeypatch.setattr("custom_components.smartqasa_view.transport.RECEIPT_SECONDS", 0.12)
    task, echo = await dispatch(kiosk)
    await refused(task)
    assert not (await kiosk.send("confirm", **echo))["success"]
    assert kiosk.state(KEY).state == "off"
    await silent(kiosk)
    monkeypatch.setattr("custom_components.smartqasa_view.switch.PROTECTION_TIMEOUT", 0.15)
    task, echo = await dispatch(kiosk)
    assert (await kiosk.send("confirm", **echo))["success"]
    await refused(task)
    await settle(kiosk.lab.hass)
    assert kiosk.state(KEY).state == "unavailable"
    await silent(kiosk)
    # Late telemetry may reflect real local protection but cannot replay the expired grant.
    await kiosk.report(**{**KIOSK, KEY: True, "kiosk_mode": True})
    assert kiosk.state(KEY).state == "on"
    assert not (await kiosk.send("confirm", **echo))["success"]


async def test_disconnect_replacement_and_reload_demand_a_new_grant(kiosk):
    lab = kiosk.lab
    old = kiosk.controls()[KEY]
    task, echo = await dispatch(kiosk)
    await kiosk.ws.close()
    await refused(task)
    await settle(lab.hass)
    assert kiosk.state(KEY).state == "unavailable"
    await kiosk.subscribe()
    assert kiosk.state(KEY).state == "unavailable"
    await kiosk.report(**KIOSK)
    assert not (await kiosk.send("confirm", **echo))["success"]
    task, echo = await dispatch(kiosk)
    assert (await kiosk.send("confirm", **echo))["success"]
    other = Client(lab, "same", "Model", "Version", kiosk.key)
    assert (await other.open(subscribe=True))["success"]
    await refused(task)
    assert (await kiosk.ws.receive_json())["event"] == {"kind": "replaced"}
    assert other.state(KEY).state == "unavailable"
    await other.report(**KIOSK)
    assert not (await other.send("confirm", **echo))["success"]
    task, echo = await dispatch(other)
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await refused(task)
    await settle(lab.hass)
    assert (await other.ws.receive_json())["event"] == {"kind": "unavailable"}
    await other.subscribe()
    assert other.controls()[KEY] == old and other.state(KEY).state == "unavailable"
    await other.report(**KIOSK)
    assert not (await other.send("confirm", **echo))["success"]
    assert other.state(KEY).state == "off"
    task, echo = await dispatch(other)
    lab.hass.config_entries.async_remove_subentry(lab.view, other.row.subentry_id)
    await refused(task)
    await settle(lab.hass)
    assert (await other.ws.receive_json())["event"] == {"kind": "revoked"}
    assert not (await other.send("confirm", **echo))["success"]
    assert not other.entities()


@pytest.mark.parametrize("key", [KEY, "diag_display_mode", "diag_" + KEY, "diag_" + GRANT])
async def test_disabled_control_or_diagnostic_prevents_completion(kiosk, key):
    from homeassistant.helpers import entity_registry as er

    task, echo = await dispatch(kiosk)
    registry = er.async_get(kiosk.lab.hass)
    registry.async_update_entity(kiosk.entities()[key], disabled_by=er.RegistryEntryDisabler.USER)
    await settle(kiosk.lab.hass)
    assert not (await kiosk.send("confirm", **echo))["success"]
    await refused(task)


@pytest.mark.parametrize("owner", [False, True])
async def test_standard_and_provisioned_confirmation(kiosk, owner):
    def state(mode):
        return {**KIOSK, KEY: owner and mode, "kiosk_mode": mode, "view_device_owner": owner}

    await kiosk.report(**state(False))
    for enabled in (True, False):
        pending, echo = await dispatch(kiosk, "turn_on" if enabled else "turn_off")
        assert (await kiosk.send("confirm", **echo))["success"]
        await kiosk.report(**state(enabled))
        await pending
        assert kiosk.state(KEY).state == ("on" if enabled else "off")
        assert kiosk.state("diag_kiosk_mode").state == kiosk.state(KEY).state
        assert kiosk.state("diag_view_device_owner").state == ("on" if owner else "off")
        assert kiosk.state("diag_" + KEY).state == ("on" if enabled and owner else "off")


@pytest.mark.parametrize("change", [
    {"kiosk_mode": True},
    {"view_device_owner": False},
    {"view_device_owner": False, "kiosk_mode": True, KEY: True},
    {"view_device_owner": True, "kiosk_mode": True, KEY: False},
    {"view_device_owner": True, "kiosk_mode": False, KEY: True},
])
async def test_reject_partial_and_inconsistent_protection(kiosk, change):
    status = {"display_mode": "Kiosk", KEY: False, GRANT: True,
              **change, "last_check_in": dt_util.utcnow().isoformat()}
    assert not (await kiosk.send("report", status=status))["success"]
    assert kiosk.state(KEY).state == "unavailable"
