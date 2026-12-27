"""Validation and Home Assistant metadata for optional read-only phone diagnostics."""

from datetime import datetime

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDataRate,
    UnitOfFrequency,
    UnitOfTemperature,
    UnitOfTime,
)

from . import phone_v2 as extended

PHONE_BINARY = frozenset(
    {
        "phone_wifi_enabled",
        "phone_wifi_connected",
        "phone_brightness_auto",
        "phone_rotation_auto",
        "phone_music_active",
        "phone_power_save",
    }
)
_PERCENTAGES = {
    "phone_screen_brightness",
    "phone_volume_media",
    "phone_volume_alarm",
    "phone_volume_notification",
    "phone_volume_ring",
    "phone_volume_call",
    "phone_volume_system",
}
_INTEGERS = {
    **dict.fromkeys(_PERCENTAGES, (0, 100)),
    "phone_wifi_signal": (-126, 0),
    "phone_wifi_frequency": (1, 100_000),
    "phone_wifi_link_speed": (1, 100_000),
    "phone_screen_timeout": (0, 86_400),
}
_OPTIONS = {
    "phone_ringer_mode": ("silent", "vibrate", "normal"),
    "phone_battery_state": ("charging", "discharging", "full", "not_charging"),
    "phone_charger_type": ("none", "ac", "usb", "wireless", "dock"),
}
_TEMPERATURE = "phone_battery_temperature"
_MEASUREMENTS = {
    "phone_wifi_signal": (
        SensorDeviceClass.SIGNAL_STRENGTH,
        SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    ),
    "phone_wifi_frequency": (SensorDeviceClass.FREQUENCY, UnitOfFrequency.MEGAHERTZ),
    "phone_wifi_link_speed": (
        SensorDeviceClass.DATA_RATE,
        UnitOfDataRate.MEGABITS_PER_SECOND,
    ),
    _TEMPERATURE: (SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS),
}
PHONE_SENSORS = frozenset({*_INTEGERS, *_OPTIONS, _TEMPERATURE})
PHONE_BINARY |= extended.FLAGS
PHONE_SENSORS |= extended.SENSORS
PHONE_READINGS = PHONE_BINARY | PHONE_SENSORS

# Primary readings follow the Companion device page. Settings, metadata,
# network and Health Connect readings remain in Diagnostic.
PRIMARY = frozenset(
    f"phone_{key}"
    for key in [
        "geocoded_location",
        "active_notification_count",
        "android_auto",
        "audio_mode",
        "bluetooth_connection",
        "car_charging",
        "car_fuel",
        "car_name",
        "car_odometer",
        "car_speed",
        "detected_activity",
        "headphones",
        "last_notification",
        "last_removed_notification",
        "last_used_app",
        "light",
        "media_session",
        "mic_muted",
        "music_active",
        "next_alarm",
        "phone_state",
        "pressure",
        "ringer_mode",
        "screen_brightness",
        "screen_timeout",
        "screen_orientation",
        "screen_rotation",
        "sleep_confidence",
        "sleep_segment",
        "speakerphone",
        "steps",
        "work_profile",
    ]
)


def default_precision(name):
    """The specific suggestions Core stores for these unit conversions."""
    if name in {
        "phone_wifi_frequency",
        "phone_wifi_link_speed",
        "phone_screen_timeout",
    }:
        return 2
    if name == _TEMPERATURE:
        return 1
    if name == "phone_battery_power":
        return 0
    return {"ms": 0, "min": 2, "s": 2, "°C": 1}.get(extended.UNITS.get(name))


def reading(name: str, value: object) -> str:
    """Validate the JSON type and range before canonicalizing an Android reading."""
    if type(name) is not str:
        raise ValueError
    if name in PHONE_BINARY and type(value) is bool:
        return "on" if value else "off"
    if name in _INTEGERS and type(value) is int:
        low, high = _INTEGERS[name]
        if low <= value <= high:
            return str(value)
    if name in _OPTIONS and type(value) is str and value in _OPTIONS[name]:
        return value
    if (
        name == _TEMPERATURE
        and type(value) in (int, float)
        and -50 <= value <= 100
        and value == round(value, 1)
    ):
        return f"{value:.1f}" if value else "0.0"
    return extended.reading(name, value)


def native_value(name: str, value: str) -> int | float | str | datetime:
    """Decode a validated sensor reading for Home Assistant."""
    if name in extended.TIMESTAMPS:
        return extended.timestamp(value)
    if name in _INTEGERS or name in extended.INTEGERS:
        return int(value)
    if name == _TEMPERATURE or name in extended.NUMBERS:
        return float(value)
    if name in _OPTIONS or name in extended.TEXT:
        return value
    raise ValueError


def valid_saved(name: str, value: object) -> bool:
    """Only restore canonical values the phone schema can produce."""
    if type(name) is not str or type(value) is not str or not 1 <= len(value) <= 240:
        return False
    if name in PHONE_BINARY:
        return value in ("on", "off")
    try:
        if name in extended.TIMESTAMPS:
            return reading(name, value) == value
        return reading(name, native_value(name, value)) == value
    except ValueError:
        return False


def configure(entity, name: str) -> None:
    """Use measurement statistics only for readings, not phone settings."""
    entity._attr_entity_category = (
        None if name in PRIMARY else EntityCategory.DIAGNOSTIC
    )
    if name == "phone_wifi_connected":
        entity._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    elif name in extended.TIMESTAMPS:
        entity._attr_device_class = SensorDeviceClass.TIMESTAMP
    elif name in extended.UNITS:
        entity._attr_native_unit_of_measurement = extended.UNITS[name]
        if name == "phone_battery_power":
            entity._attr_device_class = SensorDeviceClass.POWER
            entity._attr_state_class = SensorStateClass.MEASUREMENT
        elif extended.UNITS[name] in ("ms", "min", "s"):
            entity._attr_device_class = SensorDeviceClass.DURATION
        elif extended.UNITS[name] == "°C":
            entity._attr_device_class = SensorDeviceClass.TEMPERATURE
    elif name in _OPTIONS:
        entity._attr_device_class = SensorDeviceClass.ENUM
        entity._attr_options = list(_OPTIONS[name])
    elif name in _PERCENTAGES:
        entity._attr_native_unit_of_measurement = PERCENTAGE
    elif name == "phone_screen_timeout":
        entity._attr_device_class = SensorDeviceClass.DURATION
        entity._attr_native_unit_of_measurement = UnitOfTime.SECONDS
    elif name in _MEASUREMENTS:
        entity._attr_device_class, entity._attr_native_unit_of_measurement = (
            _MEASUREMENTS[name]
        )
        entity._attr_state_class = SensorStateClass.MEASUREMENT
        if name == _TEMPERATURE:
            entity._attr_suggested_display_precision = 1
