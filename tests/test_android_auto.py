"""Exercise the Android Auto editor and one-shot phone protocol in real Core."""

import pytest
import pytest_asyncio
from conftest import Client, settle
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.core import callback

pytestmark = pytest.mark.asyncio
FEATURE = "android_auto_v1"
LIGHT = {
    "entity": "light.porch",
    "label": "Porch",
    "icon": "porch",
    "action": "toggle",
    "confirm": False,
}
DOOR = {
    "entity": "cover.gate",
    "label": "Gate",
    "icon": "gate",
    "action": "toggle",
    "confirm": True,
}
STATUS = {
    "entity": "sensor.indoor",
    "label": "Inside",
    "icon": "auto",
    "action": "status",
    "confirm": False,
}
FAVORITES = {
    "title": "Favorites",
    "icon": "favorites",
    "mode": "grid",
    "items": [LIGHT, DOOR],
}
TABS = [
    FAVORITES,
    {"title": "Status", "icon": "status", "mode": "list", "items": [STATUS]},
]


@pytest_asyncio.fixture
async def car(lab):
    await lab.setup()
    lab.editor = Client(lab, "Admin", "Browser", "1.0")
    await lab.editor.connect()
    lab.driver = await lab.hass.auth.async_create_user(
        "Driver", group_ids=[GROUP_ID_USER]
    )
    refresh = await lab.hass.auth.async_create_refresh_token(
        lab.driver, client_id="http://127.0.0.1/"
    )
    lab.token = lab.hass.auth.async_create_access_token(refresh)
    lab.phone = await lab.register("Driver", name="Driver")
    await lab.phone.subscribe(phone_sensors_v2=True)
    lab.hass.states.async_set("light.porch", "off")
    lab.hass.states.async_set(
        "cover.gate", "closed", {"device_class": "gate", "supported_features": 3}
    )
    lab.hass.states.async_set("sensor.indoor", "71", {"unit_of_measurement": "°F"})
    lab.executed = []

    @callback
    def record(call):
        lab.executed.append(
            (call.domain, call.service, dict(call.data), call.context.user_id)
        )

    for domain, methods in {
        "cover": ("open_cover", "close_cover"),
        "light": ("turn_on", "turn_off"),
        "switch": ("turn_on", "turn_off"),
        "scene": ("turn_on",),
        "script": ("turn_on",),
    }.items():
        for method in methods:
            lab.hass.services.async_register(domain, method, record)
    return lab


async def save(car, tabs=TABS, revision=0, *, device=None):
    return await car.editor.send(
        "auto_save", phone=(device or car.phone).install, revision=revision, tabs=tabs
    )


async def session(phone):
    client = Client(phone.lab, "Auto", "Car", "1.0", phone.key)
    assert (await client.open())["success"]
    return client


async def get(phone):
    result = await (await session(phone)).send("auto_get")
    assert result["success"], result
    return result["result"]


async def tap(car, **kwargs):
    fields = {"revision": 1, "tab": 0, "item": 0, "confirmed": False, "state": "off"}
    return await (await session(car.phone)).send("auto_tap", **{**fields, **kwargs})


async def test_admin_per_phone_save_conflict_isolation_and_reload(car):
    tablet = await car.register("Managed")
    await tablet.subscribe()
    await tablet.report(display_mode="Kiosk")
    assert not (await car.phone.send("auto_list"))["success"]
    assert not (
        await car.phone.send(
            "auto_save", phone=car.phone.install, revision=0, tabs=TABS
        )
    )["success"]
    assert not (await save(car, device=tablet))["success"]
    assert not (await (await session(tablet)).send("auto_get"))["success"]
    expected = {
        "id": car.phone.install,
        "name": "Driver",
        "connected": True,
        "revision": 0,
        "tabs": [],
    }
    assert (await car.editor.send("auto_list"))["result"] == {"phones": [expected]}
    assert await get(car.phone) == {"revision": 0, "tabs": []}
    before = dict(car.phone.row.data)
    assert (await save(car))["result"] == {**expected, "revision": 1, "tabs": TABS}
    assert car.phone.row.data == {**before, FEATURE: {"revision": 1, "tabs": TABS}}
    assert (await save(car))["error"]["code"] == "conflict"
    other = await car.register("Other", name="Personal")
    await other.subscribe(phone_sensors_v2=True)
    assert await get(other) == {"revision": 0, "tabs": []}
    assert not (await other.send("auto_get"))["success"]
    assert await car.hass.config_entries.async_reload(car.view.entry_id)
    await settle(car.hass)
    assert (await get(car.phone))["revision"] == 1
    assert await get(other) == {"revision": 0, "tabs": []}
    assert (await save(car, revision=1))["result"]["connected"] is False


