"""Exercise live tablet recognition over signed, disposable Home Assistant sessions."""

from datetime import timedelta
from types import SimpleNamespace

import probatio
import pytest
from conftest import Client, settle
from homeassistant.components.person.const import DATA_PERSON
from homeassistant.data_entry_flow import InvalidData
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from test_face_lan import negotiate
from test_face_profiles import REQUEST
from test_faces import request, setup_people, sync
from test_faces import secure as secure  # noqa: PLC0414 - Reuse the HTTPS fixture.
from test_managed import denied, result
from test_recognition_switch import registered, report

pytestmark = pytest.mark.asyncio
KEY = "last_recognized_person"
EVENT = "smartqasa_view_person_recognized"


async def pair(lab, title="Office"):
    tablet = await registered(lab, title)
    result(await report(tablet, "on"))
    await settle(lab.hass)
    client = Client(lab, title, "Tablet", "0.1.4", tablet.key)
    result(await client.open())
    await request(client, "enable")
    return tablet, client


async def enroll(client, **fields):
    revision = (await request(client, "status"))["revision"]
    data = REQUEST | fields
    return (await request(client, "enroll", revision=revision, **data))["profile_id"]


async def recognize(client, profile, revision, **fields):
    ack = await request(
        client, "recognize", profile_id=profile, revision=revision, **fields
    )
    assert ack["accepted"]


def arrivals(lab):
    events = []
    lab.hass.bus.async_listen(EVENT, lambda event: events.append(event.data))
    return events


async def test_person_arrival_timestamp_repeated_match_absence_and_long_gap(
    secure, monkeypatch
):
    hass = secure.hass
    assert await async_setup_component(hass, "person", {})
    collection = hass.data[DATA_PERSON].storage_collection
    person = await collection.async_create_item({"name": "Tom", "device_trackers": []})
    entity = er.async_get(hass).async_get_entity_id("person", "person", person["id"])
    events = arrivals(secure)
    tablet, client = await pair(secure)
    uid = await enroll(client, person_id=person["id"])
    gallery = await sync(client)
    revision = gallery["revision"]
    eid = tablet.entities()[KEY]
    assert gallery["recognition_entity_id"] == eid and eid.startswith("sensor.")
    assert (await sync(client, revision=revision))["recognition_entity_id"] == eid
    assert not events
    now = dt_util.utcnow()
    monkeypatch.setattr(
        "custom_components.smartqasa_view.recognition.dt_util",
        SimpleNamespace(utcnow=lambda: now),
    )
    await recognize(client, uid, revision)
    await settle(hass)
    assert tablet.state(KEY).state == entity
    assert tablet.state(KEY).attributes["initial"] == "T"
    assert tablet.state(KEY).attributes["recognition_source"] == "smartqasa_view"
    assert events == [
        {
            "device_id": tablet.device.id,
            "entity_id": eid,
            "person_entity_id": entity,
            "recognized_at": now.isoformat(),
        }
    ]
    assert uid not in str(tablet.state(KEY).attributes)
    for seconds in (5, 15, 60, 1_799):
        now += timedelta(seconds=seconds)
        await recognize(client, uid, revision)
        await settle(hass)
        assert len(events) == 1
        assert tablet.state(KEY).attributes["recognized_at"] == now.isoformat()
    assert (await request(client, "absent"))["accepted"]
    assert tablet.state(KEY).state == entity
    for index, gap in enumerate((1, 1_800, 86_400), start=2):
        now += timedelta(seconds=gap)
        await recognize(client, uid, revision)
        await settle(hass)
        assert len(events) == index and events[-1]["recognized_at"] == now.isoformat()
    await collection.async_delete_item(person["id"])
    await settle(hass)
    assert "recognized_at" not in tablet.state(KEY).attributes
    assert tablet.state(KEY).state != entity


