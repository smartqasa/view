"""Loopback Core tests for the dashboard-only binary handshake."""

import asyncio
import re
import time
from io import BytesIO

import pytest
import pytest_asyncio
from conftest import settle
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from PIL import Image

pytestmark = pytest.mark.asyncio
BUTTON = "capture_dashboard"
IMAGE = "last_dashboard"


def jpeg(size=(320, 180), color="navy", **kwargs):
    with BytesIO() as data:
        Image.new("RGB", size, color).save(data, "JPEG", **kwargs)
        return data.getvalue()


@pytest_asyncio.fixture
async def tablet(lab):
    """Different accounts. Only the tablet's non-admin user owns its registration."""
    lab.operator = await lab.hass.auth.async_get_owner()
    lab.tablet_user = await lab.hass.auth.async_create_user("Tablet", group_ids=[GROUP_ID_USER])
    refresh = await lab.hass.auth.async_create_refresh_token(
        lab.tablet_user, client_id="http://127.0.0.1/"
    )
    lab.operator_token = lab.token
    lab.token = lab.hass.auth.async_create_access_token(refresh)
    assert lab.operator.is_admin and not lab.tablet_user.is_admin
    await lab.setup()
    client = await lab.register("test", name="Office")
    await client.subscribe()
    await client.report(display_mode="Kiosk", dashboard_capture=True)
    assert set(client.controls()) == {"push_connected", "find_phone", "stop_ring", BUTTON, IMAGE}
    assert client.state(BUTTON).state != "unavailable"
    return client


async def press(client, *, context=None, target=None):
    await client.lab.hass.services.async_call(
        "button",
        "press",
        target or {"entity_id": client.controls()[BUTTON]},
        context=context or Context(user_id=client.lab.operator.id),
        blocking=True,
    )


async def dispatch(client):
    task = asyncio.create_task(press(client))
    incoming = asyncio.create_task(client.ws.receive_json())
    done, _ = await asyncio.wait([task, incoming], timeout=2, return_when=asyncio.FIRST_COMPLETED)
    if task in done:
        incoming.cancel()
        await task
        pytest.fail("The button did not wait for the actual capture")
    assert incoming in done
    event = incoming.result()
    assert event["id"] == 2 and event["type"] == "event"
    message = event["event"]
    assert message.pop("kind") == "command"
    assert set(message) == {"message", "data", "hass_confirm_id"}
    assert message["message"] == "view_capture_dashboard"
    assert set(message["data"]) == {"request_id", "issued_at"}
    assert re.fullmatch("[0-9a-f]{32}", message["data"]["request_id"])
    assert abs(time.time() - message["data"]["issued_at"]) < 5
    return task, message


async def grant(client):
    task, message = await dispatch(client)
    await client.confirm(message["hass_confirm_id"])
    response = await client.claim(message)
    assert response["success"], response.get("error")
    result = response["result"]
    assert result["request_id"] == message["data"]["request_id"]
    assert 1 <= result["handler_id"] <= 255
    return task, result


async def test_confirmed_capture_and_passive_native_proxy(tablet, caplog):
    assert tablet.state(IMAGE).state == "unavailable"
    before = dt_util.utcnow()
    task, result = await grant(tablet)
    assert not task.done() and tablet.state(IMAGE).state == "unavailable"
    data = jpeg()
    await tablet.send_frame(result, data)
    await asyncio.wait_for(task, 2)
    image = tablet.state(IMAGE)
    assert before <= dt_util.parse_datetime(image.state) <= dt_util.utcnow()
    assert tablet.state(BUTTON).attributes["capture_status"] == "Received"
    path = image.attributes["entity_picture"]
    assert path.startswith("/api/image_proxy/image.")
    for _ in range(2):
        async with tablet.lab.session.get(path) as response:
            assert response.status == 200 and response.content_type == "image/jpeg"
            assert Image.open(BytesIO(await response.read())).size == (320, 180)
    async with tablet.lab.session.get(path.split("?")[0]) as response:
        assert response.status in (401, 403)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(tablet.ws.receive_json(), 0.06)
    assert not tablet.lab.view.runtime_data.captures
    for value in (tablet.install, result["request_id"], str(data[:30])):
        assert value not in str(image) + str(tablet.state(BUTTON)) + caplog.text
    await settle(tablet.lab.hass)


