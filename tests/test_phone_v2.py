"""Exercise negotiated Phone snapshots through a real authenticated Core socket."""

import json
from datetime import datetime

import pytest
from conftest import Client, run_core, settle
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

GRANTS = {"finder": False, "reboot": False}
PHONE = {
    "display_mode": "Phone",
    "interactive": True,
    "view_installed": "0.1.0-internal.9",
}
SAMPLE = {
    "phone_wifi_signal": -58,
    "phone_device_locked": False,
    "phone_car_speed": 8.2,
    "phone_volume_assistant": 41,
    "phone_geocoded_location": "Example Street",
    "phone_sleep_confidence": 76,
    "health_connect_heart_rate": 65,
    "health_connect_sleep_start": "2026-01-01T01:00:00.123456789Z",
}


@pytest.fixture
def schema(release):
    from custom_components.smartqasa_view import phone

    return phone


def examples(schema):
    ext = schema.extended
    return {
        **dict.fromkeys(ext.FLAGS, True),
        **dict.fromkeys(ext.TEXT, "Available"),
        **dict.fromkeys(ext.TIMESTAMPS, "2026-01-01T00:00:00Z"),
        **{name: low for name, (low, _, _) in ext.INTEGERS.items()},
        **{name: high for name, (_, high, _) in ext.NUMBERS.items()},
    }


def test_extended_schema_has_only_known_readings(schema):
    ext = schema.extended
    values = examples(schema)
    assert len(values) == 124
    assert len(schema.PRIMARY) == 32
    assert len(schema.PHONE_READINGS) == 145
    assert set(values) == ext.SENSORS | ext.FLAGS
    assert len([k for k in values if k.startswith("health_connect_")]) == 37
    for name, value in values.items():
        canonical = schema.reading(name, value)
        assert schema.valid_saved(name, canonical), name
        if name in ext.TIMESTAMPS:
            assert isinstance(schema.native_value(name, canonical), datetime)
        elif name not in ext.FLAGS:
            assert schema.native_value(name, canonical) == value
        for invalid in [None, [], {}, True if name not in ext.FLAGS else 1]:
            with pytest.raises(ValueError):
                schema.reading(name, invalid)
        assert not schema.valid_saved(name, None)
    for name, (low, high, _) in (ext.NUMBERS | ext.INTEGERS).items():
        for valid in low, high:
            assert schema.valid_saved(name, schema.reading(name, valid))
        for invalid in (low - 1, high + 1, "0", True, float("nan"), float("inf")):
            with pytest.raises(ValueError):
                schema.reading(name, invalid)
        assert not schema.valid_saved(name, "NaN")
    for invalid in ("", " ", " \n", "a\x00b", "x" * 241):
        with pytest.raises(ValueError):
            schema.reading("phone_car_name", invalid)
    assert schema.valid_saved("phone_car_name", "z" * 240)
    for invalid in (
        "2026-02-30T01:00:00Z",
        "2026-01-01",
        "2026-01-01T01:00:00+01:00",
        "now",
    ):
        assert not schema.valid_saved("health_connect_sleep_end", invalid)
    for invalid in (90.0, 45, 360, -1):
        with pytest.raises(ValueError):
            schema.reading("phone_screen_rotation", invalid)


async def start(lab, name="Test Phone"):
    client = await lab.register("phone", name=name, version=PHONE["view_installed"])
    await client.subscribe(phone_sensors_v2=True, permissions=GRANTS)
    return client


async def share(client, extras, **changes):
    await client.report(**PHONE, phone_sensors_v2=True, phone_sensors=extras, **changes)


async def retain(client, keys):
    await client.subscribe(phone_sensors_v2=True, permissions=GRANTS)
    assert (
        await client.send(
            "report",
            permissions=GRANTS,
            status=None,
            retain_battery=True,
            retain_phone_sensors=sorted(keys),
        )
    )["success"]
    await settle(client.lab.hass)


@pytest.mark.asyncio
async def test_battery_power_reports_signed_watts_on_the_same_entity(lab):
    phone = await start(lab)
    key = "diag_phone_battery_power"
    entity_id = phone.entities()[key]
    registry = er.async_get(lab.hass)
    for watts in (-2.75, 0, 8.5):
        await share(phone, {"phone_battery_power": watts})
        state = phone.state(key)
        assert state.entity_id == entity_id
        assert registry.async_get(entity_id).unique_id == f"{phone.install}_{key}"
        assert float(state.state) == watts
        assert state.attributes["unit_of_measurement"] == "W"
        assert state.attributes["device_class"] == "power"
        assert state.attributes["state_class"] == "measurement"

    await share(phone, {})
    assert registry.async_get(entity_id).disabled_by is er.RegistryEntryDisabler.INTEGRATION