async def test_throttled_repeats_preserve_one_visit_and_report_true_returns(
    secure, monkeypatch
):
    await setup_people(secure)
    events = arrivals(secure)
    tablet, client = await pair(secure)
    uid = await enroll(client)
    other = await enroll(client, person_id="second")
    gallery = await sync(client)
    revision = gallery["revision"]
    assert gallery["recognition_repeat_ms"] == 60_000
    assert (await sync(client, revision=revision))["recognition_repeat_ms"] == 60_000
    now = dt_util.utcnow()
    monkeypatch.setattr(
        "custom_components.smartqasa_view.recognition.dt_util",
        SimpleNamespace(utcnow=lambda: now),
    )

    async def check(profile, elapsed, age, count):
        nonlocal now
        now += timedelta(seconds=elapsed)
        await recognize(client, profile, revision, previous_match_age_ms=age)
        await settle(secure.hass)
        assert len(events) == count
        attrs = tablet.state(KEY).attributes
        assert attrs["recognized_at"] == now.isoformat()
        for key in ("previous_match_age_ms", "recognition_repeat_ms"):
            assert key not in attrs and key not in events[-1]

    await check(uid, 0, 0, 1)
    for gap, age in ((60, 2_000), (60, 15_000), (75, 30_000), (60, 59_999)):
        await check(uid, gap, age, 1)
    # A match 55 s into the previous minute was not reported. The visitor
    # returns 29 min 10 s later, even though HA last saw a report 30 min ago.
    await check(uid, 1_805, 1_750_000, 1)
    await check(uid, 1_859, 1_799_999, 1)
    await check(uid, 1_855, 1_800_000, 2)
    await request(client, "absent")
    await check(uid, 2, 1_000, 3)
    await check(other, 2, 1_000, 4)
    await check(other, 86_400, 86_400_000, 5)


async def test_recognition_options_apply_on_live_sync_and_preserve_reporting(
    secure, monkeypatch
):
    await setup_people(secure)
    events = arrivals(secure)
    tablet, client = await pair(secure)
    uid = await enroll(client)
    _, other = await pair(secure, "Kitchen")
    hass, entry = secure.hass, secure.view
    manager = hass.config_entries.options
    hass.config_entries.async_update_entry(
        entry, options={"every_report": True, "other": "keep"}
    )
    initial = await sync(client)
    revision = initial["revision"]
    assert initial["recognition_powered_ms"] == 2_000
    assert initial["recognition_battery_ms"] == 15_000
    assert initial["recognition_repeat_ms"] == 60_000
    assert initial["recognition_return_ms"] == 1_800_000
    now = dt_util.utcnow()
    monkeypatch.setattr(
        "custom_components.smartqasa_view.recognition.dt_util",
        SimpleNamespace(utcnow=lambda: now),
    )
    await recognize(client, uid, revision)
    flow = await manager.async_init(entry.entry_id)
    fields = {
        field["name"]: field
        for field in probatio.to_field_list(
            flow["data_schema"], custom_serializer=cv.custom_serializer
        )
    }
    assert fields["every_report"]["default"] is True
    limits = {
        "recognition_powered_seconds": (2, 2, 30, "s"),
        "recognition_battery_seconds": (15, 5, 45, "s"),
        "recognition_repeat_seconds": (60, 5, 300, "s"),
        "recognition_return_minutes": (30, 1, 120, "min"),
    }
    for key, (default, low, high, unit) in limits.items():
        assert fields[key]["default"] == default
        assert fields[key]["selector"]["number"] == {
            "min": low,
            "max": high,
            "step": 1,
            "mode": "box",
            "unit_of_measurement": unit,
        }
        for value in (low - 1, high + 1, low + 0.5, True, None, "invalid"):
            with pytest.raises(InvalidData):
                await manager.async_configure(flow["flow_id"], {key: value})
    assert dict(entry.options) == {"every_report": True, "other": "keep"}

    changes = {
        "recognition_powered_seconds": 30,
        "recognition_battery_seconds": 45,
        "recognition_repeat_seconds": 300,
        "recognition_return_minutes": 1,
    }
    saved = await manager.async_configure(flow["flow_id"], changes)
    await settle(hass)
    assert saved["type"] == "create_entry"
    assert dict(entry.options) == {**changes, "every_report": True, "other": "keep"}
    assert all(type(entry.options[key]) is int for key in changes)
    for device in (client, other):
        update = await sync(device, revision=revision)
        assert update["revision"] == revision and "profiles" not in update
        assert update["recognition_powered_ms"] == 30_000
        assert update["recognition_battery_ms"] == 45_000
        assert update["recognition_repeat_ms"] == 300_000
        assert update["recognition_return_ms"] == 60_000

    # A five-minute report interval can exceed the one-minute visit gap.
    now += timedelta(seconds=315)
    await recognize(client, uid, revision, previous_match_age_ms=45_000)
    await settle(hass)
    assert len(events) == 1
    assert tablet.state(KEY).attributes["recognized_at"] == now.isoformat()
    # The next genuine return is reported before another five minutes have passed.
    now += timedelta(seconds=105)
    await recognize(client, uid, revision, previous_match_age_ms=60_000)
    await settle(hass)
    assert len(events) == 2

    # The original form submitted only this checkbox.
    legacy = await manager.async_init(entry.entry_id)
    await manager.async_configure(legacy["flow_id"], {"every_report": False})
    await settle(hass)
    assert dict(entry.options) == {**changes, "every_report": False, "other": "keep"}


