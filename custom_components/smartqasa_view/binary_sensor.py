"""Report just the channel that HA can observe, never command permission."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import BINARY
from .entity import LastReading, ViewEntity
from .phone import PHONE_BINARY, configure


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    entry.runtime_data.platforms.append(
        (
            {"diag_" + name for name in BINARY - {"charging", "interactive"}},
            ViewFlag,
            async_add_entities,
        )
    )
    history = {f"diag_{name}" for name in PHONE_BINARY | {"interactive"}}
    entry.runtime_data.platforms.append((history, ReportedFlag, async_add_entities))
    entry.runtime_data.platforms.append(({"diag_charging"}, Charging, async_add_entities))
    entry.runtime_data.platforms.append(({"push_connected"}, PushConnected, async_add_entities))
    entry.runtime_data.platforms.append(
        ({"background_operation_restricted"}, BackgroundRestricted, async_add_entities)
    )


class BackgroundRestricted(ViewEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def available(self):
        return self.report.connection is not None

    @property
    def is_on(self):
        if diagnostics := self.report.connection:
            return diagnostics.background_restricted
        return None


class PushConnected(ViewEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.report.connected


class Charging(LastReading, BinarySensorEntity):
    reading = "charging"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    @property
    def is_on(self):
        return self.reading_value == "on"


class ViewFlag(ViewEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, row, device, key, report):
        super().__init__(entry, row, device, key, report)
        self.reading = key.removeprefix("diag_")
        if self.reading == "view_available":
            self._attr_device_class = BinarySensorDeviceClass.UPDATE

    @property
    def available(self):
        return self.reading in self.report.values

    @property
    def is_on(self):
        return self.report.values.get(self.reading) == "on"


class ReportedFlag(LastReading, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, row, device, key, report):
        super().__init__(entry, row, device, key, report)
        self.reading = key.removeprefix("diag_")
        if self.reading in PHONE_BINARY:
            configure(self, self.reading)

    @property
    def is_on(self):
        return self.reading_value == "on"
