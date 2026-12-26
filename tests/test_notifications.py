"""Exercise real HA action discovery, delivery, receipts and registration isolation."""

import asyncio
import time

import pytest
from conftest import Client, settle
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.core import Context, callback
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.service import async_get_all_descriptions

pytestmark = pytest.mark.asyncio

RECEIVED = "mobile_app_notification_received"
ACTION = "mobile_app_notification_action"
STATUS = "smartqasa_view_notification_status"
BUTTONS = [{"action": "CLOSE", "title": "Close"}, {"action": "REPLY", "title": "Reply"}]


def events(hass, event):
    recorded = []

    @callback
    def listener(value):
        recorded.append(dict(value.data))

    hass.bus.async_listen(event, listener)
    return recorded


def registered(lab):
    return {
        name
        for name in lab.hass.services.async_services_for_domain("notify")
        if name.startswith("view_")
    }


async def send(
    client, message="Garage open", *, service="view_office", confirm=True, **data
):
    await client.lab.hass.services.async_call(
        "notify",
        service,
        {"message": message, "title": "Test", "data": data},
        blocking=True,
    )
    event = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]
    assert event["kind"] == "notification" and event["message"] == message
    assert abs(time.time() - event["issued_at"]) < 5
    if confirm:
        await client.confirm(event["hass_confirm_id"])
    return event


async def act(client, event, action="CLOSE", **fields):
    return (
        await client.send(
            "notification_action",
            action=action,
            confirm_id=event["hass_confirm_id"],
            **fields,
        )
    )["success"]


async def status(client, event, value="posted"):
    return (
        await client.send(
            "notification_status", status=value, confirm_id=event["hass_confirm_id"]
        )
    )["success"]


async def test_actions_appear_rename_disable_remove_and_unload(lab):
    first = await lab.register("First")
    other = await lab.register("Other")
    assert registered(lab) == {"view_office", "view_office_2"}
    services = (await async_get_all_descriptions(lab.hass))["notify"]
    assert set(services["view_office"]["fields"]) == {"message", "title", "data"}
    assert "send_message" in services
    with pytest.raises(HomeAssistantError, match="connected"):
        await send(first)
    await first.subscribe(notifications_v1=True)
    await other.subscribe(notifications_v1=True)
    dr.async_get(lab.hass).async_update_device(
        first.device.id, name_by_user="Wall Tablet"
    )
    await settle(lab.hass)
    assert registered(lab) == {"view_wall_tablet", "view_office_2"}
    await send(first, service="view_wall_tablet")
    await send(other, service="view_office_2")
    await other.disable("notify")
    assert registered(lab) == {"view_wall_tablet"}
    lab.hass.config_entries.async_remove_subentry(lab.view, first.row.subentry_id)
    await settle(lab.hass)
    assert not registered(lab)
    third = await lab.register("New", name="New Device")
    await third.subscribe(notifications_v1=True)
    assert registered(lab) == {"view_new_device"}
    await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert registered(lab) == {"view_new_device"}
    assert await lab.hass.config_entries.async_unload(lab.view.entry_id)
    await settle(lab.hass)
    assert not registered(lab)


async def test_do_not_overwrite_other_integrations_or_bypass_entity_permissions(
    lab, monkeypatch
):
    await lab.setup()
    services = lab.hass.services
    services.async_register("notify", "view_office", lambda _call: None)
    original = services.async_services_for_domain("notify")["view_office"]
    client = await lab.register("Test")
    await client.subscribe(notifications_v1=True)
    our_name = f"view_office_{client.device.id[-8:]}"
    assert registered(lab) == {"view_office", our_name}
    owner = await lab.hass.auth.async_get_owner()
    permissions = type(owner.permissions)
    check = permissions.check_entity

    def restrict(self, entity_id, policy):
        if entity_id == client.entities()["notify"] and policy == POLICY_CONTROL:
            return False
        return check(self, entity_id, policy)

    monkeypatch.setattr(permissions, "check_entity", restrict)
    with pytest.raises(Unauthorized):
        await services.async_call(
            "notify",
            our_name,
            {"message": "Hi"},
            context=Context(user_id=owner.id),
            blocking=True,
        )
    with pytest.raises(ServiceValidationError):
        await services.async_call(
            "notify", our_name, {"message": "Hi", "target": ["someone"]}, blocking=True
        )
    assert not lab.view.runtime_data.channels[client.install].pending
    assert await lab.hass.config_entries.async_unload(lab.view.entry_id)
    assert services.async_services_for_domain("notify")["view_office"] is original
    assert registered(lab) == {"view_office"}