@pytest.mark.asyncio
async def test_current_phone_has_one_catalog_with_per_reading_consent(lab, schema):
    phone = await start(lab)
    await retain(phone, SAMPLE)
    assert not any(phone.state(k) for k in phone.entities() if k.startswith("diag_"))
    await share(phone, {})
    ids = phone.entities()
    registry = er.async_get(lab.hass)
    for key in schema.PHONE_READINGS:
        eid = ids[f"diag_{key}"]
        assert (
            registry.async_get(eid).disabled_by is er.RegistryEntryDisabler.INTEGRATION
        )
        assert lab.hass.states.get(eid) is None
        category = registry.async_get(eid).entity_category
        assert category == (None if key in schema.PRIMARY else "diagnostic")
    full = {
        **examples(schema),
        **dict.fromkeys(schema.PHONE_BINARY - schema.extended.FLAGS, True),
        **{name: low for name, (low, _) in schema._INTEGERS.items()},
        **{name: options[0] for name, options in schema._OPTIONS.items()},
        "phone_battery_temperature": 23.4,
    }
    assert set(full) == schema.PHONE_READINGS
    await share(phone, full)
    assert phone.entities() == ids
    assert not lab.view.runtime_data.report(phone.row).admin_ready
    for key in full:
        assert phone.state(f"diag_{key}").state not in ("unavailable", "unknown"), key
    assert (
        phone.state("diag_health_connect_heart_rate").attributes["unit_of_measurement"]
        == "bpm"
    )
    assert (
        phone.state("diag_phone_car_speed").attributes["unit_of_measurement"] == "m/s"
    )
    assert (
        phone.state("diag_phone_next_alarm").attributes["device_class"] == "timestamp"
    )
    assert set(phone.controls()) == {"push_connected"}
    await retain(phone, full)
    assert set(full) <= phone.row.data["phone_restore"].keys()
    # Narrowing the selection withdraws readings without changing entity IDs.
    await share(phone, {"phone_wifi_signal": -60})
    assert phone.entities() == ids
    assert phone.state("diag_phone_wifi_signal").state == "-60"
    for key in examples(schema):
        assert registry.async_get(ids[f"diag_{key}"]).disabled
    assert not (examples(schema).keys() & phone.row.data["phone_restore"].keys())
    await share(phone, {})
    for key in full:
        assert registry.async_get(ids[f"diag_{key}"]).disabled
    assert not (set(full) & phone.row.data["phone_restore"].keys())


@pytest.mark.asyncio
async def test_identify_phone_while_reporting_is_off_and_no_access_is_granted(
    lab, schema
):
    client = await lab.register("new")
    assert not any(k.startswith("diag_") for k in client.entities())
    await client.subscribe(phone_sensors_v2=True, permissions=GRANTS)
    ids = client.entities()
    assert len([key for key in ids if key.startswith("diag_")]) == 145
    registry = er.async_get(lab.hass)
    for key in schema.PHONE_READINGS:
        eid = ids[f"diag_{key}"]
        assert (
            registry.async_get(eid).disabled_by is er.RegistryEntryDisabler.INTEGRATION
        )
        assert lab.hass.states.get(eid) is None
    assert not lab.view.runtime_data.report(client.row).values
    assert "phone_restore" not in client.row.data
    assert not lab.view.runtime_data.report(client.row).admin_ready
    assert "tracker" not in ids
    assert (await client.send("report", status=None))["success"]
    await settle(lab.hass)
    assert client.entities() == ids
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    assert client.entities() == ids


@pytest.mark.asyncio
async def test_identification_alone_does_not_change_native_preferences(lab):
    phone = await lab.register("returning")
    data = dict(phone.row.data)
    data.update(known=["dashboard_capture", "view_remote_maintenance"])
    lab.hass.config_entries.async_update_subentry(lab.view, phone.row, data=data)
    await settle(lab.hass)
    registry = er.async_get(lab.hass)
    flags = [phone.entities()[f"diag_{key}"] for key in data["known"]]
    for eid in flags:
        registry.async_update_entity_options(eid, "conversation", {"should_expose": False})
    await phone.subscribe(phone_sensors_v2=True, permissions=GRANTS)
    for eid in flags:
        assert not registry.async_get(eid).disabled
    assert not lab.view.runtime_data.report(phone.row).values
    assert "phone_restore" not in phone.row.data
    assert "diag_last_check_in" not in phone.entities()


