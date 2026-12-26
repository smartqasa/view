"""SmartQasa View update controls."""

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ViewEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    entry.runtime_data.platforms.append(({"update_view"}, ViewUpdate, async_add_entities))


class ViewUpdate(ViewEntity, UpdateEntity):
    _attr_supported_features = UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS
    _attr_title = "SmartQasa View"

    @property
    def installed_version(self) -> str | None:
        return self.report.version("view_installed")

    @property
    def latest_version(self) -> str | None:
        return self.report.version("view_latest")

    @property
    def has_update(self) -> bool:
        # Android compares increasing build codes across both release channels.
        return self.report.has_update

    @property
    def auto_update(self) -> bool:
        return self.report.values.get("view_overnight") == "on"

    @property
    def in_progress(self) -> bool:
        return self.report.installing

    @property
    def release_summary(self) -> str | None:
        if not self.report.has_update:
            return None
        return (
            f"View will check the {self.report.values.get('view_channel')} channel again "
            "and request the latest release. Verify the installed version and last "
            "check-in after the tablet reconnects. Skip only hides this release in Home Assistant."
        )

    async def async_install(self, version: str | None, backup: bool, **kwargs) -> None:
        if version is not None or backup:
            raise HomeAssistantError(
                "View only installs the latest release on its selected channel."
            )
        self.request()