async def test_rich_and_plain_paths_are_distinct(lab):
    client = await lab.register("Test")
    await client.subscribe(notifications_v1=True)
    for text in ("TTS", "remove_channel", "clear_notification", "view_maintenance"):
        await client.call("notify", "send_message", message=text)
        assert await client.receipt("notification") == {"message": text}
    event = await send(
        client,
        tag="garage",
        channel="Garage",
        group="Doors",
        sticky="true",
        persistent=True,
        visibility="private",
        clickAction="/dashboard-main/home?tab=garage#door",
        image="/api/camera_proxy/camera.garage",
        timeout="300",
        priority="high",
        ttl=0,
        subject="West door",
        color="#FF1200",
        ledColor="red",
        alert_once="false",
        vibrationPattern="100, 500, 100",
        importance="max",
        actions=[
            *BUTTONS,
            {"action": "URI", "title": "View", "uri": "/lovelace/garage"},
        ],
    )
    assert event["title"] == "Test"
    assert event["data"]["sticky"] is True
    assert event["data"]["alert_once"] is False
    assert event["data"]["timeout"] == 300
    assert event["data"]["vibrationPattern"] == "100,500,100"
    assert event["data"]["actions"][0] == BUTTONS[0]
    assert not await act(client, event, "URI")
    assert client.state("notify").state != "unknown"
    assert (await send(client))["data"] == {}
    for path in ("/portal", "/smartqasa-portal"):
        assert (await send(client, uri=path))["data"] == {"clickAction": path}


async def test_only_confirmed_registration_gets_one_tap_across_reconnect(lab):
    first = await lab.register("First")
    other = await lab.register("Other", name="Lobby")
    await first.subscribe(notifications_v1=True)
    await other.subscribe(notifications_v1=True)
    taps, received, posted = (
        events(lab.hass, name) for name in (ACTION, RECEIVED, STATUS)
    )
    event = await send(
        first, actions=BUTTONS, confirmation=True, confirm=False, tag="door"
    )
    assert not await act(first, event) and not await status(first, event)
    assert not taps and not received and not posted
    await first.confirm(event["hass_confirm_id"])
    assert received == [{"device_id": first.device.id, "tag": "door"}]
    assert not posted
    assert not await status(other, event) and not await status(
        first, event, "speech_requested"
    )
    assert await status(first, event)
    assert not await status(first, event)
    assert posted == [{"device_id": first.device.id, "tag": "door", "status": "posted"}]
    assert not await act(other, event) and not await act(first, event, "INJECTED")
    assert not await act(first, event, reply_text="spoof")
    assert not await act(first, event, device_id=other.device.id)
    extra = Client(lab, "same", "model", "version", first.key)
    assert (await extra.open())["success"]
    assert not await act(extra, event)
    await first.subscribe(notifications_v1=True)
    assert await act(first, event)
    assert taps == [{"device_id": first.device.id, "action": "CLOSE", "tag": "door"}]
    assert not await act(first, event, "REPLY", reply_text="Another action")
    assert not await act(first, event)


async def test_tag_replacement_clear_and_expiry_are_local_to_one_registration(lab):
    first = await lab.register("First")
    other = await lab.register("Other", name="Lobby")
    await first.subscribe(notifications_v1=True)
    await other.subscribe(notifications_v1=True)
    old = await send(first, tag="alarm", actions=BUTTONS)
    second = await send(other, service="view_lobby", tag="alarm", actions=BUTTONS)
    newest = await send(first, tag="alarm", actions=BUTTONS)
    assert not await act(first, old)
    clear = await send(first, "clear_notification", tag="alarm")
    assert await status(first, clear, "cleared")
    assert not await act(first, newest) and await act(other, second)
    early = await send(first, tag="race", actions=BUTTONS, confirm=False)
    await send(first, tag="race")
    assert not (await first.send("confirm", confirm_id=early["hass_confirm_id"]))[
        "success"
    ]
    exp = await send(first, timeout=5, actions=BUTTONS)
    record = lab.view.runtime_data.notifications.deliveries[first.install][
        exp["hass_confirm_id"]
    ]
    assert record.deadline == record.sent + 5
    record.deadline = lab.hass.loop.time() - 1
    assert not await act(first, exp)
    blocked = await send(first, actions=BUTTONS)
    assert await status(first, blocked, "blocked")
    assert not await act(first, blocked)
    old_status = await send(first)
    await first.subscribe(notifications_v1=True)
    assert not await status(first, old_status)


