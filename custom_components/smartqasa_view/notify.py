"""Standard text and a separate, installation-bound Companion adapter."""

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.exceptions import HomeAssistantError

from .companion_notify import CompanionAction, send_notification
from .entity import ViewEntity
from .notification_commands import is_command
from .notification_data import SPECIAL
from .transport import target


async def async_setup_entry(hass, entry, async_add_entities):
    entry.runtime_data.platforms.append(({"notify"}, ViewNotify, async_add_entities))


class ViewNotify(ViewEntity, NotifyEntity):
    _attr_supported_features = NotifyEntityFeature.TITLE
    _attr_name = None

    _companion = None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self._companion = CompanionAction(self)
        self._companion.refresh()

    async def async_will_remove_from_hass(self):
        if self._companion:
            self._companion.remove()
            self._companion = None
        await super().async_will_remove_from_hass()

    def refresh(self, report):
        super().refresh(report)
        if self._companion:
            self._companion.refresh()

    async def async_send_message(self, message: str, title: str | None = None):
        if (
            not self.linked
            or not message.strip()
            or len(message) > 4096
            or (title and len(title) > 256)
        ):
            raise HomeAssistantError("Check the View device and notification length.")
        _, channel = target(
            self.hass, self.entry, self.row_id, self.device_id, "notify"
        )
        event = {"message": message}
        if title:
            event["title"] = title
        if (
            channel.notification_feedback
            and message not in SPECIAL
            and not is_command(message)
        ):
            # Only a structured message elicits Android's posted/blocked result.
            # Reserved command words must always stay literal on the text service.
            send_notification(channel, {**event, "data": {}})
        else:
            channel.send("notify", event)
