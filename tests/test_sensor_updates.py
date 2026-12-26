"""Sensor subscriptions and one-shot uploads through real Core and signed View sockets."""

from datetime import timedelta
from time import time

import pytest
from conftest import Client, run_core, settle
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
GRANTS = {"finder": False, "reboot": False}
POLICY = {"enabled": True, "remote": True, "background": True, "frequency": "normal"}
TABLET = {
    "display_mode": "Kiosk",
    "battery_level": 80,
    "charging": True,
    "interactive": True,
    "brightness": 50,
    "view_remote_maintenance": True,
}
PHONE = {
    "display_mode": "Phone",
    "interactive": True,
    "battery_level": 90,
    "charging": False,
    "phone_sensors_v2": True,
    "phone_sensors": {
        "phone_wifi_connected": True,
        "phone_wifi_signal": -54,
        "phone_bluetooth_state": True,
        "phone_volume_media": 33,
    },
}
FREQUENCY = "sensor_update_frequency"
UPDATE = "update_sensors_now"


async def report(client, settings, **data):
    result = await client.send("report", sensor_updates_v1=settings, **data)
    assert result["success"], result
    await settle(client.lab.hass)


def instant(offset=0):
    return (dt_util.utcnow() + timedelta(seconds=offset)).isoformat()


def sample(trigger="charging", when=None, **fields):
    return {
        **POLICY,
        "trigger": trigger,
        "sample": {
            "last_check_in": when or instant(),
            "charging": True,
            "battery_level": 88,
            "interactive": False,
            **fields,
        },
    }


async def snapshot(client, body, *, when=None, trigger="startup", **options):
    when = when or instant()
    await report(
        client,
        {**POLICY, **options, "trigger": trigger},
        status={**body, "last_check_in": when},
    )
    return when


async def uploader(client):
    worker = Client(client.lab, "Worker", "Model", "Demo", client.key)
    response = await worker.open()
    assert response["success"] and response["result"]["device_id"] == client.device.id
    return worker


@pytest.mark.parametrize("profile", ["personal", "kiosk", "managed"])
async def test_frequency_controls_follow_authorized_app_only(lab, profile):
    client = await lab.register(profile)
    personal = profile == "personal"
    await client.subscribe(permissions=GRANTS, **({"phone_sensors_v2": True} if personal else {}))
    assert FREQUENCY not in client.entities()
    body = PHONE if personal else TABLET
    if profile == "managed":
        body = {**body, "view_remote_updates": False}
    await snapshot(
        client,
        body,
        frequency="normal" if personal else "fast_while_charging",
        background=False,
    )
    assert client.state(FREQUENCY).state == (
        "Normal" if personal else "Fast While Charging"
    )
    assert client.state(FREQUENCY).attributes["options"] == [
        "Normal",
        "Fast While Charging",
        "Fast Always",
    ]
    assert client.state("last_update_trigger").state == "startup"
    assert client.state("last_sensor_update").attributes["device_class"] == "timestamp"
    assert client.state(UPDATE).state != "unavailable"
    for label, token in [
        ("Fast Always", "fast_always"),
        ("Normal", "normal"),
        ("Fast While Charging", "fast_while_charging"),
    ]:
        previous = client.state(FREQUENCY).state
        await client.call(FREQUENCY, "select_option", option=label)
        message = await client.receipt()
        assert message["message"] == "view_sensors"
        assert message["data"]["command"] == FREQUENCY
        assert message["data"]["value"] == token
        assert abs(message["data"]["issued_at"] - time()) < 5
        assert client.state(FREQUENCY).state == previous
        await report(client, {**POLICY, "frequency": token})
        assert client.state(FREQUENCY).state == label
    await client.call(UPDATE, "press")
    event = await client.receipt()
    assert event["message"] == "view_sensors"
    assert event["data"]["command"] == UPDATE and event["data"]["value"] is None
    assert client.state("last_update_trigger").state == "startup"
    await snapshot(client, body, trigger="manual")
    assert client.state("last_update_trigger").state == "manual"
    fleet = lab.view.runtime_data
    fleet.channels[client.install].sensor_until = lab.hass.loop.time()
    fleet.schedule()
    await settle(lab.hass)
    assert client.state(FREQUENCY).state == client.state(UPDATE).state == "unavailable"
    assert client.state("last_update_trigger").state == "manual"