async def test_text_input_status_and_channel_removal(lab):
    client = await lab.register("Home")
    await client.subscribe(notifications_v1=True)
    replies = events(lab.hass, ACTION)
    confirmations = events(lab.hass, RECEIVED)
    for button in (
        BUTTONS[1],
        {
            "action": "ASK",
            "title": "Ask",
            "behavior": "textInput",
            "authenticationRequired": True,
            "textInputPlaceholder": "Type here",
        },
    ):
        event = await send(client, actions=[button])
        assert not await act(client, event, button["action"])
        assert not await act(client, event, button["action"], reply_text="x" * 4001)
        assert await act(client, event, button["action"], reply_text="One reply")
        assert replies[-1] == {
            "device_id": client.device.id,
            "action": button["action"],
            "reply_text": "One reply",
        }
    message = await send(
        client, "TTS", tts_text="Doorbell", media_stream="alarm_stream"
    )
    assert await status(client, message, "speech_requested")
    first = await send(client, actions=BUTTONS, channel="Custom")
    removed = await send(client, "remove_channel", channel="Custom")
    assert not await act(client, first)
    assert await status(client, removed, "channel_removed")
    assert not confirmations


async def test_invalid_payloads_are_never_dispatched(lab):
    client = await lab.register("Home")
    await client.subscribe(notifications_v1=True)
    for message, data in [
        ("clear_notification", {}),
        ("remove_channel", {}),
        ("remove_channel", {"channel": "General"}),
        ("TTS", {}),
        ("command_activity", {}),
        ("view_maintenance", {}),
        ("TTS", {"tts_text": "Hi", "media_stream": "alarm_stream_max"}),
        ("Hi", {"priority": []}),
        ("Hi", {"nested": {}}),
        ("Hi", {"timeout": True}),
        ("Hi", {"vibrationPattern": "0,70000"}),
        ("Hi", {"tag": "x" * 129}),
        ("Hi", {"actions": BUTTONS * 2}),
        ("Hi", {"actions": [BUTTONS[0], BUTTONS[0]]}),
        (
            "Hi",
            {"actions": [{"title": "Go", "action": "URI", "uri": "intent://outside"}]},
        ),
        ("Hi", {"clickAction": "/auth/authorize"}),
        ("Hi", {"url": "//external"}),
        ("Hi", {"uri": "/dashboard-main/../admin"}),
        ("Hi", {"uri": "/lovelace?token=x"}),
        ("Hi", {"image": "/api/config"}),
        ("Hi", {"image": "/local/%2e%2e/auth"}),
        ("Hi", {"image": "file:///private"}),
        ("Hi", {"image": "/local/%252fetc"}),
        (
            "Hi",
            {
                "actions": [
                    {"action": "VIEW", "title": "View", "authenticationRequired": 1}
                ]
            },
        ),
    ]:
        with pytest.raises(ServiceValidationError):
            await send(client, message, **data)
    assert not lab.view.runtime_data.channels[client.install].pending


async def test_mixed_fleet_requires_opt_in_from_every_subscription(lab):
    client = await lab.register("Mixed fleet")
    assert not (await client.open(notifications_v1=True))["success"]
    assert not (await client.open(subscribe=True, notifications_v1=1))["success"]
    await client.subscribe(notifications_v1=True)
    previous = await send(client, actions=BUTTONS)
    await client.subscribe()
    assert not await act(client, previous)
    with pytest.raises(HomeAssistantError, match="Update View"):
        await send(client, "clear_notification", tag="door")
    await client.call("notify", "send_message", message="Basic")
    assert await client.receipt("notification") == {"message": "Basic"}
    await client.subscribe(notifications_v1=True)
    assert await status(client, await send(client))