async def test_distinct_people_later_tablet_pause_and_delete(secure):
    await setup_people(secure)
    events = arrivals(secure)
    office, first = await pair(secure)
    fixed = await enroll(first)
    other = await enroll(first, person_id="second", household=True)
    before = (await sync(first))["revision"]
    kitchen, second = await pair(secure, "Kitchen")
    active = (await sync(second))["revision"]
    assert active != before
    denied(
        await first.send(
            "faces", action="recognize", profile_id=fixed, revision=before
        ),
        "stale_revision",
    )
    denied(
        await second.send(
            "faces", action="recognize", profile_id=fixed, revision=active
        )
    )
    denied(
        await first.send("faces", action="absent", profile_id=fixed), "invalid_format"
    )
    for client, uid in [(first, fixed), (first, other), (second, other)]:
        await recognize(client, uid, active)
    await settle(secure.hass)
    assert len(events) == 3
    assert events[0]["entity_id"] == events[1]["entity_id"] != events[2]["entity_id"]
    assert [e["person_entity_id"] for e in events] == [
        "person.alex_sample",
        "person.blair_sample",
        "person.blair_sample",
    ]
    assert fixed not in str(events) and other not in str(events)
    assert kitchen.state(KEY).state == office.state(KEY).state == "person.blair_sample"
    assert kitchen.state(KEY).attributes["initial"] == "B"
    handler = secure.view.runtime_data.faces
    await handler.set_enabled(office.install, False)
    await settle(secure.hass)
    assert "recognized_at" not in office.state(KEY).attributes
    assert kitchen.state(KEY).state == "person.blair_sample"
    await handler.set_enabled(office.install, True)
    await settle(secure.hass)
    assert office.state(KEY).state != "person.blair_sample"
    await request(first, "delete", profile_id=other)
    assert "recognized_at" not in kitchen.state(KEY).attributes
    current = await sync(first)
    denied(
        await second.send(
            "faces", action="recognize", profile_id=other, revision=current["revision"]
        )
    )
    await recognize(first, fixed, current["revision"])
    await request(first, "delete", profile_id=fixed)
    assert "recognized_at" not in office.state(KEY).attributes


async def test_person_permissions_missing_entity_and_removed_tablet(
    secure, monkeypatch
):
    hass = secure.hass
    assert await async_setup_component(hass, "person", {})
    people = hass.data[DATA_PERSON].storage_collection
    person = await people.async_create_item({"name": "Sam", "device_trackers": []})
    entity = er.async_get(hass).async_get_entity_id("person", "person", person["id"])
    events = arrivals(secure)
    tablet, client = await pair(secure)
    uid = await enroll(client, person_id=person["id"])
    session = secure.view.runtime_data.channels[tablet.install]
    permissions = session.connection.user.permissions
    check = type(permissions).check_entity
    with monkeypatch.context() as patch:
        patch.setattr(
            type(permissions),
            "check_entity",
            lambda self, name, policy: name != entity and check(self, name, policy),
        )
        gallery = await sync(client)
        assert "person_entity_id" not in gallery["profiles"][0]
        denied(
            await client.send(
                "faces",
                action="recognize",
                profile_id=uid,
                revision=gallery["revision"],
            )
        )
    assert not events
    hass.states.async_remove(entity)
    current = await sync(client)
    await recognize(client, uid, current["revision"])
    await settle(hass)
    state = tablet.state(KEY)
    assert state.state == "person" and state.attributes["initial"] == "S"
    assert len(events) == 1
    assert "person_entity_id" not in events[0]
    hass.config_entries.async_remove_subentry(secure.view, tablet.row.subentry_id)
    await settle(hass)
    assert hass.states.get(state.entity_id) is None


