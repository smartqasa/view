"""Core Tag receives one scan from the verified registration, never a claimed ID."""

import pytest
from conftest import Client, settle
from homeassistant.components import tag
from homeassistant.core import callback

pytestmark = pytest.mark.asyncio


def listen(lab):
    events = []

    @callback
    def capture(event):
        events.append(event)

    lab.hass.bus.async_listen(tag.EVENT_TAG_SCANNED, capture)
    return events


async def test_single_use_scan_preserves_active_channel_and_attributes_core_tag(lab):
    client = await lab.register("View")
    await client.subscribe()
    events = listen(lab)
    assert not (await client.send("scan_tag", tag_id="subscribed"))["success"]
    channel = lab.view.runtime_data.channels[client.install]
    reader = Client(lab, "Phone", "Pixel", "1.0", client.key)
    for value in ("Hall été 12", "a" * 128):
        assert (await reader.open())["success"]
        assert (await reader.send("scan_tag", tag_id=value))["success"]
        assert not (await reader.send("scan_tag", tag_id=value))["success"]
        await settle(lab.hass)
        event = events[-1]
        assert event.data["device_id"] == client.device.id
        assert event.data["tag_id"] == value
        assert event.context.user_id == client.row.data["owner"]
        assert value in lab.hass.data[tag.TAG_DATA].data
        assert channel is lab.view.runtime_data.channels[client.install]
    assert len(events) == 2


async def test_tag_id_format_and_identity_cannot_be_spoofed(lab):
    client = await lab.register("View")
    events = listen(lab)
    assert not (await client.send("scan_tag", tag_id="enrollment"))["success"]
    for value in (
        "",
        "x" * 129,
        " space",
        "space ",
        ".",
        "..",
        "a/b",
        "a\\b",
        "a?b",
        "a#b",
        "%2f",
        "x\0y",
        "x\ny",
        "x\x7fy",
        "x\u0085y",
    ):
        assert (await client.open())["success"]
        result = await client.send("scan_tag", tag_id=value)
        assert not result["success"], value
        assert not (await client.send("scan_tag", tag_id="retry"))["success"]
    assert (await client.open())["success"]
    assert not (await client.send("scan_tag", tag_id="valid", device_id="other"))[
        "success"
    ]
    await settle(lab.hass)
    assert not events


async def test_reject_revoked_expired_unsupported_or_previously_used_sessions(lab):
    client = await lab.register("View")
    events = listen(lab)
    await client.ws.close()
    assert (await client.open())["success"]
    assert (await client.send("report", location=None))["success"]
    assert not (await client.send("scan_tag", tag_id="after-report"))["success"]
    await client.ws.close()
    assert (await client.open())["success"]
    for session in lab.view.runtime_data.sessions.values():
        session.one_shot_until = lab.hass.loop.time() - 1
    assert not (await client.send("scan_tag", tag_id="expired"))["success"]
    await client.ws.close()
    assert (await client.open())["success"]
    lab.hass.config_entries.async_remove_subentry(lab.view, client.row.subentry_id)
    await settle(lab.hass)
    assert (await client.ws.receive_json())["event"]["kind"] == "revoked"
    assert not (await client.send("scan_tag", tag_id="revoked"))["success"]
    other = Client(lab, "iOS", "iPhone", "1.0")
    other.metadata["platform"] = "iOS"
    assert (await other.open(enroll=True))["success"]
    assert (await other.open())["success"]
    assert not (await other.send("scan_tag", tag_id="unsupported"))["success"]
    assert not events