async def test_only_an_explicit_administrator_press(tablet):
    from homeassistant.exceptions import Unauthorized

    with pytest.raises(Unauthorized):
        await press(tablet, context=Context(user_id=tablet.lab.tablet_user.id))
    for context, target in (
        (Context(), None),
        (Context(user_id=tablet.lab.operator.id, parent_id="script"), None),
        (None, {"entity_id": "all"}),
        (None, {"device_id": tablet.device.id}),
    ):
        with pytest.raises(HomeAssistantError):
            await press(tablet, context=context, target=target)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(tablet.ws.receive_json(), 0.05)
    assert not tablet.lab.view.runtime_data.captures
    assert tablet.state(IMAGE).state == "unavailable"


async def test_claim_bound_to_push_receipt_owner_and_exact_socket(tablet):
    """Even another device logged in as the tablet user cannot claim this one."""
    lab = tablet.lab
    peer = await lab.register("peer", name="Office")
    await peer.subscribe()
    await peer.report(display_mode="Kiosk", dashboard_capture=True)
    lab.token = lab.operator_token
    stranger = await lab.register("other-user")
    await stranger.subscribe()
    fake = {"data": {"request_id": "1" * 32}, "hass_confirm_id": "2" * 32}
    assert not (await tablet.claim(fake))["success"]
    task, message = await dispatch(tablet)
    assert not (await tablet.claim(message))["success"]
    await tablet.confirm(message["hass_confirm_id"])
    for device, overrides in (
        (stranger, {}),
        (peer, {}),
        (tablet, {"request_id": "0" * 32}),
        (tablet, {"confirm_id": "0" * 32}),
    ):
        denied = await device.claim(message, **overrides)
        assert not denied["success"]
        assert tablet.install not in str(denied)
    result = (await tablet.claim(message))["result"]
    assert not (await tablet.claim(message))["success"]
    await tablet.send_frame(result, jpeg())
    await asyncio.wait_for(task, 2)
    assert not (await tablet.claim(message))["success"]
    assert peer.state(IMAGE).state == "unavailable"
    assert tablet.state(IMAGE).state != "unavailable"
    # Replaying a consumed binary handler cannot replace the saved image.
    stamp = tablet.state(IMAGE).state
    await tablet.send_frame(result, jpeg(color="red"))
    assert not (await tablet.claim(message))["success"]
    assert tablet.state(IMAGE).state == stamp


@pytest.mark.parametrize("kind", ["declined", "wrong_id", "garbage", "too_large", "dimensions"])
async def test_failed_capture_preserves_last_image(tablet, monkeypatch, kind):
    monkeypatch.setattr("custom_components.smartqasa_view.button.COOLDOWN", 0)
    first, result = await grant(tablet)
    await tablet.send_frame(result, jpeg())
    await first
    previous = tablet.state(IMAGE)
    task, grant_id = await grant(tablet)
    data = {
        "declined": b"",
        "wrong_id": jpeg(),
        "garbage": b"not a jpeg",
        "too_large": b"x" * 524289,
        "dimensions": jpeg(size=(1601, 2)),
    }[kind]
    if kind == "wrong_id":
        grant_id["request_id"] = result["request_id"]
    await tablet.send_frame(grant_id, data)
    with pytest.raises(HomeAssistantError, match="declined" if kind == "declined" else "invalid"):
        await asyncio.wait_for(task, 2)
    assert tablet.state(IMAGE).state == previous.state
    assert tablet.state(IMAGE).attributes["entity_picture"] == previous.attributes["entity_picture"]
    assert tablet.state(BUTTON).attributes["capture_status"] != "Received"
    assert not tablet.lab.view.runtime_data.captures


async def test_receipt_is_not_completion_and_expired_claim_rejected(tablet, monkeypatch):
    monkeypatch.setattr("custom_components.smartqasa_view.capture.TIMEOUT", 0.18)
    task, message = await dispatch(tablet)
    await tablet.confirm(message["hass_confirm_id"])
    with pytest.raises(HomeAssistantError, match="ten seconds"):
        await press(tablet)
    assert tablet.state(BUTTON).attributes["capture_status"] == "Waiting for View"
    with pytest.raises(HomeAssistantError, match="timed out"):
        await asyncio.wait_for(task, 2)
    assert not (await tablet.claim(message))["success"]
    assert tablet.state(IMAGE).state == "unavailable"
    with pytest.raises(HomeAssistantError, match="ten seconds"):
        await press(tablet)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(tablet.ws.receive_json(), 0.05)


