"""Validate complete, bounded v1 snapshots. No restored state grants control."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import uuid4

from homeassistant.util import dt as dt_util

from .controls import (
    BINARY,
    CHANNELS,
    DELAYS,
    DEVICE_OWNER,
    DIAGNOSTICS,
    FREQUENCIES,
    KIOSK_MODE,
    KIOSK_STATE,
    PROTECTION,
    SCREENS,
    SENSOR_HISTORY,
    SENSOR_TRIGGERS,
    VOLUMES,
    is_app_version,
)
from .phone import PHONE_READINGS
from .phone import reading as phone_reading

STATUS_AGE = timedelta(minutes=7)
LOCATION_AGE = timedelta(hours=24)
BATTERY = {"battery_level", "charging"}
PHONE_CORE = {"display_mode", "last_check_in", "view_installed", "interactive"}
RESTORE_FIELDS = {
    "battery_restore": BATTERY,
    "phone_restore": PHONE_CORE | PHONE_READINGS,
    "sensor_restore": SENSOR_HISTORY,
}


def text(value, limit=80):
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= limit
        or not value.strip()
        or not value.isprintable()
    ):
        raise ValueError
    return value.strip()


def stamp(value, age, previous):
    moment = dt_util.parse_datetime(text(value, 40))
    if not moment or not moment.tzinfo:
        raise ValueError
    now = dt_util.utcnow()
    if not now - age <= moment <= now + timedelta(seconds=30) or (
        previous and moment <= previous
    ):
        raise ValueError
    return moment


def reading(name, value):
    if name in BINARY:
        if type(value) is not bool:
            raise ValueError
        return "on" if value else "off"
    if name in VOLUMES or name in ("battery_level", "brightness", "saver_minutes"):
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError
        if name == "saver_minutes" and str(value) not in DELAYS:
            raise ValueError
        return str(value)
    if name not in DIAGNOSTICS:
        raise ValueError
    value = text(value, 120)
    if name == "screen_content" and value not in SCREENS:
        raise ValueError
    if name == "view_channel" and value not in CHANNELS:
        raise ValueError
    return value


@dataclass(slots=True, repr=False)
class SensorUpdate:
    """The app's policy and, optionally, fresh non-administrative measurements."""

    frequency: str
    enabled: bool
    remote: bool
    background: bool
    trigger: str | None
    sampled: datetime | None = None
    readings: dict[str, str | None] = field(default_factory=dict)
    retain: set[str] | None = None

    @classmethod
    def parse(cls, value, status, data, previous):
        if (
            not isinstance(value, dict)
            or value.keys()
            - {
                "frequency",
                "enabled",
                "remote",
                "background",
                "trigger",
                "sample",
                "retain_phone_sensors",
            }
            or value.get("frequency") not in FREQUENCIES.values()
            or type(value.get("enabled")) is not bool
            or type(value.get("remote")) is not bool
            or type(value.get("background", False)) is not bool
            or value.get("background")
            and not value["remote"]
            or "trigger" in value
            and value["trigger"] not in SENSOR_TRIGGERS
        ):
            raise ValueError
        state = cls(
            next(
                name
                for name, token in FREQUENCIES.items()
                if token == value["frequency"]
            ),
            value["enabled"],
            value["remote"],
            value.get("background", False),
            value.get("trigger"),
        )
        if "sample" not in value:
            if (
                "retain_phone_sensors" in value
                or status is not None
                and not state.enabled
                or status is None
                and state.trigger is not None
                or isinstance(status, dict)
                and "phone_sensors" in status
                and not state.trigger
            ):
                raise ValueError
            return state

        sample = value["sample"]
        if (
            not state.enabled
            or not state.background
            or not state.trigger
            or status is not None
            or not isinstance(sample, dict)
            or sample.keys()
            - BATTERY
            - {"last_check_in", "interactive", "phone_sensors"}
        ):
            raise ValueError
        state.sampled = stamp(sample.get("last_check_in"), STATUS_AGE, previous)
        allowed = (
            set(data.get("phone_sensors", ())) if data.get("phone_personal") else set()
        )
        if "retain_phone_sensors" in value:
            keep = value["retain_phone_sensors"]
            if (
                not isinstance(keep, list)
                or len(keep) > len(PHONE_READINGS)
                or any(
                    type(key) is not str or key not in PHONE_READINGS for key in keep
                )
                or len(keep) != len(set(keep))
            ):
                raise ValueError
            allowed.intersection_update(keep)
            state.retain = allowed
        extra = sample.get("phone_sensors", {})
        if (
            not isinstance(extra, dict)
            or not extra.keys() <= allowed
            or "phone_geocoded_location" in extra
        ):
            raise ValueError
        state.readings = {
            key: reading(key, sample[key])
            for key in sample.keys() & (BATTERY | {"interactive"})
        }
        state.readings.update(
            {
                key: phone_reading(key, raw) if raw is not None else None
                for key, raw in extra.items()
            }
        )
        if not any(v is not None for v in state.readings.values()):
            raise ValueError
        state.readings["last_check_in"] = state.sampled.isoformat()
        return state

    def history(self, when):
        return {
            "last_sensor_update": when.isoformat(),
            "last_update_trigger": self.trigger,
        }