async def test_foreground_sharing_without_local_access_does_not_offer_commands(lab):
    client = await lab.register("local")
    await client.subscribe(permissions=GRANTS)
    await snapshot(client, TABLET, remote=False, background=False)
    assert client.state("diag_battery_level").state == "80"
    assert client.state("last_update_trigger").state == "startup"
    assert client.state(FREQUENCY).state == client.state(UPDATE).state == "unavailable"
    await snapshot(client, TABLET, remote=True, background=False)
    assert client.state(FREQUENCY).state == "Normal"
    await report(client, {**POLICY, "remote": False, "background": False})
    assert client.state(FREQUENCY).state == client.state(UPDATE).state == "unavailable"


async def test_one_shot_is_diagnostic_only_and_does_not_displace_dashboard(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=GRANTS)
    await snapshot(tablet, TABLET)
    fleet = lab.view.runtime_data
    channel = fleet.channels[tablet.install]
    batch = fleet.batches[tablet.install]
    source = batch.last
    assert fleet.report(tablet.row).allows("restart")
    worker = await uploader(tablet)
    await report(worker, {**sample("manual"), "frequency": "fast_always"})
    assert fleet.channels[tablet.install] is channel
    assert batch.last == channel.admin_stamp == source
    assert batch.values["interactive"] == "on"
    assert tablet.state("diag_interactive").state == "off"
    assert tablet.state(FREQUENCY).state == "Normal"
    assert tablet.state("diag_battery_level").state == "88"
    await tablet.subscribe(permissions=GRANTS)
    await report(tablet, POLICY, permissions=GRANTS, status=None, retain_battery=True)
    assert not fleet.report(tablet.row).admin_ready
    assert not fleet.report(tablet.row).values
    assert not fleet.report(tablet.row).allows("restart")
    assert tablet.state(FREQUENCY).state == "Normal"
    await report(tablet, sample("power", battery_level=92))
    assert tablet.state("diag_battery_level").state == "92"
    assert tablet.state("last_update_trigger").state == "power"
    assert not fleet.report(tablet.row).admin_ready
    await tablet.ws.close()
    await settle(lab.hass)
    fresh = await uploader(tablet)
    await report(fresh, sample("battery", battery_level=87))
    assert tablet.state("diag_battery_level").state == "87"
    assert tablet.state("push_connected").state == "off"
    assert tablet.state(FREQUENCY).state == tablet.state(UPDATE).state == "unavailable"
    assert not fleet.report(tablet.row).allows("notify")
    assert not fleet.report(tablet.row).allows("restart")