async def test_last_frame_replaced_revoked_and_not_restored(tablet, monkeypatch):
    monkeypatch.setattr("custom_components.smartqasa_view.button.COOLDOWN", 0)
    lab = tablet.lab
    registry = er.async_get(lab.hass)
    image_id = tablet.entities()[IMAGE]
    original = registry.async_get(image_id)
    assert original.hidden_by is er.RegistryEntryHider.INTEGRATION
    assert not original.disabled
    assert not registry.async_get(tablet.entities()[BUTTON]).hidden
    previous = None
    for color in ("orange", "green"):
        task, result = await grant(tablet)
        await tablet.send_frame(result, jpeg(color=color))
        await task
        latest = tablet.state(IMAGE)
        assert not registry.async_get(image_id).hidden
        assert registry.async_get(image_id).id == original.id
        if previous:
            assert latest.state != previous.state
            async with lab.session.get(previous.attributes["entity_picture"]) as expired:
                assert expired.status == 403
        previous = latest
    await tablet.report(display_mode="Kiosk", dashboard_capture=False)
    assert tablet.state(BUTTON).state == "unavailable"
    assert tablet.state(IMAGE).state == "unavailable"
    assert registry.async_get(image_id).hidden_by is er.RegistryEntryHider.INTEGRATION
    assert tablet.state("diag_dashboard_capture").state == "off"
    async with lab.session.get(previous.attributes["entity_picture"]) as revoked:
        assert revoked.status == 403
    await tablet.report(display_mode="Kiosk", dashboard_capture=True)
    assert tablet.state(IMAGE).state == "unavailable"
    task, result = await grant(tablet)
    await tablet.send_frame(result, jpeg())
    await task
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert tablet.state(IMAGE).state == "unavailable"
    assert registry.async_get(image_id).hidden_by is er.RegistryEntryHider.INTEGRATION
    assert "capture" in tablet.row.data["control_groups"]
    await tablet.subscribe()
    assert tablet.state(BUTTON).state == "unavailable"
    await tablet.report(display_mode="Kiosk", dashboard_capture=True)
    await tablet.disable(BUTTON)
    assert not tablet.lab.view.runtime_data.entities[tablet.install + "_" + BUTTON].linked


@pytest.mark.parametrize(
    "action", ["device_opt_out", BUTTON, IMAGE, "replace_socket", "unload", "remove"]
)
async def test_cancel_in_flight(tablet, action):
    task, result = await grant(tablet)
    lab = tablet.lab
    pending = lab.view.runtime_data.captures[result["request_id"]]
    if action == "device_opt_out":
        await tablet.send(
            "report",
            status={
                "display_mode": "Kiosk",
                "dashboard_capture": False,
                "last_check_in": dt_util.utcnow().isoformat(),
            },
        )
    elif action in (BUTTON, IMAGE):
        await tablet.disable(action)
    elif action == "replace_socket":
        await tablet.subscribe()
    elif action == "unload":
        await lab.hass.config_entries.async_unload(lab.view.entry_id)
    else:
        lab.hass.config_entries.async_remove_subentry(lab.view, tablet.row.subentry_id)
    with pytest.raises(HomeAssistantError, match="cancelled"):
        await asyncio.wait_for(task, 2)
    assert pending.cancelled and pending.unsubscribe is None
    assert not pending.image.available


async def test_jpeg_bounds_and_metadata(release):
    from custom_components.smartqasa_view.capture import validate_jpeg

    picture = jpeg(size=(1600, 900))
    assert validate_jpeg(picture)
    for bad in (
        picture + picture,
        picture[:256],
        b"\xff\xd8\xff\xd9",
        picture + b"sideband data",
        jpeg(size=(50, 1601)),
        jpeg(progressive=True),
        jpeg(exif=b"Exif\x00\x00private"),
    ):
        assert validate_jpeg(bad) is None
    assert b"private" not in validate_jpeg(jpeg(comment=b"private"))


async def test_compressed_dashboard_stays_within_memory_budget(release):
    from random import Random

    from custom_components.smartqasa_view.capture import MAX_BYTES, validate_jpeg

    pixels = Image.frombytes("L", (1280, 800), Random(42).randbytes(1280 * 800))
    with BytesIO() as output:
        pixels.save(output, "JPEG", quality=25)
        assert output.tell() < MAX_BYTES
        stored = validate_jpeg(output.getvalue())
    assert stored and len(stored) <= MAX_BYTES
    assert Image.open(BytesIO(stored)).size == pixels.size