V2 = {"notifications_v1": True, "notifications_v2": True}
CLEARED = "mobile_app_notification_cleared"


async def dismiss(client, event, **extra):
    return (
        await client.send(
            "notification_cleared", confirm_id=event["hass_confirm_id"], **extra
        )
    )["success"]


async def test_advanced_notifications_negotiate_on_each_subscription(lab):
    client = await lab.register("View")
    for options in (
        {"notifications_v2": True},
        {**V2, "notifications_v2": 1},
        {**V2, "notifications_v2": False},
        {**V2, "enroll": True},
    ):
        assert not (await client.open(subscribe=True, **options))["success"]
    assert not (await client.open(**V2))["success"]
    await client.subscribe(notifications_v1=True)
    legacy = await send(client, tag="door")
    assert "formatted" not in legacy
    assert await status(client, legacy)
    assert not await dismiss(client, legacy)
    for message, data in (
        ("command_stop_tts", {}),
        ("Progress", {"progress": 0}),
        ("Timer", {"when": 0}),
        ("Logo", {"icon_url": "/local/icon.png"}),
        ("Icon", {"notification_icon": "mdi:cellphone"}),
    ):
        with pytest.raises(HomeAssistantError, match="Update View"):
            await send(client, message, **data)
    assert not lab.view.runtime_data.channels[client.install].pending
    await client.subscribe(**V2)
    assert not await dismiss(client, legacy)
    event = await send(client, progress=1)
    assert await status(client, event)
    await client.subscribe(notifications_v1=True)
    assert not await dismiss(client, event)
    await client.subscribe(**V2)
    assert await dismiss(client, event)


async def test_chronometers_icons_and_progress_use_existing_notify_action(lab):
    client = await lab.register("Managed")
    await client.subscribe(**V2)
    event = await send(
        client,
        "<b>Transfer</b> in progress",
        chronometer="true",
        when="120",
        when_relative="True",
        progress="6",
        progress_max="32",
        progress_indeterminate="false",
        notification_icon="mdi:battery-10",
        icon_url="/local/icon.png",
        ttl="30",
        tag="transfer",
    )
    assert event["formatted"] is True and "stop_speech" not in event
    assert event["data"] == {
        "chronometer": True,
        "when": 120,
        "when_relative": True,
        "progress": 6,
        "progress_max": 32,
        "progress_indeterminate": False,
        "notification_icon": "mdi:battery-10",
        "icon_url": "/local/icon.png",
        "tag": "transfer",
        "ttl": 30,
    }
    for options in (
        {"when": 4_102_444_800, "chronometer": True},
        {"when": -10, "when_relative": True, "chronometer": True},
        {"progress": 0},
        {"progress": 1},
        {"progress": -1},
        {"progress": 0, "progress_indeterminate": True},
        {"icon_url": "/media/icons/test.png"},
        {"icon_url": "/api/camera_proxy/camera.front"},
        {"icon_url": "/api/image_proxy/image.dog"},
    ):
        assert (await send(client, **options))["data"] == options
    assert (await send(client, progress_indeterminate=True))["data"] == {
        "progress": 0,
        "progress_indeterminate": True,
    }


