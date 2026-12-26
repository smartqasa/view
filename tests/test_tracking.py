"""Real Core, signed View subscriptions and independent location uploads."""

import pytest
from conftest import Client, settle
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
OFF = {"finder": False, "reboot": False}
DEFAULTS = {
    "remote": True,
    "minutes": 30,
    "interval": 5,
    "reasons": [],
    "live": False,
    "mode": "exact",
    "zones": True,
}


async def settings(phone, **changes):
    result = await phone.send(
        "report", location_v1={**DEFAULTS, **changes}, permissions=OFF
    )
    assert result["success"], result
    await settle(phone.lab.hass)
    return result.get("result") or {}


def fix(**data):
    return {
        "timestamp": dt_util.utcnow().isoformat(),
        "accuracy": 12,
        "source": "zone_entry",
        **data,
    }


async def test_reports_privacy_and_zones(lab):
    phone = await lab.register("phone")
    await phone.subscribe(permissions=OFF, phone_sensors_v2=True)
    lab.hass.states.async_set(
        "zone.home", 0, {"radius": 100, "latitude": 4, "longitude": 6}
    )
    config = await settings(phone)
    assert "zone.home" in {z["id"] for z in config["zones"]}
    assert type(config["improved"]) is bool
    sender = Client(lab, "sample", "sample", "sample", phone.key)
    assert (await sender.open())["success"]
    assert (await sender.send("report", location=fix(latitude=4, longitude=6)))[
        "success"
    ]
    await settle(lab.hass)
    assert phone.state("tracker").attributes["latitude"] == 4
    assert phone.state("location_accuracy").state == "12"
    assert phone.state("location_source").state == "zone_entry"
    await settings(phone, mode="zones")
    assert phone.state("tracker").state == "unavailable"
    assert not (await sender.send("report", location=fix(latitude=4, longitude=6)))[
        "success"
    ]
    assert (await sender.send("report", location=fix(zones=["zone.home"])))["success"]
    await settle(lab.hass)
    assert phone.state("tracker").state == "home"
    assert "latitude" not in phone.state("tracker").attributes
    assert (await sender.send("report", location=fix(zones=[])))["success"]
    await settle(lab.hass)
    assert phone.state("tracker").state == "not_home"
    for invalid in (
        fix(zones=["zone.missing"]),
        fix(zones=[], address="Do not share"),
        fix(zones=[], longitude=1, latitude=1),
        fix(zones=[], source="bogus"),
    ):
        assert not (await sender.send("report", location=invalid))["success"]
    await settings(phone, mode="off", remote=False, zones=False)
    assert phone.state("last_location_update").state == "unavailable"
    assert "zones" not in phone.row.data


async def test_remote_tracking_controls_and_expiry(lab):
    tablet = await lab.register("tablet")
    await tablet.subscribe(permissions=OFF)
    await settings(tablet, mode="recovery", zones=False)
    assert tablet.state("tracking_duration").state == "30"
    assert tablet.state("live_tracking").state == "off"
    assert tablet.state("diag_phone_high_accuracy_mode").state == "off"
    for key, action, args, expected in (
        ("tracking_duration", "set_value", {"value": 360}, 360),
        ("request_location", "press", {}, None),
        ("live_tracking", "turn_on", {}, True),
    ):
        await tablet.call(key, action, **args)
        event = await tablet.receipt()
        assert event["message"] == "view_location"
        assert event["data"]["command"] == key
        assert event["data"]["value"] == expected
    assert tablet.state("live_tracking").state == "off"
    await settings(tablet, live=True, reasons=["Live Tracking"], minutes=360)
    assert tablet.state("live_tracking").state == "on"
    assert tablet.state("diag_phone_high_accuracy_mode").state == "on"
    assert tablet.state("diag_phone_high_accuracy_update_interval").state == "5"
    await settings(tablet, reasons=["Bluetooth"], minutes=360)
    assert tablet.state("live_tracking").state == "off"
    assert tablet.state("high_accuracy_reason").state == "Bluetooth"
    await settings(tablet, remote=False)
    assert tablet.state("request_location").state == "unavailable"


async def test_reject_invalid_tracking_and_standalone_grant(lab):
    phone = await lab.register("new")
    assert not (await phone.send("report", location_v1=DEFAULTS, permissions=OFF))[
        "success"
    ]
    await phone.subscribe(permissions=OFF)
    for change in (
        {"minutes": 0},
        {"minutes": 365},
        {"minutes": 12},
        {"remote": 1},
        {"mode": "off"},
        {"interval": 4},
        {"live": True},
        {"reasons": ["bad"]},
    ):
        result = await phone.send(
            "report", location_v1={**DEFAULTS, **change}, permissions=OFF
        )
        assert not result["success"]
    assert "live_tracking" not in phone.entities()