@pytest.mark.asyncio
async def test_identity_marker_requires_subscribed_open_and_literal_true(lab):
    phone = await lab.register("phone")
    for params in (
        {"subscribe": False},
        {"subscribe": True, "phone_sensors_v2": 1},
        {"subscribe": True, "phone_sensors_v2": False},
        {"enroll": True, "subscribe": True},
    ):
        assert not (await phone.open(**{"phone_sensors_v2": True, **params}))["success"]
        assert not phone.row.data.get("phone_personal")
    await phone.subscribe(permissions=GRANTS)
    await phone.report(display_mode="Kiosk", interactive=True)
    assert "diag_phone_power_save" not in phone.entities()
    status = {**PHONE, "phone_sensors_v2": True, "phone_sensors": SAMPLE,
              "last_check_in": dt_util.utcnow().isoformat()}
    assert not (await phone.send("report", status=status))["success"]
    assert "phone_restore" not in phone.row.data


@pytest.mark.asyncio
async def test_mixed_reports_remain_scoped_across_restart_and_removal(
    release, tmp_path, unused_tcp_port
):
    async with run_core(release, tmp_path, unused_tcp_port) as first:
        phone = await start(first)
        other = await start(first, "Other phone")
        sent = dt_util.utcnow().isoformat()
        await share(phone, SAMPLE, last_check_in=sent)
        await share(other, {"health_connect_heart_rate": 90})
        ids = phone.entities()
        assert phone.state("diag_phone_geocoded_location").state == "Example Street"
        assert "Example Street" not in json.dumps(dict(phone.row.data))
        assert other.state("diag_phone_geocoded_location") is None
        assert other.state("diag_health_connect_heart_rate").state == "90.0"
        await retain(phone, SAMPLE.keys() - {"phone_geocoded_location"})
        assert "phone_geocoded_location" not in phone.row.data["phone_restore"]
        assert (
            phone.state("diag_health_connect_heart_rate").attributes["reported_at"]
            == sent
        )
    async with run_core(release, tmp_path, unused_tcp_port) as second:
        restored = Client(
            second, "Test Phone", "Phone", PHONE["view_installed"], phone.key
        )
        assert restored.entities() == ids
        assert restored.state("diag_health_connect_heart_rate").state == "65.0"
        assert (
            restored.state("diag_health_connect_heart_rate").attributes["reported_at"]
            == sent
        )
        assert restored.state("diag_health_connect_sleep_start").state.startswith(
            "2026-01-01T01:"
        )
        assert restored.state("diag_phone_geocoded_location") is None
        await restored.subscribe(phone_sensors_v2=True, permissions=GRANTS)
        await share(restored, {"health_connect_heart_rate": None})
        assert restored.state("diag_health_connect_heart_rate").state == "unavailable"
        assert "health_connect_heart_rate" not in restored.row.data["phone_restore"]
        await share(restored, SAMPLE)
        assert (await restored.send("report", status=None))["success"]
        await settle(second.hass)
        assert "phone_restore" not in restored.row.data
        assert restored.state("diag_phone_car_speed").state == "unavailable"
        second.hass.config_entries.async_remove_subentry(
            second.view, restored.row.subentry_id
        )
        await settle(second.hass)
        assert not restored.entities()
        assert other.install in second.view.runtime_data.batches
        assert phone.install not in second.view.runtime_data.batches


@pytest.mark.asyncio
async def test_v2_requires_live_phone_marker_and_strict_values(lab):
    client = await start(lab)
    extra = {"phone_sensors_v2": True, "phone_sensors": SAMPLE}
    for bad in (
        {"phone_sensors": SAMPLE},
        {"phone_sensors_v2": True},
        {**extra, "phone_sensors_v2": 1},
        {**extra, "phone_sensors_v2": False},
        {**extra, "display_mode": "Kiosk"},
        {**extra, "phone_sensors": {**SAMPLE, "unauthorized": None}},
        {**extra, "phone_sensors": {**SAMPLE, "health_connect_heart_rate": -2}},
    ):
        status = {**PHONE, "last_check_in": dt_util.utcnow().isoformat(), **bad}
        assert not (await client.raw("report", status=status, permissions=GRANTS))["success"]
    second = Client(lab, "Phone", "Phone", "test", client.key)
    assert (await second.open())["success"]
    status = {**PHONE, "last_check_in": dt_util.utcnow().isoformat(), **extra}
    assert not (await second.send("report", status=status))["success"]
    await settle(lab.hass)
    assert not any(client.state(k) for k in client.entities() if k.startswith("diag_"))
    assert "phone_restore" not in client.row.data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "label,accepted",
    [("Café 北", True), ("Maison\u00a0Nord", True), ("👩\u200d💻", False), (11, False)],
)
async def test_withdrawals_are_independent_of_malformed_siblings(lab, label, accepted):
    phone = await start(lab)
    await share(phone, SAMPLE)
    when = dt_util.utcnow().isoformat()
    status = {
        **PHONE,
        "last_check_in": when,
        "phone_sensors_v2": True,
        "phone_sensors": {"phone_wifi_signal": -55, "phone_wifi_connection": label},
    }
    reply = await phone.send("report", status=status)
    await settle(lab.hass)
    assert reply["success"] is accepted
    for key in ("health_connect_heart_rate", "phone_geocoded_location"):
        assert key not in phone.row.data["phone_restore"]
        state = phone.state("diag_" + key)
        assert not state or state.state == "unavailable"
    if accepted:
        assert phone.state("diag_phone_wifi_connection").state == label.replace("\u00a0", " ")
    else:
        assert phone.row.data["phone_sensors"] == ["phone_wifi_signal"]
        assert phone.state("diag_phone_wifi_signal").state == "-58"
    assert not (await phone.send("report", status={**status, "phone_sensors": SAMPLE}))["success"]