async def test_advanced_options_reject_malformed_values_before_delivery(lab):
    client = await lab.register("Kiosk")
    await client.subscribe(**V2)
    for options in (
        {"chronometer": True},
        {"when_relative": True},
        {"when": True},
        {"when": 1.5},
        {"when": 253_402_300_800},
        {"when": -1},
        {"when": -2_419_201, "when_relative": True},
        {"when": 2_419_201, "when_relative": True},
        {"when": "2" * 1000},
        {"when": 120, "chronometer": 1},
        {"progress": True},
        {"progress": -2},
        {"progress": 2},
        {"progress": 33, "progress_max": 32},
        {"progress_max": 5},
        {"progress": 0, "progress_max": 0},
        {"progress": 1, "progress_max": 2_147_483_648},
        {"progress": -1, "progress_indeterminate": True},
        {"progress_indeterminate": "yes"},
        {"notification_icon": "home"},
        {"notification_icon": "mdi:home/../../x"},
        {"notification_icon": "mdi:" + "x" * 125},
        {"icon_url": "https://other.invalid/local/icon.png"},
        {"icon_url": "//other.invalid/local/icon.png"},
        {"icon_url": "/local/%2e%2e/secret"},
        {"icon_url": "/local/%2f%2fhost"},
        {"icon_url": "/local/a#x"},
        {"icon_url": "/api/config"},
        {"icon_url": "/media/door.png?%74oken=secret"},
        {"icon_url": "/media/door.png?authSig=secret"},
        {"html": True},
        {"timeout": 2_419_201, "progress": 0},
    ):
        with pytest.raises(ServiceValidationError):
            await send(client, **options)
    for message, options in (
        ("command_stop_tts", {"tts_text": "replacement"}),
        ("command_stop_tts", {"progress": 1}),
        ("command_stop_tts", {"tag": "x"}),
        ("command_stop_tts_extra", {}),
        ("command_activity", {}),
        (" COMMAND_STOP_TTS", {}),
        ("TTS", {"tts_text": "Hello", "icon_url": "/local/icon.png"}),
    ):
        with pytest.raises(ServiceValidationError):
            await send(client, message, **options)
    assert not lab.view.runtime_data.channels[client.install].pending


async def test_tts_stop_is_scoped_to_a_structured_request(lab):
    client = await lab.register("View")
    await client.subscribe(**V2)
    statuses = events(lab.hass, STATUS)
    await client.call("notify", "send_message", message="command_stop_tts")
    assert await client.receipt("notification") == {"message": "command_stop_tts"}
    await lab.hass.services.async_call(
        "notify", "view_office", {"message": "command_stop_tts"}, blocking=True
    )
    stop = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]
    assert stop["stop_speech"] is True and "formatted" not in stop
    assert stop["message"] == "command_stop_tts" and stop["data"] == {}
    await client.confirm(stop["hass_confirm_id"])
    assert not await status(client, stop)
    assert await status(client, stop, "speech_stopped")
    assert not await dismiss(client, stop)
    assert statuses == [{"device_id": client.device.id, "status": "speech_stopped"}]


async def test_dismissal_requires_posted_receipt_and_consumes_all_buttons(lab):
    client = await lab.register("Phone")
    other = await lab.register("Tablet", name="Lobby")
    await client.subscribe(**V2)
    await other.subscribe(**V2)
    cleared = events(lab.hass, CLEARED)
    actions = events(lab.hass, ACTION)
    event = await send(
        client, tag="door", channel="Garage", actions=BUTTONS, confirm=False
    )
    assert not await dismiss(client, event)
    await client.confirm(event["hass_confirm_id"])
    assert not await dismiss(client, event)
    assert await status(client, event)
    assert not await dismiss(other, event)
    assert not await dismiss(client, event, device_id=other.device.id)
    assert not await dismiss(client, event, tag="spoof")
    assert not await dismiss(client, event, action="CLOSE")
    assert not cleared
    assert await dismiss(client, event)
    assert not await dismiss(client, event)
    assert not await act(client, event)
    assert not await act(client, event, "REPLY", reply_text="too late")
    assert not actions
    assert cleared == [
        {"device_id": client.device.id, "tag": "door", "channel": "Garage"}
    ]
    second = await send(client, actions=BUTTONS)
    assert await status(client, second)
    assert await act(client, second)
    assert not await dismiss(client, second)
    early = await send(client, actions=BUTTONS)
    assert await act(client, early)
    assert await status(client, early)
    assert not await dismiss(client, early)
    assert len(actions) == 2 and len(cleared) == 1


async def test_clear_all_accepts_each_live_untagged_receipt_once(lab):
    client = await lab.register("Kiosk")
    await client.subscribe(**V2)
    cleared = events(lab.hass, CLEARED)
    posted = [await send(client) for _ in range(3)]
    for event in posted:
        assert await status(client, event)
    fleet = lab.view.runtime_data
    fleet.notifications.prune(fleet)
    for event in reversed(posted):
        assert await dismiss(client, event)
        assert not await dismiss(client, event)
    assert cleared == [{"device_id": client.device.id}] * 3
    fleet.notifications.prune(fleet)
    assert client.install not in fleet.notifications.deliveries


