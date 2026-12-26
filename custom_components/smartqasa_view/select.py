"""SmartQasa View select controls."""

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import CHANNELS, DELAYS, FREQUENCIES, POWER, SCREENS
from .entity import ViewEntity

OPTIONS = {
    "sensor_update_frequency": list(FREQUENCIES),
    "screen_content": list(SCREENS),
    "saver_minutes": list(DELAYS),
    "view_channel": list(CHANNELS),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    entry.runtime_data.platforms.append((set(OPTIONS), ViewSelect, async_add_entities))


class ViewSelect(ViewEntity, SelectEntity):
    @property
    def entity_category(self) -> EntityCategory | None:
        return None if self.key == "screen_content" else EntityCategory.CONFIG

    @property
    def options(self) -> list[str]:
        # HA only renders a current value included in the options. Modern
        # Portal reports its own saver, but View cannot start it on demand.
        if self.key == "screen_content" and not self.report.legacy_saver:
            if self.available and self.report.values.get(self.key) == "Screensaver":
                return list(SCREENS)
            return list(POWER)
        return OPTIONS[self.key]

    @property
    def current_option(self) -> str | None:
        if self.key == "sensor_update_frequency":
            return self.report.sensor_frequency
        value = self.report.values.get(self.key)
        return value if value in self.options else None

    async def async_select_option(self, option: str) -> None:
        self.request(option)
