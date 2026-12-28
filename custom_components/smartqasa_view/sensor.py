"""Native View diagnostics from a single current report."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfLength
from homeassistant.util import dt as dt_util

from .controls import (
    BINARY,
    CONNECTION_ERRORS,
    CONNECTION_METHODS,
    CONNECTION_SENSORS,
    DIAGNOSTICS,
    RECOGNITION,
    SENSOR_HISTORY,
    SENSOR_TRIGGERS,
    VOLUMES,
)
from .entity import LastReading, ViewEntity
from .phone import PHONE_SENSORS, configure, native_value
from .recognition import LastRecognizedPerson
from .telemetry import PHONE_CORE
from .tracking import READINGS

# Home Assistant reserves "unavailable" for the entity's own availability.
_ERROR_STATES = {
    code: "service_unavailable" if code == "unavailable" else code
    for code in CONNECTION_ERRORS
}


async def async_setup_entry(hass, entry, async_add_entities):
    entry.runtime_data.platforms.append(
        ({RECOGNITION}, LastRecognizedPerson, async_add_entities)
    )
    entry.runtime_data.platforms.append((READINGS, TrackingSensor, async_add_entities))
    entry.runtime_data.platforms.append(
        (CONNECTION_SENSORS, ConnectionSensor, async_add_entities)
    )
    entry.runtime_data.platforms.append(
        (
            {
                "diag_" + name
                for name in DIAGNOSTICS - BINARY - PHONE_CORE - {"battery_level"}
            },
            ViewSensor,
            async_add_entities,
        )
    )
    entry.runtime_data.platforms.append(
        ({"diag_battery_level"}, BatteryLevel, async_add_entities)
    )
    history = {f"diag_{name}" for name in (PHONE_CORE - BINARY) | PHONE_SENSORS}
    entry.runtime_data.platforms.append(
        (history | SENSOR_HISTORY, ReportedSensor, async_add_entities)
    )


class ConnectionSensor(ViewEntity, SensorEntity):
    """Live, subscription-bound diagnostics. No estimate without actual attempts."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, row, device, key, report):
        super().__init__(entry, row, device, key, report)
        if key == "last_successful_notification":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif key == "connection_reliability":
            self._attr_native_unit_of_measurement = PERCENTAGE
        else:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(
                CONNECTION_METHODS if key == "connection_method" else _ERROR_STATES.values()
            )

    @property
    def available(self):
        return self.native_value is not None

    @property
    def native_value(self):
        if not (diagnostics := self.report.connection):
            return None
        if self.key == "connection_method":
            return diagnostics.method
        if self.key == "last_connection_error":
            return _ERROR_STATES[diagnostics.last_error]
        if self.key == "last_successful_notification":
            return self.report.last_notification
        if not diagnostics.attempts:
            return None
        return round(diagnostics.successes * 100 / diagnostics.attempts, 1)

    @property
    def extra_state_attributes(self):
        if self.key == "connection_reliability" and (
            diagnostics := self.report.connection
        ):
            return {
                "attempts": diagnostics.attempts,
                "successes": diagnostics.successes,
            }
        return None


class BatteryLevel(LastReading, SensorEntity):
    reading = "battery_level"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self):
        value = self.reading_value
        return int(value) if value is not None else None


class ViewSensor(ViewEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, row, device, key, report):
        super().__init__(entry, row, device, key, report)
        self.reading = key.removeprefix("diag_")
        if self.reading in PHONE_SENSORS:
            configure(self, self.reading)
        if self.reading in ("last_check_in", "last_sensor_update"):
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        if self.reading == "last_update_trigger":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(SENSOR_TRIGGERS)
        if self.reading in VOLUMES or self.reading == "brightness":
            self._attr_native_unit_of_measurement = PERCENTAGE

    @property
    def available(self):
        return self.reading in self.report.values

    @property
    def reading_value(self):
        return self.report.values.get(self.reading)

    @property
    def native_value(self):
        value = self.reading_value
        if value is None:
            return None
        if self.reading in PHONE_SENSORS:
            return native_value(self.reading, value)
        if self.reading in ("last_check_in", "last_sensor_update"):
            return dt_util.parse_datetime(value)
        return int(value) if self.native_unit_of_measurement else value


class ReportedSensor(LastReading, ViewSensor):
    """Display the last shared phone reading with its original sampling time."""


class TrackingSensor(ViewEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, row, device, key, report):
        super().__init__(entry, row, device, key, report)
        if key == "last_location_update":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif key == "location_accuracy":
            self._attr_native_unit_of_measurement = UnitOfLength.METERS

    @property
    def available(self):
        return self.native_value is not None

    @property
    def native_value(self):
        values = self.report.tracking_state
        if self.key == "high_accuracy_reason":
            return (
                (", ".join(values["reasons"]) or "Off") if "reasons" in values else None
            )
        return values.get(self.key)