async def test_stale_diagnostics_clear_prior_image(tablet):
    from datetime import timedelta

    task, result = await grant(tablet)
    await tablet.send_frame(result, jpeg())
    await task
    old_path = tablet.state(IMAGE).attributes["entity_picture"]
    batch = tablet.lab.view.runtime_data.batches[tablet.install]
    batch.last -= timedelta(minutes=8)
    tablet.lab.view.runtime_data.schedule()
    await settle(tablet.lab.hass)
    assert tablet.state(IMAGE).state == "unavailable"
    async with tablet.lab.session.get(old_path) as response:
        assert response.status == 403
    await tablet.report(display_mode="Kiosk", dashboard_capture=True)
    assert tablet.state(IMAGE).state == "unavailable"


@pytest.mark.parametrize("when", ["before_press", "after_claim"])
async def test_operator_must_retain_image_read_access(tablet, monkeypatch, when):
    from homeassistant.auth.permissions.const import POLICY_READ
    from homeassistant.exceptions import Unauthorized

    if when == "after_claim":
        task, result = await grant(tablet)
    permissions = type(tablet.lab.operator.permissions)
    check = permissions.check_entity
    image_id = tablet.controls()[IMAGE]

    def restrict(self, entity_id, policy):
        if entity_id == image_id and policy == POLICY_READ:
            return False
        return check(self, entity_id, policy)

    monkeypatch.setattr(permissions, "check_entity", restrict)
    if when == "before_press":
        with pytest.raises(Unauthorized):
            await press(tablet)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(tablet.ws.receive_json(), 0.05)
    else:
        await tablet.send_frame(result, jpeg())
        with pytest.raises(HomeAssistantError, match="cancelled"):
            await asyncio.wait_for(task, 2)
    assert tablet.state(IMAGE).state == "unavailable"
    assert not tablet.lab.view.runtime_data.captures


async def test_registration_version_never_grants_capture(lab):
    for version in ("0.1.0-beta.1", "0.1.0-beta.6", "9.9.9"):
        client = await lab.register(version, version=version)
        await client.subscribe()
        await client.report(display_mode="Kiosk", interactive=True, battery_level=50, charging=True)
        assert set(client.controls()) == {"push_connected", "find_phone", "stop_ring"}
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(client.ws.receive_json(), 0.04)


async def test_known_covered_screen_or_missing_consent(tablet):
    registry = er.async_get(tablet.lab.hass)
    button_id = tablet.entities()[BUTTON]
    for kwargs in (
        {"dashboard_capture": False},
        {"dashboard_capture": True, "interactive": False},
        {"dashboard_capture": True, "interactive": True, "screen_content": "Blank"},
        {"dashboard_capture": True, "interactive": True, "screen_content": "Screensaver"},
    ):
        await tablet.report(display_mode="Kiosk", **kwargs)
        assert tablet.state(BUTTON).state == "unavailable"
        assert registry.async_get(button_id).hidden_by is er.RegistryEntryHider.INTEGRATION
        await press(tablet)
    await tablet.report(
        display_mode="Kiosk", dashboard_capture=True, screen_content="Dashboard", interactive=True
    )
    assert tablet.state(BUTTON).state != "unavailable"
    assert not registry.async_get(button_id).hidden
    await tablet.report(display_mode="Phone", interactive=True, dashboard_capture=True)
    assert tablet.state(BUTTON).state == tablet.state(IMAGE).state == "unavailable"
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(tablet.ws.receive_json(), 0.05)


async def test_capture_visibility_follows_dashboard_and_keeps_user_choice(tablet):
    registry = er.async_get(tablet.lab.hass)
    button_id = "button.office_screen_image"
    registry.async_update_entity(tablet.entities()[BUTTON], new_entity_id=button_id)
    await settle(tablet.lab.hass)
    active = {"display_mode": "Kiosk", "dashboard_capture": True, "interactive": True}
    await tablet.report(**active, screen_content="Screensaver")
    assert registry.async_get(button_id).hidden_by is er.RegistryEntryHider.INTEGRATION
    await tablet.report(**active, screen_content="Dashboard")
    assert not registry.async_get(button_id).hidden
    await tablet.report(**active, screen_content="Screensaver")
    registry.async_update_entity(button_id, hidden_by=None)
    await settle(tablet.lab.hass)
    await tablet.report(**active, screen_content="Dashboard")
    await tablet.report(**active, screen_content="Screensaver")
    assert not registry.async_get(button_id).hidden
    assert tablet.state(BUTTON).state == "unavailable"
    assert not registry.async_get(button_id).disabled