async def test_heartbeat_and_partial_samples_preserve_individual_timestamps(
    release, tmp_path, unused_tcp_port
):
    async with run_core(release, tmp_path, unused_tcp_port) as lab:
        client = await lab.register("personal")
        await client.subscribe(permissions=GRANTS, phone_sensors_v2=True)
        lab.hass.config_entries.async_update_entry(
            lab.view, options={"every_report": True}
        )
        await settle(lab.hass)
        first = await snapshot(client, PHONE, when=instant(-90))
        second = instant(-30)
        await report(
            client, POLICY, status={"display_mode": "Phone", "last_check_in": second}
        )
        checkin = client.state("diag_last_check_in")
        assert checkin.attributes["reported_at"] == second
        assert client.state("diag_battery_level").attributes["reported_at"] == first
        assert client.state("diag_phone_bluetooth_state").state == "on"
        assert client.state("last_sensor_update").attributes["reported_at"] == first
        assert client.state("last_update_trigger").state == "startup"
        await client.subscribe(permissions=GRANTS, phone_sensors_v2=True)
        await report(
            client,
            POLICY,
            permissions=GRANTS,
            status=None,
            retain_battery=True,
            retain_phone_sensors=sorted(PHONE["phone_sensors"]),
        )
        changed = lab.view.modified_at
        third = instant()
        await report(
            client,
            sample(
                "wifi",
                third,
                phone_sensors={"phone_wifi_signal": -44, "phone_wifi_connected": True},
            ),
        )
        assert lab.view.modified_at == changed
        assert (
            client.state("diag_phone_wifi_connected").attributes["reported_at"] == third
        )
        assert client.state("diag_phone_wifi_signal").state == "-44"
        assert (
            client.state("diag_phone_volume_media").attributes["reported_at"] == first
        )
        assert (
            client.state("diag_phone_bluetooth_state").attributes["reported_at"]
            == first
        )
        assert client.state("last_sensor_update").attributes["reported_at"] == third
        assert client.state("last_update_trigger").state == "wifi"
        assert not lab.view.runtime_data.batches[client.install].values
        assert "phone_wifi_signal" in client.row.data["phone_sensors"]
        assert third not in str(client.row.data)
        await client.ws.close()
    async with run_core(release, tmp_path, unused_tcp_port) as restored:
        previous = Client(restored, "personal", "Model", "Demo", client.key)
        assert (
            previous.state("diag_phone_volume_media").attributes["reported_at"] == first
        )
        assert (
            previous.state("diag_phone_bluetooth_state").attributes["reported_at"]
            == first
        )
        assert (
            previous.state("diag_phone_wifi_signal").attributes["reported_at"] == third
        )
        assert previous.state("last_update_trigger").state == "wifi"
        assert previous.state("last_sensor_update").attributes["reported_at"] == third
        assert previous.state(FREQUENCY).state == "unavailable"
        worker = await uploader(previous)
        assert not (await worker.send("report", sensor_updates_v1=sample(when=third)))[
            "success"
        ]


async def test_reconnect_heartbeat_and_permissions_do_not_forge_extra_sensor_updates(
    lab,
):
    client = await lab.register("personal")
    choices = sorted(PHONE["phone_sensors"])
    await client.subscribe(permissions=GRANTS, phone_sensors_v2=True)
    first = await snapshot(client, PHONE, when=instant(-120))

    async def reconnect():
        await client.subscribe(permissions=GRANTS, phone_sensors_v2=True)
        await report(
            client,
            POLICY,
            permissions=GRANTS,
            status=None,
            retain_battery=True,
            retain_phone_sensors=choices,
        )

    await reconnect()
    second = instant(-60)
    await report(
        client,
        {
            **sample("screen", second, phone_sensors={"phone_wifi_signal": -61}),
            "retain_phone_sensors": choices,
        },
    )
    await reconnect()
    await report(client, POLICY, permissions=GRANTS)
    assert client.state("diag_last_check_in").attributes["reported_at"] == second
    assert client.state("diag_interactive").state == "off"
    assert client.state("diag_interactive").attributes["reported_at"] == second
    assert client.state("diag_phone_wifi_signal").state == "-61"
    assert client.state("diag_phone_bluetooth_state").state == "on"
    assert client.state("diag_phone_bluetooth_state").attributes["reported_at"] == first
    assert client.state("last_sensor_update").attributes["reported_at"] == second
    assert client.state("last_update_trigger").state == "screen"

    await client.subscribe(permissions=GRANTS, phone_sensors_v2=True)
    third = instant()
    await report(
        client, POLICY, status={"display_mode": "Phone", "last_check_in": third}
    )
    assert client.state("diag_last_check_in").attributes["reported_at"] == third
    assert client.state("diag_interactive").attributes["reported_at"] == second
    assert client.state("diag_phone_bluetooth_state").attributes["reported_at"] == first
    assert client.state("last_sensor_update").attributes["reported_at"] == second
    assert client.state("last_update_trigger").state == "screen"
    assert client.row.data["phone_sensors"] == choices


