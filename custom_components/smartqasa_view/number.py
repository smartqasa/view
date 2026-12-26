"""SmartQasa View number controls."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import ADJUSTABLE_VOLUMES
from .entity import ViewEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    entry.runtime_data.platforms.append(
        ({"tracking_duration"}, Duration, async_add_entities)
    )
    entry.runtime_data.platforms.append(
        (ADJUSTABLE_VOLUMES | {"brightness"}, ViewNumber, async_add_entities)
    )


class ViewNumber(ViewEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> int | None:
        return int(self.report.values[self.key]) if self.available else None

    async def async_set_native_value(self, value: float) -> None:
        self.request(value)


class Duration(ViewNumber):
    _attr_native_min_value = 5
    _attr_native_max_value = 360
    _attr_native_step = 5
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self):
        return self.report.tracking_state.get("minutes") if self.available else None