async def test_exact_schema_and_bounded_configuration(car):
    invalid = [
        dict(LIGHT, action="open"),
        dict(STATUS, action="on"),
        dict(STATUS, confirm=True),
        dict(LIGHT, service="light.toggle"),
        dict(LIGHT, label=" x"),
        dict(LIGHT, label=""),
        dict(LIGHT, label="a\nb"),
        dict(LIGHT, label="x" * 25),
        dict(LIGHT, icon="unknown"),
        dict(LIGHT, entity="light.missing"),
        dict(LIGHT, entity="light.porch,light.all"),
        dict(LIGHT, entity=["light.porch"]),
        dict(LIGHT, action=["toggle"]),
        dict(LIGHT, entity="lock.front", action="unlock"),
        dict(LIGHT, entity="alarm_control_panel.home", action="disarm"),
        dict(LIGHT, entity="button.open", action="status"),
        dict(LIGHT, confirm=1),
        {},
    ]
    for entity in ("lock.front", "alarm_control_panel.home", "button.open"):
        car.hass.states.async_set(entity, "off")
    tabs = [
        [],
        TABS[:1],
        TABS * 3,
        [dict(FAVORITES, title="t" * 15), TABS[1]],
        [dict(FAVORITES, icon="auto"), TABS[1]],
        [dict(FAVORITES, mode="map"), TABS[1]],
        [dict(FAVORITES, extra=True), TABS[1]],
        [dict(FAVORITES, items=[LIGHT] * 7), TABS[1]],
        *[[dict(FAVORITES, items=[item]), TABS[1]] for item in invalid],
    ]
    for value in tabs:
        assert (await save(car, value))["error"]["code"] == "invalid_layout"
    assert not (await save(car, revision=False))["success"]
    assert FEATURE not in car.phone.row.data
    assert (await save(car, [dict(FAVORITES, items=[])] * 4))["success"]


async def test_snapshot_state_changes_disable_motion_and_unavailable_targets(car):
    assert (await save(car))["success"]
    data = await get(car.phone)
    items = data["tabs"][0]["items"]
    assert items[1] == {
        **DOOR,
        "state": "closed",
        "display": "Closed",
        "available": True,
        "device_class": "gate",
    }
    assert data["tabs"][1]["items"][0]["display"] == "71°F"
    car.hass.states.async_set("sensor.indoor", "Air\u200b\nquality\u0000ok")
    sensor = (await get(car.phone))["tabs"][1]["items"][0]
    assert sensor["display"] == "Air quality ok"
    assert sensor["state"] == "Air\u200b\nquality\u0000ok"
    car.hass.states.async_set("cover.gate", "opening")
    car.hass.states.async_set("light.porch", "unavailable")
    car.hass.states.async_remove("sensor.indoor")
    data = await get(car.phone)
    assert all(not item["available"] for tab in data["tabs"] for item in tab["items"])
    assert data["tabs"][0]["items"][0]["display"] == "Unavailable"
    assert data["tabs"][1]["items"][0]["display"] == "Entity missing"
    assert (await save(car, revision=1))["success"]
    assert not (await tap(car, revision=2, item=1, confirmed=True, state="opening"))[
        "success"
    ]
    assert not (await tap(car, revision=2, state="unavailable"))["success"]
    assert not car.executed