async def test_unknown_selection_cannot_grant_itself_but_battery_still_works(lab):
    client = await lab.register("personal")
    worker = await uploader(client)
    report_attempt = {
        **sample("wifi", phone_sensors={"phone_wifi_signal": -60}),
        "retain_phone_sensors": ["phone_wifi_signal"],
    }
    assert not (await worker.send("report", sensor_updates_v1=report_attempt))[
        "success"
    ]
    assert FREQUENCY not in client.entities()
    assert not client.row.data.get("phone_sensors")
    await report(worker, sample("periodic"))
    assert client.state("diag_battery_level").state == "88"
    assert client.state("diag_charging").state == "on"
    assert client.state("diag_interactive").state == "off"
    assert client.state("last_update_trigger").state == "periodic"
    assert client.state(FREQUENCY).state == "unavailable"
    assert not client.row.data.get("phone_sensors")


async def test_permission_mask_and_explicit_withdrawal(lab):
    client = await lab.register("phone")
    await client.subscribe(permissions=GRANTS, phone_sensors_v2=True)
    await snapshot(client, PHONE)
    await client.subscribe(permissions=GRANTS, phone_sensors_v2=True)
    await report(
        client,
        POLICY,
        permissions=GRANTS,
        status=None,
        retain_battery=True,
        retain_phone_sensors=sorted(PHONE["phone_sensors"]),
    )
    await report(
        client,
        {
            **sample("wifi", phone_sensors={"phone_wifi_signal": None}),
            "retain_phone_sensors": ["phone_wifi_signal", "phone_bluetooth_state"],
        },
    )
    assert client.state("diag_phone_wifi_signal").state == "unavailable"
    assert "phone_wifi_signal" not in client.row.data["phone_restore"]
    assert "phone_volume_media" not in client.row.data["phone_restore"]
    assert client.row.data["phone_sensors"] == [
        "phone_bluetooth_state",
        "phone_wifi_signal",
    ]
    assert client.state("diag_phone_bluetooth_state").state == "on"
    await report(client, {**POLICY, "enabled": False, "background": False}, status=None)
    for key in (
        UPDATE,
        FREQUENCY,
        "last_sensor_update",
        "last_update_trigger",
        "diag_last_check_in",
        "diag_charging",
        "diag_battery_level",
        "diag_phone_bluetooth_state",
    ):
        assert client.state(key).state == "unavailable"
    for group in ("sensor_restore", "phone_restore", "battery_restore"):
        assert group not in client.row.data
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert client.state("last_sensor_update").state == "unavailable"