async def test_stale_grant_rejects_late_upload(tablet, monkeypatch):
    monkeypatch.setattr("custom_components.smartqasa_view.capture.TIMEOUT", 0.25)
    task, result = await grant(tablet)
    pending = tablet.lab.view.runtime_data.captures[result["request_id"]]
    with pytest.raises(HomeAssistantError, match="timed out"):
        await asyncio.wait_for(task, 2)
    assert pending.unsubscribe is None
    await tablet.send_frame(result, jpeg())
    await asyncio.sleep(0.05)
    assert tablet.state(IMAGE).state == "unavailable"


async def test_replacement_socket_invalidates_prior_request(lab, tablet):
    from conftest import Client

    task, message = await dispatch(tablet)
    await tablet.confirm(message["hass_confirm_id"])
    # Same key and same owner, new delivery connection.
    other = Client(lab, "Another", "Model", "Test", key=tablet.key)
    await other.subscribe()
    assert (await tablet.ws.receive_json())["event"] == {"kind": "replaced"}
    assert not (await other.claim(message))["success"]
    assert not (await tablet.claim(message))["success"]
    with pytest.raises(HomeAssistantError, match="cancelled"):
        await asyncio.wait_for(task, 2)
    assert not lab.view.runtime_data.captures


async def test_claim_requires_an_active_owner(tablet):
    task, message = await dispatch(tablet)
    await tablet.confirm(message["hass_confirm_id"])
    await tablet.lab.hass.auth.async_deactivate_user(tablet.lab.tablet_user)
    tablet.lab.view.runtime_data.schedule()
    with pytest.raises(HomeAssistantError, match="cancelled"):
        await asyncio.wait_for(task, 2)
    assert not tablet.lab.view.runtime_data.captures


@pytest.mark.parametrize("leave_kiosk", [False, True])
async def test_opt_out_while_decoding_drops_result(tablet, monkeypatch, leave_kiosk):
    import threading

    from custom_components.smartqasa_view import capture

    process = capture.validate_jpeg
    started = threading.Event()
    resume = threading.Event()

    def wait_before_decode(data):
        started.set()
        resume.wait(3)
        return process(data)

    monkeypatch.setattr(capture, "validate_jpeg", wait_before_decode)
    task, result = await grant(tablet)
    await tablet.send_frame(result, jpeg())
    try:
        assert await asyncio.to_thread(started.wait, 2)
        result = await tablet.send(
            "report",
            status={
                "display_mode": "Phone" if leave_kiosk else "Kiosk",
                "dashboard_capture": leave_kiosk,
                "last_check_in": dt_util.utcnow().isoformat(),
            },
        )
        assert result["success"]
    finally:
        resume.set()
    with pytest.raises(HomeAssistantError, match="cancelled"):
        await asyncio.wait_for(task, 2)
    await settle(tablet.lab.hass)
    assert tablet.state(IMAGE).state == "unavailable"


