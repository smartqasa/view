"""Exercise live tablet recognition over signed, disposable Home Assistant sessions."""

from datetime import timedelta
from time import time
from types import SimpleNamespace

import pytest
from conftest import Client, settle
from homeassistant.components.person.const import DATA_PERSON
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from test_face_lan import negotiate
from test_face_profiles import REQUEST
from test_faces import request, sync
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
    if "person_id" in data:
        del data["guest_name"]
    return (await request(client, "enroll", revision=revision, **data))["profile_id"]


async def recognize(client, profile, revision):
    assert (await request(client, "recognize", profile_id=profile, revision=revision))[
        "accepted"
    ]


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
            "kind": "person",
        }
    ]
    assert uid not in str(tablet.state(KEY).attributes)
    for seconds in (5, 15, 59):
        now += timedelta(seconds=seconds)
        await recognize(client, uid, revision)
        await settle(hass)
        assert len(events) == 1
        assert tablet.state(KEY).attributes["recognized_at"] == now.isoformat()
    assert (await request(client, "absent"))["accepted"]
    assert tablet.state(KEY).state == entity
    for index, gap in enumerate((1, 60, 86400), start=2):
        now += timedelta(seconds=gap)
        await recognize(client, uid, revision)
        await settle(hass)
        assert len(events) == index and events[-1]["recognized_at"] == now.isoformat()
    await collection.async_delete_item(person["id"])
    await settle(hass)
    assert "recognized_at" not in tablet.state(KEY).attributes
    assert tablet.state(KEY).state != entity


async def test_distinct_guests_later_tablet_pause_delete_and_expiry(
    secure, monkeypatch
):
    events = arrivals(secure)
    office, first = await pair(secure)
    fixed = await enroll(first)
    expiry = int(time()) + 300
    other = await enroll(
        first, guest_name="Guest Two", expires_at=expiry, household=True
    )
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
    assert all(e["kind"] == "guest" and "person_entity_id" not in e for e in events)
    assert fixed not in str(events) and other not in str(events)
    assert kitchen.state(KEY).state == office.state(KEY).state == "guest"
    assert kitchen.state(KEY).attributes["initial"] == "G"
    handler = secure.view.runtime_data.faces
    await handler.set_enabled(office.install, False)
    await settle(secure.hass)
    assert "recognized_at" not in office.state(KEY).attributes
    assert kitchen.state(KEY).state == "guest"
    await handler.set_enabled(office.install, True)
    await settle(secure.hass)
    assert office.state(KEY).state != "guest"
    monkeypatch.setattr("custom_components.smartqasa_view.faces.time", lambda: expiry)
    await handler.maintain()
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
    assert len(events) == 1 and events[0]["kind"] == "person"
    assert "person_entity_id" not in events[0]
    hass.config_entries.async_remove_subentry(secure.view, tablet.row.subentry_id)
    await settle(hass)
    assert hass.states.get(state.entity_id) is None


async def test_sensor_permission_and_registration_boundaries(secure, monkeypatch):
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
    assert tablet.state(KEY).state != "guest"
    await tablet.disable(KEY)
    assert (await sync(client))["recognition_entity_id"] is None
    denied(await client.send("faces", **payload))
    assert len(events) == 1


async def test_signed_lan_accepts_only_verified_gallery_results(lab):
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
    assert await call("recognize", **fields) == {"accepted": True}
    assert await call("absent") == {"accepted": True}
    await settle(lab.hass)
    assert len(events) == 1 and tablet.state(KEY).state == "guest"