async def test_sensor_policy_replacement_and_invalid_frames_never_authorize(lab):
    client = await lab.register("tablet")
    await client.subscribe(permissions=GRANTS)
    await snapshot(client, TABLET, background=False)
    await client.subscribe(permissions=GRANTS)
    await report(client, {**POLICY, "background": False})
    # Previous foreground status must never unlock a replacement session.
    assert client.state(UPDATE).state == "unavailable"
    worker = await uploader(client)
    assert not (await worker.send("report", sensor_updates_v1=sample()))["success"]
    assert not (await worker.send("report", sensor_updates_v1=POLICY))["success"]
    assert client.state(UPDATE).state == "unavailable"
    await client.subscribe(permissions=GRANTS)
    await report(client, POLICY, permissions=GRANTS, status=None, retain_battery=True)
    when = instant()
    await report(client, sample("screen", when))
    assert client.state(UPDATE).state != "unavailable"
    await client.call(UPDATE, "press")
    pending = (await client.ws.receive_json())["event"]
    await report(client, {**POLICY, "background": False})
    assert not (await client.send("confirm", confirm_id=pending["hass_confirm_id"]))[
        "success"
    ]
    assert client.state(UPDATE).state == "unavailable"
    for extra in (
        {"permissions": {"finder": True, "reboot": True}},
        {"location": None},
    ):
        result = await client.send("report", sensor_updates_v1=sample(), **extra)
        assert not result["success"]
    for invalid in (
        {},
        {**POLICY, "enabled": 1},
        {**POLICY, "background": 1},
        {**POLICY, "remote": 1},
        {**POLICY, "remote": False},
        {**POLICY, "frequency": "Fast Always"},
        {**POLICY, "frequency": []},
        {**POLICY, "enable_location": True},
        {**POLICY, "trigger": "periodic"},
        {**sample(), "enabled": False},
        {**sample(), "background": False},
        {**sample(), "trigger": "bogus"},
        sample(when=instant(500)),
        sample(when=when),
        sample(when=instant(-1000)),
        sample(charging=1),
        sample(view_remote_updates=True),
        sample(display_mode="Kiosk"),
        sample(phone_sensors={"phone_wifi_signal": -53}),
        sample(permissions=GRANTS),
        {**sample(), "retain_phone_sensors": ["phone_fake"]},
        {
            **sample(),
            "retain_phone_sensors": ["phone_wifi_signal", "phone_wifi_signal"],
        },
    ):
        assert not (await client.send("report", sensor_updates_v1=invalid))["success"]
    assert client.state(UPDATE).state == "unavailable"
    assert client.state("last_update_trigger").state == "screen"
    assert client.state("last_sensor_update").attributes["reported_at"] == when
    assert not lab.view.runtime_data.report(client.row).admin_ready


async def test_android_wire_status_can_accompany_location_off_and_permissions(lab):
    client = await lab.register("personal")
    permissions = {"finder": True, "reboot": False}
    await client.subscribe(
        permissions=permissions, phone_sensors_v2=True, notifications_v1=True
    )
    tracking_off = {
        "remote": False,
        "minutes": 30,
        "interval": 5,
        "reasons": [],
        "live": False,
        "mode": "off",
        "zones": False,
    }
    status = {
        **PHONE,
        "last_check_in": instant(-20),
        "phone_sensors": {
            **PHONE["phone_sensors"],
            "phone_last_update_trigger": "startup",
        },
    }
    await report(
        client,
        {**POLICY, "trigger": "startup"},
        permissions=permissions,
        location=None,
        location_v1=tracking_off,
        status=status,
    )
    assert client.state("diag_phone_last_update_trigger").state == "startup"
    assert client.state("last_update_trigger").state == "startup"
    assert (
        client.state("last_update_trigger").name
        != client.state("diag_phone_last_update_trigger").name
    )
    await client.subscribe(
        permissions=permissions, phone_sensors_v2=True, notifications_v1=True
    )
    await report(
        client,
        POLICY,
        permissions=permissions,
        location=None,
        location_v1=tracking_off,
        status=None,
        retain_battery=True,
        retain_phone_sensors=sorted(status["phone_sensors"]),
    )
    assert client.state("find_phone").state != "unavailable"
    await report(client, sample("battery"))
    assert client.state("last_update_trigger").state == "battery"
    assert client.state("diag_phone_last_update_trigger").state == "startup"
    assert "tracker" not in client.entities()
    assert client.state("find_phone").state != "unavailable"
    assert client.state(UPDATE).state != "unavailable"
    await report(
        client,
        {**POLICY, "enabled": False, "background": False},
        status=None,
        permissions=permissions,
        location=None,
        location_v1=tracking_off,
    )
    assert client.state("find_phone").state != "unavailable"
    assert client.state("last_sensor_update").state == "unavailable"
    assert client.state(UPDATE).state == "unavailable"