@pytest.mark.parametrize("stage", ["claim", "frame"])
async def test_phone_cancels_capture_and_blocks_replay_after_return(tablet, stage, monkeypatch):
    monkeypatch.setattr("custom_components.smartqasa_view.button.COOLDOWN", 0)
    first, initial = await grant(tablet)
    await tablet.send_frame(initial, jpeg())
    await first
    old = tablet.state(IMAGE).attributes["entity_picture"]
    previous_image = tablet.lab.view.runtime_data.entities[f"{tablet.install}_{IMAGE}"]
    task, push = await dispatch(tablet)
    await tablet.confirm(push["hass_confirm_id"])
    if stage == "frame":
        result = (await tablet.claim(push))["result"]
    await tablet.send(
        "report",
        status={
            "display_mode": "Phone",
            "dashboard_capture": True,
            "last_check_in": dt_util.utcnow().isoformat(),
        },
    )
    with pytest.raises(HomeAssistantError, match="cancelled"):
        await asyncio.wait_for(task, 2)
    await settle(tablet.lab.hass)
    assert not previous_image.available
    assert not tablet.lab.view.runtime_data.captures
    assert not (await tablet.claim(push))["success"]
    assert tablet.state(BUTTON).state == tablet.state(IMAGE).state == "unavailable"
    assert not tablet.row.data.get("capture")
    async with tablet.lab.session.get(old) as expired:
        assert expired.status in (401, 403, 404)
    # A new Kiosk report, a retained sensor or a restored HA setting alone
    # must never reactivate the old image, request or tablet consent.
    await tablet.report(display_mode="Kiosk")
    assert tablet.state(BUTTON).state == "unavailable"
    assert not (await tablet.send("report", status={"dashboard_capture": True}))["success"]
    assert tablet.state(BUTTON).state == "unavailable"
    await tablet.report(display_mode="Kiosk", dashboard_capture=False)
    assert tablet.state(BUTTON).state == "unavailable"
    await tablet.report(display_mode="Kiosk", dashboard_capture=True)
    assert not (await tablet.claim(push))["success"]
    if stage == "frame":
        await tablet.send_frame(result, jpeg(color="red"))
    assert tablet.state(IMAGE).state == "unavailable"
    second, fresh = await grant(tablet)
    await tablet.send_frame(fresh, jpeg(color="green"))
    await second
    assert tablet.state(IMAGE).state != "unavailable"
    async with tablet.lab.session.get(old) as expired:
        assert expired.status == 403


async def test_no_unconfirmed_or_offline_requests(tablet):
    await tablet.ws.close()
    await settle(tablet.lab.hass)
    assert tablet.state(BUTTON).state == "unavailable"
    await press(tablet)
    assert (await tablet.open(subscribe=False))["success"]
    assert not (await tablet.send(
        "report", status={"display_mode": "Kiosk", "dashboard_capture": True}
    ))["success"]
    # Re-evaluate the channel even if Core coalesced two check-ins within one second.
    tablet.lab.view.runtime_data.schedule()
    await settle(tablet.lab.hass)
    assert tablet.state(BUTTON).state == "unavailable"
    assert not tablet.lab.view.runtime_data.captures


async def test_raw_notification_cannot_authorize_a_claim(tablet):
    await tablet.call("notify", "send_message", message="view_capture_dashboard")
    event = (await asyncio.wait_for(tablet.ws.receive_json(), 2))["event"]
    assert event["kind"] == "notification" and "data" not in event
    await tablet.confirm(event["hass_confirm_id"])
    event["data"] = {"request_id": "b" * 32}
    assert not (await tablet.claim(event))["success"]
    assert tablet.state(IMAGE).state == "unavailable"
    assert not tablet.lab.view.runtime_data.captures


async def test_authenticated_proxy_enforces_image_read_permission(tablet, monkeypatch):
    from homeassistant.auth.permissions.const import POLICY_READ

    task, result = await grant(tablet)
    await tablet.send_frame(result, jpeg())
    await task
    lab = tablet.lab
    state = tablet.state(IMAGE)
    path = state.attributes["entity_picture"].split("?")[0]
    headers = {"Authorization": f"Bearer {lab.token}"}
    async with lab.session.get(path, headers=headers) as allowed:
        assert allowed.status == 200
    permissions = type(lab.tablet_user.permissions)
    check = permissions.check_entity

    def restrict(self, entity_id, policy):
        if entity_id == state.entity_id and policy == POLICY_READ:
            return False
        return check(self, entity_id, policy)

    monkeypatch.setattr(permissions, "check_entity", restrict)
    async with lab.session.get(path, headers=headers) as denied:
        assert denied.status == 403


async def test_global_upload_budget_and_independent_devices(tablet, monkeypatch):
    monkeypatch.setattr("custom_components.smartqasa_view.capture.MAX_PENDING", 2)
    lab = tablet.lab
    second = await lab.register("second", name="Office")
    third = await lab.register("third", name="Office")
    for peer in [second, third]:
        await peer.subscribe()
        await peer.report(display_mode="Kiosk", dashboard_capture=True)
    first_task, first_result = await grant(tablet)
    next_task, second_result = await grant(second)
    with pytest.raises(HomeAssistantError, match="in progress"):
        await press(third)
    assert len(lab.view.runtime_data.captures) == 2
    await second.send_frame(second_result, jpeg(size=(44, 55)))
    await tablet.send_frame(first_result, jpeg(size=(88, 99)))
    await asyncio.gather(first_task, next_task)
    for client, size in [(tablet, (88, 99)), (second, (44, 55))]:
        async with lab.session.get(client.state(IMAGE).attributes["entity_picture"]) as response:
            assert Image.open(BytesIO(await response.read())).size == size
    assert not lab.view.runtime_data.captures
    assert third.state(IMAGE).state == "unavailable"