@dataclass(slots=True, repr=False)
class Batch:
    values: dict[str, str] = field(default_factory=dict)
    last: datetime | None = None
    position: tuple[float, float, float] | None = None
    fix: datetime | None = None
    zone_ids: tuple[str, ...] | None = None
    location_source: str | None = None
    address: str | None = None
    fix_accuracy: float | None = None
    location_epoch: int = 0
    version_source: int = 0
    # Separate from live status. These readings can never authorize a command.
    retained: dict[str, str] = field(default_factory=dict)
    sampled_at: dict[str, datetime] = field(default_factory=dict)
    sample_floor: datetime | None = None
    sample_order: int = 0
    reading_source: int = 0
    changed_at: dict[str, datetime] = field(default_factory=dict)

    @classmethod
    def from_registration(cls, data):
        """Restore only the replay boundary here. HA restores individual readings separately."""
        last = None
        for field_name in ("version_replay_floor", "withdrawal_replay_floor"):
            if not data.get(field_name):
                continue
            try:
                last = stamp(data[field_name], STATUS_AGE, last)
            except (ValueError, OverflowError):
                pass  # Older than the live report window or invalid.
        return cls(last=last)

    def reading_times(self, every_report):
        return dict(self.sampled_at if every_report else self.changed_at)

    @property
    def replay_floor(self):
        if self.sample_floor and (not self.last or self.sample_floor > self.last):
            return self.sample_floor
        return self.last

    def update_readings(self, data, readings, *, partial=False, sampled=None):
        """Preserve unsampled readings and their own timestamps on a partial batch."""
        when = sampled or self.last
        if sampled:
            self.sample_floor = sampled
        for key, value in readings.items():
            if value is not None:
                if self.retained.get(key) != value:
                    self.changed_at[key] = when
                self.sampled_at[key] = when
                self.retained[key] = value
        discard = {key for key, value in readings.items() if value is None}
        if not partial:
            discard |= self.retained.keys() - readings.keys()
        for key in discard:
            self.retained.pop(key, None)
            self.changed_at.pop(key, None)
            self.sampled_at.pop(key, None)
        # Persist only opaque per-reading keys, never the values in the config entry.
        removed = False
        for field_name, allowed in RESTORE_FIELDS.items():
            keys = data.pop(field_name, {})
            present = allowed & self.retained.keys()
            if partial:
                present |= keys.keys() - discard
            if present:
                data[field_name] = {
                    key: keys.get(key) or uuid4().hex for key in present
                }
            removed |= bool(keys.keys() - present)
        if readings:
            data.pop("withdrawal_replay_floor", None)
        if (
            removed
            and self.replay_floor
            and dt_util.utcnow() - self.replay_floor <= STATUS_AGE
        ):
            # Do not accept the just-withdrawn report again after a quick reload.
            data["withdrawal_replay_floor"] = dt_util.as_utc(
                self.replay_floor
            ).isoformat()

    def restrict_readings(self, data, allowed):
        """A background handoff can withdraw readings, never sample or refresh them."""
        keys = data.get("phone_restore", {})
        if not keys:
            return
        for key in keys.keys() - allowed:
            self.retained.pop(key, None)
            self.changed_at.pop(key, None)
            self.sampled_at.pop(key, None)
        if kept := {key: token for key, token in keys.items() if key in allowed}:
            data["phone_restore"] = kept
        else:
            data.pop("phone_restore", None)

    def record_version(self, data, source, version):
        """Only a validated open or complete accepted status can change device metadata."""
        if source < self.version_source or not is_app_version(version):
            return
        self.version_source = source
        if version == data["app_version"]:
            return
        data["app_version"] = version
        # This key distinguishes a confirmed change from a 0.3.2 enrollment.
        # Only a still-replayable status needs a timestamp. Never date an open.
        data["version_replay_floor"] = (
            dt_util.as_utc(self.last).isoformat()
            if self.last and dt_util.utcnow() - self.last <= STATUS_AGE
            else None
        )
        if self.values.get("view_installed") != version:
            # Never publish an open field as a diagnostic, or retain a superseded reading.
            self.values.pop("view_installed", None)
        if self.retained.get("view_installed") != version:
            self.restrict_readings(
                data, (PHONE_CORE | PHONE_READINGS) - {"view_installed"}
            )

    def accept(self, msg):
        if "status" not in msg and "location" not in msg:
            raise ValueError
        status, location = msg.get("status"), msg.get("location")
        if status is not None:
            if (
                not isinstance(status, dict)
                or len(status) > len(DIAGNOSTICS)
                or status.get("display_mode") not in ("Phone", "Kiosk")
            ):
                raise ValueError
            last = stamp(status.get("last_check_in"), STATUS_AGE, self.replay_floor)
            values = {key: reading(key, value) for key, value in status.items()}
            if KIOSK_MODE in values or DEVICE_OWNER in values:
                # A partial update cannot change the meaning of the existing switch.
                if not KIOSK_STATE <= values.keys() or values["display_mode"] != "Kiosk":
                    raise ValueError
                if values[PROTECTION] == "on" and values[DEVICE_OWNER] != "on":
                    raise ValueError
                if values[DEVICE_OWNER] == "on" and values[KIOSK_MODE] != values[PROTECTION]:
                    raise ValueError
        if location is not None:
            if not isinstance(location, dict):
                raise ValueError
            expected = {"timestamp", "accuracy"}
            expected |= {"zones"} if "zones" in location else {"latitude", "longitude"}
            if set(location) - {"source", "address"} != expected:
                raise ValueError
            fix = stamp(location["timestamp"], LOCATION_AGE, self.fix)
            accuracy = location["accuracy"]
            if type(accuracy) not in (float, int) or not 0 <= accuracy <= 100000:
                raise ValueError
            coords = None
            if "zones" not in location:
                lat, lon = location["latitude"], location["longitude"]
                if any(type(n) not in (float, int) for n in (lat, lon)):
                    raise ValueError
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError
                coords = (lat, lon, accuracy)
        # Validate both first. Withdrawing one permission never publishes the other field.
        if "status" in msg:
            self.values = {}
            if status is not None:
                self.last, self.values = last, values
        if "location" in msg:
            self.clear_location()
            if location is not None:
                self.fix, self.position = fix, coords
                self.fix_accuracy = accuracy
                self.zone_ids = (
                    tuple(location["zones"]) if "zones" in location else None
                )
                self.location_source = location.get("source")
                self.address = location.get("address")

    def clear_location(self):
        self.position = self.zone_ids = self.location_source = self.fix_accuracy = (
            self.address
        ) = None

    def current(self):
        now = dt_util.utcnow()
        if self.fix and now - self.fix > LOCATION_AGE:
            self.clear_location()
        if self.last and now - self.last > STATUS_AGE and self.values:
            return {"last_check_in": self.values["last_check_in"]}
        return self.values