async def test_failed_expired_replaced_and_remote_clears_never_report_a_swipe(lab):
    client = await lab.register("Managed")
    await client.subscribe(**V2)
    cleared = events(lab.hass, CLEARED)
    for value in ("failed", "blocked"):
        event = await send(client)
        assert await status(client, event, value)
        assert not await dismiss(client, event)
    old = await send(client, tag="transfer", progress=0)
    assert await status(client, old)
    new = await send(client, tag="transfer", progress=1)
    assert await status(client, new)
    assert not await dismiss(client, old)
    clear = await send(client, "clear_notification", tag="transfer")
    assert not await dismiss(client, new)
    assert await status(client, clear, "cleared")
    assert not await dismiss(client, clear)
    alert = await send(client, channel="Garage")
    assert await status(client, alert)
    removed = await send(client, "remove_channel", channel="Garage")
    assert not await dismiss(client, alert)
    assert await status(client, removed, "channel_removed")
    assert not await dismiss(client, removed)
    for options in ({}, {"timeout": 1}):
        alert = await send(client, **options)
        assert await status(client, alert)
        record = lab.view.runtime_data.notifications.deliveries[client.install][
            alert["hass_confirm_id"]
        ]
        assert record.deadline == record.sent + options.get("timeout", 86400)
        record.deadline = lab.hass.loop.time() - 1
        assert not await dismiss(client, alert)
    alert = await send(client)
    assert await status(client, alert)
    await client.disable("notify")
    assert not await dismiss(client, alert)
    assert not cleared


COMMANDS = {**V2, "notification_commands_v1": True}
TABLET = {
    "display_mode": "Kiosk",
    "volume_media": 40,
    "volume_alarm": 15,
    "brightness": 50,
    "screen_content": "Dashboard",
    "keep_awake": False,
}


async def test_device_commands_negotiate_per_android_connection(lab):
    client = await lab.register("View")
    await client.connect()
    challenge = await client.send("challenge")
    assert "notification_commands_v1" in challenge["result"]["features"]
    for options in (
        {"notification_commands_v1": True},
        {"notifications_v1": True, "notification_commands_v1": True},
        {**COMMANDS, "notification_commands_v1": 1},
        {**COMMANDS, "notification_commands_v1": False},
        {**COMMANDS, "enroll": True},
    ):
        assert not (await client.open(subscribe=True, **options))["success"]
    assert not (await client.open(**COMMANDS))["success"]
    ios = Client(lab, "Phone", "iPhone", "Demo")
    ios.metadata["platform"] = "iOS"
    assert (await ios.open(enroll=True))["success"]
    assert not (await ios.open(subscribe=True, **COMMANDS))["success"]
    await client.subscribe(**COMMANDS)
    for text in (
        "command_update_sensors",
        "request_location_update",
        "command_screen_on",
    ):
        await client.call("notify", "send_message", message=text)
        assert await client.receipt("notification") == {"message": text}
    await client.subscribe(**V2)
    with pytest.raises(HomeAssistantError, match="Update View"):
        await send(client, "command_screen_on")
    assert not lab.view.runtime_data.channels[client.install].pending


