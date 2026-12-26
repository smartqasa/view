"""SmartQasa View button controls."""

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CALL_SERVICE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .capture import (
    COOLDOWN,
    DECLINED,
    DISCONNECTED,
    EXPIRED,
    INVALID,
    authorized,
    request_capture,
)
from .companion_notify import check_permission, send_notification
from .controls import CAPTURE, FINDER, IMAGE, MAINTENANCE
from .entity import ViewEntity
from .image import DashboardImage
from .notification_data import payload
from .transport import target


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    entry.runtime_data.platforms.append(
        (
            MAINTENANCE
            | FINDER
            | {"reboot", "check_update", "request_location", "update_sensors_now"},
            ViewButton,
            async_add_entities,
        )
    )
    entry.runtime_data.platforms.append(({CAPTURE}, CaptureButton, async_add_entities))
    entry.runtime_data.platforms.append(
        ({"test_notification"}, TestNotification, async_add_entities)
    )


@callback
def _button_press(data: dict) -> bool:
    return data.get("domain") == "button" and data.get("service") == "press"


class ViewButton(ViewEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _target = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.key != "check_update":
            self.async_on_remove(
                self.hass.bus.async_listen(
                    EVENT_CALL_SERVICE, self._record_target, _button_press
                )
            )

    @callback
    def _record_target(self, event) -> None:
        # A device/area/all press must not silently pick up a newly exposed
        # reboot, cache clear or alarm. Explicit automation targets still work.
        ids = event.data.get("service_data", {}).get("entity_id")
        if ids == self.entity_id or isinstance(ids, list) and self.entity_id in ids:
            self._target = event.context
        elif self._target is event.context:
            self._target = None

    def _check_target(self) -> None:
        target, self._target = self._target, None
        if self.key != "check_update" and (not target or target is not self._context):
            raise HomeAssistantError("Select the specific View button to press.")

    async def async_press(self) -> None:
        self._check_target()
        self.request()


class TestNotification(ViewButton):
    """Send a fixed notification through the same opt-in transport as normal messages."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_press(self) -> None:
        self._check_target()
        _, channel = target(
            self.hass, self.entry, self.row_id, self.device_id, self.key
        )
        notify = channel.fleet.entities[f"{self.source_id}_notify"]
        await check_permission(self.hass, self._context, notify)
        # Permissions may have changed, or Android reconnected during the lookup.
        _, current = target(
            self.hass, self.entry, self.row_id, self.device_id, self.key
        )
        if current is not channel or not notify.linked or not self.linked:
            raise HomeAssistantError("View notification target changed.")
        event = payload(
            {
                "title": "SmartQasa View",
                "message": "Test notification from Home Assistant",
                "data": {"confirmation": True},
            }
        )
        send_notification(channel, event, key=self.key)
        notify._async_record_notification()


class CaptureButton(ViewEntity, ButtonEntity):
    """Only a direct, single-entity administrator press can request pixels."""

    _direct = None
    _next_press = 0.0
    _busy = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(
                EVENT_CALL_SERVICE, self._record_target, _button_press
            )
        )

    @callback
    def _record_target(self, event) -> None:
        # ButtonEntity.async_press gets no target. Correlate the original
        # service context so area, device, group and "all" presses cannot capture.
        data = event.data.get("service_data", {})
        if (
            event.context.user_id
            and not event.context.parent_id
            and set(data) == {"entity_id"}
            and data["entity_id"] in (self.entity_id, [self.entity_id])
        ):
            self._direct = (event.context, self.hass.loop.time())

    async def async_press(self) -> None:
        context = self._context
        direct, self._direct = self._direct, None
        if (
            not context
            or not direct
            or direct[0] is not context
            or self.hass.loop.time() - direct[1] > 5
        ):
            raise HomeAssistantError(
                "Press Capture screen shot directly as an administrator."
            )
        # Core clears entry.runtime_data on unload, including while we are
        # waiting for the tablet. A stopped fleet ignores refresh requests.
        fleet = self.entry.runtime_data
        user = await self.hass.auth.async_get_user(context.user_id)
        image = fleet.entities.get(f"{self.source_id}_{IMAGE}")
        if not self.linked or not isinstance(image, DashboardImage) or not image.linked:
            raise HomeAssistantError("Enable the last dashboard image for this device.")
        if not user or not authorized(user, self, image):
            raise Unauthorized(context=context)
        if self._busy or self.hass.loop.time() < self._next_press:
            raise HomeAssistantError(
                "Wait at least ten seconds between dashboard requests."
            )
        self._busy = True
        self._next_press = self.hass.loop.time() + COOLDOWN
        self._attr_extra_state_attributes = {"capture_status": "Waiting for View"}
        self.async_write_ha_state()
        status = "Cancelled"
        try:
            await request_capture(self, image, user)
            status = "Received"
        except HomeAssistantError as err:
            # Avoid copying arbitrary exception text or data into recorder history.
            status = (
                str(err)
                if str(err) in (DECLINED, DISCONNECTED, EXPIRED, INVALID)
                else "Failed"
            )
            fleet.schedule()
            raise
        finally:
            self._busy = False
            self._attr_extra_state_attributes = {"capture_status": status}
            if self._listening:
                self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        for pending in list(self.entry.runtime_data.captures.values()):
            if pending.button is self:
                pending.cancel()
        await super().async_will_remove_from_hass()