async def test_no_receipt_no_retry_or_image(tablet, monkeypatch):
    monkeypatch.setattr("custom_components.smartqasa_view.transport.RECEIPT_SECONDS", 0.08)
    task, message = await dispatch(tablet)
    with pytest.raises(HomeAssistantError, match="cancelled"):
        await asyncio.wait_for(task, 2)
    assert not tablet.lab.view.runtime_data.captures
    await tablet.subscribe()
    assert not (await tablet.claim(message))["success"]
    assert tablet.state(IMAGE).state == "unavailable"
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(tablet.ws.receive_json(), 0.06)


@pytest.mark.parametrize("disabled", [BUTTON, IMAGE, "disconnect"])
async def test_disabled_capture_rejects_request_and_stale_url(tablet, monkeypatch, disabled):
    from homeassistant.helpers import entity_registry as er

    monkeypatch.setattr("custom_components.smartqasa_view.button.COOLDOWN", 0)
    task, result = await grant(tablet)
    await tablet.send_frame(result, jpeg())
    await task
    state = tablet.state(IMAGE)
    registry = er.async_get(tablet.lab.hass)
    if disabled == "disconnect":
        await tablet.ws.close()
    else:
        registry.async_update_entity(
            tablet.entities()[disabled], disabled_by=er.RegistryEntryDisabler.USER
        )
    await settle(tablet.lab.hass)
    async with tablet.lab.session.get(state.attributes["entity_picture"]) as expired:
        assert expired.status in (401, 403, 404)
    if disabled != BUTTON:
        assert tablet.state(BUTTON).state == "unavailable"
        await press(tablet)
    if disabled != IMAGE:
        assert tablet.state(IMAGE).state == "unavailable"
    with pytest.raises(HomeAssistantError):
        tablet.lab.view.runtime_data.entities[f"{tablet.install}_{BUTTON}"].request()
    assert not tablet.lab.view.runtime_data.captures