async def test_device_commands_canonical_units_and_receipt_isolation(lab):
    client = await lab.register("View")
    await client.subscribe(**COMMANDS)
    await client.report(**TABLET)
    received = events(lab.hass, RECEIVED)
    results = events(lab.hass, STATUS)
    volume = await send(
        client,
        "command_volume_level",
        command="13",
        media_stream="music_stream",
        priority="high",
        ttl="0",
        confirmation="true",
    )
    assert volume["device_command"] is True and "formatted" not in volume
    assert volume["data"] == {
        "media_stream": "music_stream",
        "command": 13,
        "priority": "high",
        "ttl": 0,
        "confirmation": True,
    }
    assert not await status(client, volume, "posted")
    assert not await status(client, volume, "speech_requested")
    assert await status(client, volume, "command_accepted")
    assert not await status(client, volume, "command_accepted")
    assert not await dismiss(client, volume)
    assert not await act(client, volume)
    await settle(lab.hass)
    assert received == [{"device_id": client.device.id}]
    assert results == [{"device_id": client.device.id, "status": "command_accepted"}]
    for message, data, expected in (
        ("command_volume_level", {"command": -1, "media_stream": "alarm_stream"}, 0),
        ("command_screen_brightness_level", {"command": 300}, 255),
        ("command_screen_brightness_level", {"command": "-5"}, 0),
        ("command_screen_brightness_level", {"command": "172"}, 172),
        ("command_screen_on", {"command": "keep_screen_on"}, "keep_screen_on"),
    ):
        event = await send(client, message, **data)
        assert event["device_command"] and event["data"] == {
            **data,
            "command": expected,
        }
        assert await status(client, event, "command_accepted")
    for result in ("blocked", "unsupported", "failed"):
        event = await send(client, "command_screen_on", confirm=False)
        assert event["data"] == {} and not await status(client, event, result)
        await client.confirm(event["hass_confirm_id"])
        assert await status(client, event, result)
        assert not await status(client, event, "command_accepted")
    alert = await send(client)
    assert not await status(client, alert, "command_accepted")
    assert not await status(client, alert, "unsupported")
    assert await status(client, alert, "posted")


async def test_device_command_tracking_and_sensor_grants(lab):
    client = await lab.register("Phone")
    grants = {"finder": False, "reboot": False}
    await client.subscribe(**COMMANDS, permissions=grants, phone_sensors_v2=True)
    for message in ("command_update_sensors", "request_location_update"):
        with pytest.raises(HomeAssistantError):
            await send(client, message)
    location = {
        "remote": True,
        "minutes": 30,
        "interval": 5,
        "reasons": [],
        "live": False,
        "mode": "exact",
        "zones": True,
    }
    sensor = {
        "enabled": True,
        "remote": True,
        "background": True,
        "frequency": "normal",
    }
    assert (
        await client.send(
            "report",
            permissions=grants,
            location_v1=location,
            sensor_updates_v1=sensor,
        )
    )["success"]
    await settle(lab.hass)
    for message in ("command_update_sensors", "request_location_update"):
        event = await send(client, message)
        assert event["device_command"] and not event["data"]
    for command in ("turn_on", "turn_off", "force_on", "force_off"):
        event = await send(client, "command_high_accuracy_mode", command=command)
        assert event["data"] == {"command": command}
    for interval in ("5", 86400):
        event = await send(
            client,
            "command_high_accuracy_mode",
            command="high_accuracy_set_update_interval",
            high_accuracy_update_interval=interval,
        )
        assert event["data"]["high_accuracy_update_interval"] == int(interval)
    pending = await send(client, "request_location_update", confirm=False)
    assert (
        await client.send(
            "report",
            permissions=grants,
            location_v1={**location, "remote": False},
            sensor_updates_v1={**sensor, "remote": False, "background": False},
        )
    )["success"]
    await settle(lab.hass)
    assert not (await client.send("confirm", confirm_id=pending["hass_confirm_id"]))[
        "success"
    ]
    for message in ("command_update_sensors", "request_location_update"):
        with pytest.raises(HomeAssistantError):
            await send(client, message)
    with pytest.raises(HomeAssistantError):
        await send(client, "command_high_accuracy_mode", command="turn_on")