@pytest.mark.asyncio
async def test_rejected_report_cannot_withdraw_by_replay_or_restore_on_restart(
    release, tmp_path, unused_tcp_port
):
    async with run_core(release, tmp_path, unused_tcp_port) as lab:
        phone = await start(lab)
        sent = dt_util.utcnow().isoformat()
        await share(phone, SAMPLE, last_check_in=sent)
        status = {
            **PHONE,
            "last_check_in": sent,
            "phone_sensors_v2": True,
            "phone_sensors": {"phone_wifi_signal": 99},
        }
        assert not (await phone.send("report", status=status))["success"]
        assert "phone_geocoded_location" in phone.row.data["phone_restore"]
        status["last_check_in"] = dt_util.utcnow().isoformat()
        assert not (await phone.send("report", status=status))["success"]
        await settle(lab.hass)
    async with run_core(release, tmp_path, unused_tcp_port) as second:
        client = Client(second, "Test Phone", "Phone", PHONE["view_installed"], phone.key)
        assert "phone_geocoded_location" not in client.row.data["phone_restore"]
        assert not client.state("diag_phone_geocoded_location")
        await client.subscribe(phone_sensors_v2=True, permissions=GRANTS)
        assert not (await client.send("report", status={**status, "phone_sensors": SAMPLE}))[
            "success"
        ]


@pytest.mark.asyncio
async def test_fresh_background_subscriptions_can_only_reduce_existing_readings(lab):
    phone = await start(lab)
    await share(phone, SAMPLE, battery_level=80)
    when = phone.state("diag_phone_wifi_signal").attributes["reported_at"]
    for retained in [SAMPLE, ["phone_wifi_signal"], [], SAMPLE]:
        await retain(phone, retained)
        assert phone.state("diag_battery_level").state == "80"
        assert phone.state("diag_battery_level").attributes["reported_at"] == when
        if retained == ["phone_wifi_signal"]:
            assert phone.state("diag_phone_wifi_signal").state == "-58"
            assert phone.state("diag_phone_wifi_signal").attributes["reported_at"] == when
            assert "health_connect_heart_rate" not in phone.row.data["phone_restore"]
        if not retained:
            assert "phone_wifi_signal" not in phone.row.data["phone_restore"]
    assert not phone.row.data["phone_sensors"]


@pytest.mark.asyncio
async def test_one_status_refreshes_only_its_device_and_changed_readings(lab, schema, monkeypatch):
    a = await start(lab)
    b = await start(lab, "Another phone")
    values = examples(schema)
    await share(a, values)
    await share(b, SAMPLE)
    sent = a.state("diag_phone_car_speed").attributes["reported_at"]
    ids = a.entities()
    changed = set()
    lab.hass.bus.async_listen("state_changed", lambda e: changed.add(e.data["entity_id"]))
    fleet = lab.view.runtime_data
    touched = []
    original = fleet.report

    def count(row):
        touched.append(row.unique_id)
        return original(row)

    monkeypatch.setattr(fleet, "report", count)
    async def send(payload):
        changed.clear()
        touched.clear()
        status = {**PHONE, "last_check_in": dt_util.utcnow().isoformat(), "phone_sensors_v2": True,
                  "phone_sensors": payload}
        assert (await a.send("report",status=status,permissions=GRANTS))["success"]
        await settle(lab.hass)
        assert set(touched) == {a.install}
        return changed & set(ids.values())

    heartbeat = ids["diag_last_check_in"]
    assert await send(values) == {heartbeat}
    assert a.state("diag_phone_car_speed").attributes["reported_at"] == sent
    assert await send({**values,"phone_car_speed":9}) == {heartbeat,ids["diag_phone_car_speed"]}
    assert a.state("diag_phone_car_speed").attributes["reported_at"] != sent
    flow = await lab.hass.config_entries.options.async_init(lab.view.entry_id)
    result = await lab.hass.config_entries.options.async_configure(flow["flow_id"], {"every_report":True})
    assert result["type"]=="create_entry"
    await settle(lab.hass)
    assert len(await send(values)) >= len(values)
