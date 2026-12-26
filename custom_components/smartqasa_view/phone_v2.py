"""Additional Android diagnostics. The v1 list in phone.py stays frozen."""

import re
import unicodedata
from datetime import datetime

from homeassistant.util import dt as dt_util


def _phone(names):
    return {"phone_" + name for name in names.split()}


FLAGS = _phone(
    "app_inactive bluetooth_state device_locked device_secure doze headphones hotspot_state "
    "keyguard_locked keyguard_secure mic_muted mobile_data mobile_data_roaming nfc_state "
    "speakerphone work_profile android_auto car_charging ble_transmitter high_accuracy_mode"
)
TEXT = _phone(
    "accent_color tonal_palette app_importance app_standby_bucket audio_mode battery_health "
    "current_time_zone data_network_type_1 data_network_type_2 do_not_disturb geocoded_location "
    "hinge_status ipv6_addresses last_notification last_removed_notification last_update_trigger "
    "last_used_app media_session network_type os_version phone_state public_ip screen_orientation "
    "security_patch sim_1 sim_2 wifi_bssid wifi_connection wifi_ip_address car_name car_fuel_type "
    "car_ev_connector detected_activity"
)
TIMESTAMPS = _phone("last_reboot next_alarm") | {
    "health_connect_sleep_start",
    "health_connect_sleep_end",
}
_UTC = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?Z"
)

# Lower bound, upper bound and unit on the wire. Android integer counters must
# remain integers. Battery power can be negative when the phone discharges.
INTEGERS = {
    **dict.fromkeys(
        _phone("volume_accessibility volume_assistant volume_dtmf"), (0, 100, "%")
    ),
    **dict.fromkeys(
        _phone(
            "active_notification_count battery_cycle_count bluetooth_connection steps beacon_monitor"
        ),
        (0, 2_147_483_647, None),
    ),
    **dict.fromkeys(_phone("signal_strength_1 signal_strength_2"), (-200, 0, "dBm")),
    "phone_remaining_charge_time": (0, 2_147_483_647, "s"),
    "phone_high_accuracy_update_interval": (1, 2_147_483_647, "s"),
    "phone_screen_rotation": (0, 270, "°"),
}
NUMBERS = {
    **dict.fromkeys(
        _phone(
            "internal_storage external_storage car_battery car_fuel sleep_confidence"
        ),
        (0, 100, "%"),
    ),
    **dict.fromkeys(
        _phone("app_rx_gb app_tx_gb mobile_rx_gb mobile_tx_gb total_rx_gb total_tx_gb"),
        (0, 1e10, "GB"),
    ),
    "phone_battery_power": (-1000, 1000, "W"),
    "phone_app_memory": (0, 1e6, "MB"),
    "phone_light": (0, 1e7, "lx"),
    "phone_pressure": (0, 1e4, "hPa"),
    "phone_proximity": (0, 1e5, "cm"),
    "phone_car_range": (0, 1e10, "m"),
    "phone_car_odometer": (0, 1e10, "m"),
    "phone_car_speed": (0, 1e10, "m/s"),
    "phone_sleep_segment": (0, 1e10, "min"),
}
_HEALTH_UNITS = {
    "kcal": "active_calories_burned total_active_calories_burned total_calories_burned",
    "°C": "basal_body_temperature body_temperature",
    "kcal/day": "basal_metabolic_rate",
    "mg/dL": "blood_glucose",
    "%": "body_fat oxygen_saturation",
    "g": "body_water_mass bone_mass lean_body_mass weight",
    "mmHg": "diastolic_blood_pressure systolic_blood_pressure",
    "m": "distance elevation_gained height",
    "floors": "floors_climbed",
    "bpm": "heart_rate respiratory_rate resting_heart_rate",
    "ms": "heart_rate_variability",
    "mL": "hydration",
    "min": (
        "sleep_duration sleep_light_duration sleep_deep_duration sleep_rem_duration "
        "sleep_awake_duration sleep_awake_in_bed_duration sleep_out_of_bed_duration "
        "sleep_unspecified_duration sleep_unknown_duration"
    ),
    "steps": "steps",
    "mL/kg/min": "vo2_max",
}
NUMBERS.update(
    {
        "health_connect_" + name: (0, 100 if unit in ("%", "°C") else 1e10, unit)
        for unit, group in _HEALTH_UNITS.items()
        for name in group.split()
    }
)
UNITS = {key: bounds[2] for key, bounds in (INTEGERS | NUMBERS).items()}
SENSORS = frozenset(UNITS) | TEXT | TIMESTAMPS


def timestamp(value: str) -> datetime:
    """Accept Android Instant UTC timestamps, preserving subsecond precision on the wire."""
    if (
        _UTC.fullmatch(value)
        and (result := dt_util.parse_datetime(value))
        and result.tzinfo
    ):
        return result
    raise ValueError


def reading(name: str, value: object) -> str:
    # Older phones can send e.g. a nonbreaking space in an SSID label.
    # Normalize display text only, never an identifier used for matching.
    if name in TEXT and type(value) is str and len(value) <= 240 and not value.isascii():
        value = "".join(" " if unicodedata.category(c).startswith("Z") else c for c in value)
    if (
        name in TEXT
        and type(value) is str
        and 1 <= len(value) <= 240
        and value.isprintable()
        and value.strip()
    ):
        return value
    if name in TIMESTAMPS and type(value) is str:
        timestamp(value)
        return value
    if name in INTEGERS and type(value) is int:
        lo, hi, _ = INTEGERS[name]
        if lo <= value <= hi and (name != "phone_screen_rotation" or value % 90 == 0):
            return str(value)
    if name in NUMBERS and type(value) in (float, int):
        lo, hi, _ = NUMBERS[name]
        if lo <= value <= hi:
            return str(float(value)) if value else "0.0"
    raise ValueError