async def test_commands_check_all_required_controls_before_dispatch_and_confirm(
    lab, monkeypatch
):
    client = await lab.register("View")
    await client.subscribe(**COMMANDS)
    await client.report(**TABLET)
    owner = await lab.hass.auth.async_get_owner()
    permissions = type(owner.permissions)
    check = permissions.check_entity
    forbidden = set()

    def restrict(self, entity_id, policy):
        if entity_id in forbidden and policy == POLICY_CONTROL:
            return False
        return check(self, entity_id, policy)

    monkeypatch.setattr(permissions, "check_entity", restrict)
    for key, message, data in (
        ("notify", "command_screen_on", {}),
        ("screen_content", "command_screen_on", {}),
        ("keep_awake", "command_screen_on", {"command": "keep_screen_on"}),
        ("brightness", "command_screen_brightness_level", {"command": 109}),
        (
            "volume_media",
            "command_volume_level",
            {"command": 10, "media_stream": "music_stream"},
        ),
    ):
        pk = client.entities()[key]
        fields = {"message": message, "data": data}
        forbidden.add(pk)
        with pytest.raises(Unauthorized):
            await lab.hass.services.async_call(
                "notify",
                "view_office",
                fields,
                context=Context(user_id=owner.id),
                blocking=True,
            )
        assert not lab.view.runtime_data.channels[client.install].pending
        forbidden.remove(pk)
        await lab.hass.services.async_call(
            "notify",
            "view_office",
            fields,
            context=Context(user_id=owner.id),
            blocking=True,
        )
        event = (await asyncio.wait_for(client.ws.receive_json(), 2))["event"]
        forbidden.add(pk)
        assert not (await client.send("confirm", confirm_id=event["hass_confirm_id"]))[
            "success"
        ]
        assert not await status(client, event, "command_accepted")
        forbidden.remove(pk)
    await client.disable("keep_awake")
    with pytest.raises(HomeAssistantError):
        await send(client, "command_screen_on", command="keep_screen_on")
    assert (await send(client, "command_screen_on"))["device_command"]


async def test_persistent_connection_requires_admin_or_automation(lab):
    client = await lab.register("Phone")
    await client.subscribe(**COMMANDS)
    for mode in ("always", "home_wifi", "screen_on", "never"):
        event = await send(client, "command_persistent_connection", persistent=mode)
        assert event["data"] == {"persistent": mode}
    user = await lab.hass.auth.async_create_user("User", group_ids=[GROUP_ID_USER])
    fields = {
        "message": "command_persistent_connection",
        "data": {"persistent": "never"},
    }
    with pytest.raises(Unauthorized):
        await lab.hass.services.async_call(
            "notify",
            "view_office",
            fields,
            context=Context(user_id=user.id),
            blocking=True,
        )
    owner = await lab.hass.auth.async_get_owner()
    await lab.hass.services.async_call(
        "notify",
        "view_office",
        fields,
        context=Context(user_id=owner.id),
        blocking=True,
    )
    assert (await client.receipt("notification"))["device_command"]


async def test_unsupported_or_malformed_device_commands_are_not_dispatched(lab):
    client = await lab.register("View")
    await client.subscribe(**COMMANDS)
    await client.report(**TABLET)
    for message, data in (
        ("command_unknown", {}),
        ("command_activity", {"intent_action": "android.intent.action.VIEW"}),
        ("command_update_sensors", {"device_command": True}),
        ("request_location_update", {"command": "turn_on"}),
        ("command_persistent_connection", {"persistent": True}),
        ("command_persistent_connection", {"persistent": "all"}),
        ("command_high_accuracy_mode", {}),
        ("command_high_accuracy_mode", {"command": "start"}),
        (
            "command_high_accuracy_mode",
            {"command": "turn_off", "high_accuracy_update_interval": 5},
        ),
        (
            "command_high_accuracy_mode",
            {
                "command": "high_accuracy_set_update_interval",
                "high_accuracy_update_interval": 4,
            },
        ),
        (
            "command_high_accuracy_mode",
            {
                "command": "high_accuracy_set_update_interval",
                "high_accuracy_update_interval": 86401,
            },
        ),
        ("command_volume_level", {"command": True, "media_stream": "alarm_stream"}),
        ("command_volume_level", {"command": 10, "media_stream": "media_stream"}),
        ("command_volume_level", {"command": 10}),
        ("command_screen_brightness_level", {"command": 0.7}),
        ("command_screen_brightness_level", {"command": "1" * 30}),
        ("command_screen_on", {"command": "turn_on"}),
        ("command_screen_on", {"ttl": -1}),
        ("command_screen_on", {"confirmation": 1}),
        ("command_screen_on", {"priority": "highest"}),
        ("command_screen_on", {"tag": "garage"}),
        ("Garage", {"device_command": True}),
    ):
        with pytest.raises(ServiceValidationError):
            await send(client, message, **data)
    assert not lab.view.runtime_data.channels[client.install].pending