async def test_sensor_permission_and_registration_boundaries(secure, monkeypatch):
    await setup_people(secure)
    events = arrivals(secure)
    tablet, client = await pair(secure)
    uid = await enroll(client)
    gallery = await sync(client)
    eid = gallery["recognition_entity_id"]
    payload = {
        "action": "recognize",
        "profile_id": uid,
        "revision": gallery["revision"],
    }
    denied(
        await client.send("faces", **payload, entity_id="sensor.fake"), "invalid_format"
    )
    for age in (-1, 1.2, False, None, "15000"):
        denied(
            await client.send("faces", **payload, previous_match_age_ms=age),
            "invalid_format",
        )
    denied(
        await client.send("faces", action="absent", previous_match_age_ms=0),
        "invalid_format",
    )
    session = secure.view.runtime_data.channels[tablet.install]
    permissions = session.connection.user.permissions
    check = type(permissions).check_entity
    with monkeypatch.context() as patch:
        patch.setattr(
            type(permissions),
            "check_entity",
            lambda self, name, policy: name != eid and check(self, name, policy),
        )
        assert (await sync(client))["recognition_entity_id"] is None
        denied(await client.send("faces", **payload))
    assert not events
    result(await client.send("faces", **payload))
    result(await report(tablet, "off"))
    await settle(secure.hass)
    assert "recognized_at" not in tablet.state(KEY).attributes
    denied(await client.send("faces", **payload))
    result(await report(tablet, "on"))
    await settle(secure.hass)
    assert tablet.state(KEY).state != "person.alex_sample"
    await tablet.disable(KEY)
    disabled = await sync(client)
    assert disabled["recognition_entity_id"] is None
    assert (
        not {
            "recognition_repeat_ms",
            "recognition_powered_ms",
            "recognition_battery_ms",
            "recognition_return_ms",
        }
        & disabled.keys()
    )
    denied(await client.send("faces", **payload))
    assert len(events) == 1


async def test_signed_lan_accepts_only_verified_gallery_results(lab):
    await setup_people(lab)
    events = arrivals(lab)
    tablet = await registered(lab, "Office")
    result(await report(tablet, "on"))
    await settle(lab.hass)
    client = Client(lab, "Office", "Tablet", "0.1.4", tablet.key)
    prepare = await negotiate(client)

    async def call(action, **fields):
        packet, read = prepare({"action": action, **fields})
        return read(await client.send("faces_lan", **packet))

    enabled = await call("enable")
    saved = await call("enroll", revision=enabled["revision"], **REQUEST)
    gallery = await call("sync", model=REQUEST["model"])
    assert gallery["recognition_entity_id"] == tablet.entities()[KEY]
    fields = {"profile_id": saved["profile_id"], "revision": gallery["revision"]}
    denied(await client.send("faces", action="recognize", **fields))
    assert gallery["recognition_powered_ms"] == 2_000
    assert gallery["recognition_battery_ms"] == 15_000
    assert gallery["recognition_repeat_ms"] == 60_000
    assert gallery["recognition_return_ms"] == 1_800_000
    assert await call("recognize", **fields) == {"accepted": True}
    repeat = await call("recognize", **fields, previous_match_age_ms=2_000)
    assert repeat == {"accepted": True}
    assert await call("absent") == {"accepted": True}
    await settle(lab.hass)
    assert len(events) == 1 and tablet.state(KEY).state == "person.alex_sample"