async def test_native_device_controls_in_browser(tablet, unused_tcp_port, monkeypatch):
    """Use the real device page with a non-admin tablet and an administrator browser."""
    import json
    import os
    from pathlib import Path

    from homeassistant.components.onboarding import (
        STEPS,
        STORAGE_KEY,
        STORAGE_VERSION,
        OnboardingStorage,
    )
    from homeassistant.setup import async_setup_component

    playwright = pytest.importorskip("playwright.async_api")
    lab = tablet.lab
    from custom_components.smartqasa_view import button

    monkeypatch.setattr(button, "COOLDOWN", 0)
    await OnboardingStorage(lab.hass, STORAGE_VERSION, STORAGE_KEY, private=True).async_save(
        {"done": STEPS}
    )
    for component in ("labs", "logger", "brands", "frontend"):
        assert await async_setup_component(lab.hass, component, {})
    await tablet.subscribe(permissions={"finder": False, "reboot": False})
    readings = {
        "display_mode": "Kiosk",
        "dashboard_capture": True,
        "screen_content": "Dashboard",
        "interactive": True,
        "view_installed": "0.1.0-beta.12",
        "view_latest": "0.1.0-beta.12",
        "view_update_status": "Up to date",
        "view_channel": "Beta",
        "view_remote_updates": True,
        "view_remote_maintenance": True,
        "view_available": False,
        "view_overnight": False,
        "kiosk_mode": True,
        "view_device_owner": True,
        "kiosk_protection": True,
        "view_remote_kiosk_protection": False,
    }
    await tablet.report(**readings)
    base = f"http://127.0.0.1:{unused_tcp_port}"
    tokens = {
        "hassUrl": base,
        "clientId": base + "/",
        "access_token": lab.operator_token,
        "expires": (time.time() + 1800) * 1000,
        "expires_in": 1800,
        "refresh_token": "",
        "token_type": "Bearer",
    }
    async with playwright.async_playwright() as play:
        executable = os.getenv("VIEW_TEST_CHROMIUM", play.chromium.executable_path)
        if not Path(executable).is_file():
            pytest.skip("Install Chromium or set VIEW_TEST_CHROMIUM")
        browser = await play.chromium.launch(executable_path=executable)
        try:
            page = await browser.new_page(has_touch=True)
            page.set_default_timeout(6000)
            await page.route(
                "**/*",
                lambda route: (
                    route.continue_() if route.request.url.startswith(base + "/") else route.abort()
                ),
            )
            await page.add_init_script(
                f"localStorage.setItem('hassTokens', JSON.stringify({json.dumps(tokens)}))"
            )
            await page.goto(base + "/config/devices/device/" + tablet.device.id)
            await page.get_by_role("button", name="Confirm", exact=True).click()
            for content in ("Dashboard", "Screensaver", "Blank", "Dashboard"):
                readings.update(screen_content=content)
                await tablet.report(**readings)
                await page.get_by_role(
                    "button", name=f"Display · Content {content}", exact=True
                ).wait_for()
            updates = page.get_by_role("switch", name=re.compile("Updates · Automatic"))
            await playwright.expect(updates).not_to_be_checked()
            item = page.get_by_role("listitem").filter(has_text="Restart View")
            await item.get_by_role("button", name="Press", exact=True).click()
            event = await tablet.receipt()
            assert event["message"] == "view_maintenance"
            assert event["data"]["command"] == "restart"

            def reported(value):
                state = "on" if value else "off"
                assert tablet.state("view_overnight").state == state
                assert tablet.state("diag_view_overnight").state == state
                assert tablet.state("update_view").attributes["auto_update"] is value

            for desired in (True, False):
                if not desired:
                    readings.update(interactive=False, screen_content="Blank")
                    await tablet.report(**readings)
                await updates.scroll_into_view_if_needed()
                box = await updates.bounding_box()
                await page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                event = await tablet.receipt()
                assert event["message"] == "view_maintenance"
                assert event["data"]["command"] == ("overnight_on" if desired else "overnight_off")
                assert set(event["data"]) == {"issued_at", "command", "request_id"}
                reported(not desired)
                stale = {**readings, "last_check_in": dt_util.utcnow().isoformat()}
                assert (await tablet.send("report", status=stale))["success"]
                reported(not desired)
                # Enabling the schedule starts an automatic update check.
                readings.update(view_overnight=desired, view_update_status="Checking")
                await tablet.report(**readings)
                assert tablet.state("view_overnight").state == ("on" if desired else "off")
                await playwright.expect(updates).to_be_checked(checked=desired)
                readings.update(view_update_status="Up to date")
                await tablet.report(**readings)
                reported(desired)
                await playwright.expect(updates).to_be_checked(checked=desired)
            readings.update(interactive=True, screen_content="Dashboard")
            await tablet.report(**readings)
            item = page.get_by_role("listitem").filter(has_text="Screen capture")
            press_button = item.get_by_role("button", name="Press", exact=True)
            previous = tablet.state(IMAGE).state
            for width, height in ((640, 360), (540, 960)):
                await press_button.click()
                event = await asyncio.wait_for(tablet.ws.receive_json(), 3)
                message = event["event"]
                assert message["kind"] == "command"
                assert message["message"] == "view_capture_dashboard"
                await tablet.confirm(message["hass_confirm_id"])
                claim = await tablet.claim(message)
                assert claim["success"]
                await tablet.send_frame(claim["result"], jpeg((width, height)))
                async with asyncio.timeout(3):
                    while tablet.state(BUTTON).attributes["capture_status"] != "Received":
                        await asyncio.sleep(0.01)
                assert tablet.state(IMAGE).state != previous
                previous = tablet.state(IMAGE).state
                await page.get_by_text("Last dashboard image", exact=True).first.click()
                image = page.get_by_role("img", name="Office Last dashboard image", exact=True)
                await playwright.expect(image).to_be_visible()
                await playwright.expect(image).to_have_js_property("naturalWidth", width)
                await playwright.expect(image).to_have_js_property("naturalHeight", height)
                await page.get_by_role("button", name="Close", exact=True).last.click()
                await playwright.expect(image).to_have_count(0)
                with pytest.raises(TimeoutError):
                    await asyncio.wait_for(tablet.ws.receive_json(), 0.08)
        finally:
            await browser.close()
