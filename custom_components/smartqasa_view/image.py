"""The last validated dashboard still. No reads trigger a capture."""

from datetime import datetime

from aiohttp import web
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components.http import KEY_HASS_USER, current_request
from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import CAPTURE, IMAGE, Report
from .entity import ViewEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    entry.runtime_data.platforms.append(({IMAGE}, DashboardImage, async_add_entities))


class DashboardImage(ViewEntity, ImageEntity):
    """Hold a single frame in RAM, separately from all HA state attributes."""

    _jpeg: bytes | None = None
    _registration: tuple[str, str] | None = None

    def __init__(self, entry, row, device, key, report):
        ImageEntity.__init__(self, entry.runtime_data.hass)
        super().__init__(entry, row, device, key, report)

    @property
    def available(self) -> bool:
        return self._jpeg is not None

    @callback
    def _replace(self, data: bytes | None, when: datetime | None) -> None:
        self._jpeg = data
        self._attr_image_last_updated = when
        # A URL for an old frame must never become a URL for a newer one.
        self.access_tokens.clear()
        self.async_update_token()

    @callback
    def publish(self, source: ConfigSubentry, data: bytes, when: datetime) -> None:
        self._registration = (source.unique_id, source.data["owner"])
        self._replace(data, when)
        self.entry.runtime_data.sync_visibility(self)
        self.async_write_ha_state()

    def _permitted(self, report: Report | None = None) -> bool:
        if not self.linked or self.entry.state is not ConfigEntryState.LOADED:
            return False
        fleet = self.entry.runtime_data
        row = self.entry.subentries[self.row_id]
        device = fleet.device(row)
        button = fleet.entities.get(f"{self.source_id}_{CAPTURE}")
        if (
            not button
            or not button.linked
            or not device
            or device.disabled
            or device.id != self.device_id
            or self._registration != (row.unique_id, row.data["owner"])
        ):
            return False
        if report is None:
            report = fleet.report(row)
        return IMAGE in report.controls and report.capture_permitted

    @callback
    def clear(self) -> None:
        """Revoke the current image and URL even during a rapid mode change."""
        if self._jpeg is not None:
            self._registration = None
            self._replace(None, None)
            if self._listening:
                self.async_write_ha_state()

    @callback
    def refresh(self, report: Report) -> None:
        if self._jpeg is not None and not self._permitted(report):
            self.clear()
        super().refresh(report)

    async def async_image(self) -> bytes | None:
        # Core validates the native image token for <img> requests. Recheck
        # entity read permissions on authenticated requests to its proxy too.
        request = current_request.get()
        if (
            request is not None
            and (user := request.get(KEY_HASS_USER)) is not None
            and (
                not user.is_active or not user.permissions.check_entity(self.entity_id, POLICY_READ)
            )
        ):
            raise web.HTTPForbidden()
        return self._jpeg if self._jpeg and self._permitted() else None

    async def async_will_remove_from_hass(self) -> None:
        self._registration = None
        self._replace(None, None)
        for pending in list(self.entry.runtime_data.captures.values()):
            if pending.image is self:
                pending.cancel()
        await super().async_will_remove_from_hass()