async def test_one_shot_state_revision_confirmation_and_user_context(car):
    assert (await save(car))["success"]
    assert (await tap(car, revision=0))["error"]["code"] == "conflict"
    assert (await tap(car, state="on"))["error"]["code"] == "conflict"
    for fields in (
        {"item": -1},
        {"tab": -1},
        {"item": 2},
        {"tab": 2},
        {"tab": False},
        {"tab": 1, "state": "71"},
        {"entity": "light.other"},
        {"service": "turn_on"},
        {"item": 1, "state": "closed", "confirmed": 1},
    ):
        assert not (await tap(car, **fields))["success"]
    assert (await tap(car, item=1, state="closed"))["error"][
        "code"
    ] == "confirmation_required"
    assert not car.executed
    client = await session(car.phone)
    request = {"revision": 1, "tab": 0, "item": 1, "confirmed": True, "state": "closed"}
    assert (await client.send("auto_tap", **request))["success"]
    assert not (await client.send("auto_tap", **request))["success"]
    assert not (await client.send("auto_get"))["success"]
    assert (await tap(car))["success"]
    assert car.executed == [
        ("cover", "open_cover", {"entity_id": "cover.gate"}, car.driver.id),
        ("light", "turn_on", {"entity_id": "light.porch"}, car.driver.id),
    ]
    assert car.view.runtime_data.channels[car.phone.install].valid()


@pytest.mark.parametrize("policy", [POLICY_READ, POLICY_CONTROL])
async def test_recheck_permissions_mask_labels_and_keep_indices(
    car, monkeypatch, policy
):
    assert (await save(car))["success"]
    assert (await get(car.phone))["tabs"][0]["items"][0]["available"]
    permissions = type(car.driver.permissions)
    check = permissions.check_entity

    def restrict(self, entity_id, operation):
        if entity_id == "light.porch" and operation == policy:
            return False
        return check(self, entity_id, operation)

    monkeypatch.setattr(permissions, "check_entity", restrict)
    data = await get(car.phone)
    assert "porch" not in str(data).lower()
    first, second = data["tabs"][0]["items"]
    assert not first["available"] and first["entity"] == ""
    assert second["entity"] == DOOR["entity"]
    assert (await tap(car))["error"]["code"] == "not_authorized"
    assert not car.executed


async def test_role_change_deleted_registration_and_expired_proof(car):
    assert (await save(car))["success"]
    client = await session(car.phone)
    for current in car.view.runtime_data.sessions.values():
        current.one_shot_until = 0
    assert not (await client.send("auto_get"))["success"]
    await car.phone.report(display_mode="Kiosk")
    assert (await car.editor.send("auto_list"))["result"] == {"phones": []}
    assert not (await (await session(car.phone)).send("auto_get"))["success"]
    await car.phone.report(display_mode="Phone")
    client = await session(car.phone)
    car.hass.config_entries.async_remove_subentry(car.view, car.phone.row.subentry_id)
    await settle(car.hass)
    assert (await client.ws.receive_json())["event"]["kind"] == "revoked"
    assert not (await client.send("auto_get"))["success"]
    assert not car.executed


async def test_scene_script_and_explicit_switch_actions_and_failed_service(car):
    controls = [
        dict(LIGHT, entity="scene.arrive", action="run"),
        dict(LIGHT, entity="script.leave", action="run"),
        dict(LIGHT, entity="switch.fountain", action="off"),
        dict(DOOR, action="close"),
        dict(STATUS, entity="lock.entry"),
        dict(STATUS, entity="alarm_control_panel.home"),
    ]
    for item, value in zip(
        controls, ("unknown", "off", "on", "open", "locked", "armed_away"), strict=True
    ):
        car.hass.states.async_set(item["entity"], value)
    assert (await save(car, [dict(FAVORITES, items=controls), TABS[1]]))["success"]
    items = (await get(car.phone))["tabs"][0]["items"]
    assert [item["display"] for item in items] == [
        "Run scene",
        "Run script",
        "On",
        "Open",
        "Locked",
        "Armed away",
    ]
    for index, item in enumerate(items):
        result = await tap(car, item=index, state=item["state"], confirmed=True)
        assert result["success"] == (index < 4)
    assert [call[:2] for call in car.executed] == [
        ("scene", "turn_on"),
        ("script", "turn_on"),
        ("switch", "turn_off"),
        ("cover", "close_cover"),
    ]
    car.hass.states.async_set("script.leave", "on")
    assert not (await tap(car, item=1, state="on"))["success"]
    car.hass.states.async_set("cover.gate", "open", {"supported_features": 1})
    assert not (await tap(car, item=3, state="open", confirmed=True))["success"]

    @callback
    def fail(call):
        raise RuntimeError("private error from integration")

    car.hass.services.async_register("switch", "turn_off", fail)
    result = await tap(car, item=2, state="on")
    assert result["error"]["code"] == "action_failed"
    assert "private" not in str(result)
