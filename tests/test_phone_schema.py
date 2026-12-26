"""Check the read-only phone schema in the packaged Home Assistant component."""

import json

import pytest
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorEntity

FLAGS = {
    "phone_wifi_enabled",
    "phone_wifi_connected",
    "phone_brightness_auto",
    "phone_rotation_auto",
    "phone_music_active",
    "phone_power_save",
}
INTEGERS = {
    "phone_wifi_signal": (-126, 0, "dBm", "signal_strength"),
    "phone_wifi_frequency": (1, 100_000, "MHz", "frequency"),
    "phone_wifi_link_speed": (1, 100_000, "Mbit/s", "data_rate"),
    "phone_screen_timeout": (0, 86_400, "s", "duration"),
    "phone_screen_brightness": (0, 100, "%", None),
    **{
        f"phone_volume_{stream}": (0, 100, "%", None)
        for stream in ("media", "alarm", "notification", "ring", "call", "system")
    },
}
ENUMS = {
    "phone_ringer_mode": ["silent", "vibrate", "normal"],
    "phone_battery_state": ["charging", "discharging", "full", "not_charging"],
    "phone_charger_type": ["none", "ac", "usb", "wireless", "dock"],
}
TEMP = "phone_battery_temperature"


@pytest.fixture(scope="session")
def schema(release):
    from custom_components.smartqasa_view import phone

    return phone


def test_schema_and_labels(schema, release):
    assert schema.PHONE_BINARY - schema.extended.FLAGS == FLAGS
    assert schema.PHONE_SENSORS - schema.extended.SENSORS == {*INTEGERS, *ENUMS, TEMP}
    assert schema.PHONE_READINGS == schema.PHONE_BINARY | schema.PHONE_SENSORS
    root = release / "custom_components" / "smartqasa_view"
    labels = json.loads((root / "translations/en.json").read_text(encoding="utf-8"))["entity"]
    icons = json.loads((root / "icons.json").read_text(encoding="utf-8"))["entity"]
    for name in schema.PHONE_READINGS:
        domain = "binary_sensor" if name in schema.PHONE_BINARY else "sensor"
        key = f"diag_{name}"
        assert labels[domain][key]["name"]
        assert icons[domain][key]["default"].startswith("mdi:")
        if name in ENUMS:
            assert set(labels[domain][key]["state"]) == set(ENUMS[name])
    assert "last check-in" in labels["binary_sensor"]["diag_phone_interactive"]["name"]
    for name in ("phone_interactive", "phone_ssid", "phone_volume_hidden", "brightness"):
        with pytest.raises(ValueError):
            schema.reading(name, True)
        assert not schema.valid_saved(name, "on")


@pytest.mark.parametrize("name", sorted(FLAGS))
def test_binary(schema, name):
    entity = BinarySensorEntity()
    schema.configure(entity, name)
    if name == "phone_wifi_connected":
        assert entity.device_class == "connectivity"
    for raw, expected in ((True, "on"), (False, "off")):
        assert schema.reading(name, raw) == expected
        assert schema.valid_saved(name, expected)
    for invalid in (0, 1, "true", None, [], {}):
        with pytest.raises(ValueError):
            schema.reading(name, invalid)
        assert not schema.valid_saved(name, invalid)


@pytest.mark.parametrize("name", INTEGERS)
def test_integer_readings(schema, name):
    low, high, unit, device_class = INTEGERS[name]
    entity = SensorEntity()
    schema.configure(entity, name)
    assert entity.native_unit_of_measurement == unit
    assert entity.device_class == device_class
    if name.startswith("phone_wifi_"):
        assert entity.state_class == "measurement"
    for value in (low, high):
        saved = schema.reading(name, value)
        assert saved == str(value) and schema.valid_saved(name, saved)
        assert type(schema.native_value(name, saved)) is int
        assert schema.native_value(name, saved) == value
    for invalid in (low - 1, high + 1, True, False, float(low), str(low), None, {}):
        with pytest.raises(ValueError):
            schema.reading(name, invalid)
    for invalid in (low, str(high + 1), f" {low}", f"0{high}", f"{high}.0", "+1", "1e0"):
        assert not schema.valid_saved(name, invalid)


@pytest.mark.parametrize("name", ENUMS)
def test_enumerations(schema, name):
    entity = SensorEntity()
    schema.configure(entity, name)
    assert entity.device_class == "enum" and entity.options == ENUMS[name]
    for option in entity.options:
        assert schema.reading(name, option) == schema.native_value(name, option) == option
        assert schema.valid_saved(name, option)
    for invalid in (entity.options[0].upper(), entity.options[0] + " ", "unknown", None, {}):
        with pytest.raises(ValueError):
            schema.reading(name, invalid)
        assert not schema.valid_saved(name, invalid)


def test_battery_temperature(schema):
    entity = SensorEntity()
    schema.configure(entity, TEMP)
    assert entity.device_class == "temperature" and entity.native_unit_of_measurement == "°C"
    assert entity.state_class == "measurement" and entity.suggested_display_precision == 1
    for raw, expected in ((-50, "-50.0"), (-0.0, "0.0"), (23.7, "23.7"), (100, "100.0")):
        assert schema.reading(TEMP, raw) == expected and schema.valid_saved(TEMP, expected)
        assert schema.native_value(TEMP, expected) == raw
    for invalid in (True, "2.5", 0.01, -50.1, 100.1, float("nan"), float("inf"), None):
        with pytest.raises(ValueError):
            schema.reading(TEMP, invalid)
    for invalid in ("-0.0", "0", "1.00", "0.01", "-50.1", "100.1", "nan", "inf", [], None):
        assert not schema.valid_saved(TEMP, invalid)
