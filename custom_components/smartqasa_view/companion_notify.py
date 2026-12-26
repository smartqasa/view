"""Isolate Companion's per-device notify actions from HA's text-only notify entities."""

from dataclasses import dataclass

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.notify import NOTIFY_SERVICE_SCHEMA
from homeassistant.core import Context
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers.service import async_set_service_schema
from homeassistant.util import slugify

from .notification_commands import command_payload, is_command
from .notification_data import ADVANCED, SPECIAL, STOP_TTS, payload
from .transport import target

FIELDS = {
    "message": {"required": True, "selector": {"text": {"multiline": True}}},
    "title": {"selector": {"text": {}}},
    "data": {
        "selector": {"object": {}},
        "description": "Companion notification options",
    },
}


def _authorize(user, context, entity):
    if context.user_id and not (
        user
        and user.is_active
        and user.permissions.check_entity(entity.entity_id, POLICY_CONTROL)
    ):
        raise Unauthorized(
            context=context,
            entity_id=entity.entity_id,
            permission=POLICY_CONTROL,
        )


async def check_permission(hass, context, entity):
    """Button access cannot substitute for notification entity control."""
    if context.user_id:
        user = await hass.auth.async_get_user(context.user_id)
        _authorize(user, context, entity)
        return user
    return None


@dataclass(frozen=True, slots=True)
class CommandAccess:
    """Retain only authorization requirements until Android confirms receipt."""

    context: Context
    controls: tuple[str, ...]

    def check(self, channel, user):
        if not channel.notification_commands:
            raise HomeAssistantError(
                "Update View and reconnect to use notification commands."
            )
        if (
            not self.controls
            and self.context.user_id
            and not (user and user.is_active and user.is_admin)
        ):
            raise Unauthorized(context=self.context)
        fleet = channel.fleet
        for key in ("notify", *self.controls):
            _, current = target(
                fleet.hass, fleet.entry, channel.row_id, channel.device_id, key
            )
            if current is not channel:
                raise HomeAssistantError("This View device is not connected.")
            entity = fleet.entities[f"{channel.install_id}_{key}"]
            _authorize(user, self.context, entity)


def send_notification(channel, event, *, key="notify", access=None):
    """Record a bounded receipt for structured messages, including diagnostic tests."""
    if not channel.notifications_v2 and (
        event["message"] == STOP_TTS or event["data"].keys() & ADVANCED
    ):
        raise HomeAssistantError(
            "Update View and reconnect to use these notification options."
        )
    receipt = channel.send(key, event, access=access)
    channel.fleet.notifications.add(channel, receipt, event)


class CompanionAction:
    """A fixed recipient. Never register a broadcast action or overwrite another integration."""

    def __init__(self, entity):
        self.entity = entity
        self.label = None
        self.name = None
        self.service = None

    def remove(self):
        services = self.entity.hass.services
        if (
            self.service is not None
            and services.async_services_for_domain("notify").get(self.name)
            is self.service
        ):
            services.async_remove("notify", self.name)
        self.service = None

    def refresh(self):
        entity = self.entity
        fleet = entity.entry.runtime_data
        row = entity.entry.subentries.get(entity.row_id)
        device = fleet.device(row)
        if not device or device.disabled or device.id != entity.device_id:
            self.remove()
            return
        label = device.name_by_user or device.name or row.data["name"]
        if self.service and self.label == label:
            return
        self.remove()
        self.label = label
        # Keep two identically named tablets distinct. The registry assigns
        # stable object IDs to duplicate original names across HA restarts.
        base = (
            slugify(label)
            if device.name_by_user
            else entity.entity_id.partition(".")[2]
        )
        name = f"view_{base or device.id}"
        services = entity.hass.services
        if services.has_service("notify", name):
            name += "_" + device.id[-8:]
            if services.has_service("notify", name):
                return
        self.name = name
        services.async_register(
            "notify", name, self._send, schema=NOTIFY_SERVICE_SCHEMA
        )
        self.service = services.async_services_for_domain("notify")[name]
        async_set_service_schema(
            entity.hass,
            "notify",
            name,
            {
                "name": f"Send a notification to {label} via View",
                "description": "Send a Companion-style notification to this registered View device.",
                "fields": FIELDS,
            },
        )

    async def _send(self, call):
        entity = self.entity
        if "target" in call.data:
            raise ServiceValidationError(
                "This View action already identifies one device."
            )
        user = await check_permission(call.hass, call.context, entity)
        if (
            not self.service
            or not entity.linked
            or call.service != self.name
            or call.hass.services.async_services_for_domain("notify").get(self.name)
            is not self.service
        ):
            raise HomeAssistantError(
                "View notification target is no longer registered."
            )
        _, channel = target(
            call.hass, entity.entry, entity.row_id, entity.device_id, "notify"
        )
        if not channel.notifications:
            raise HomeAssistantError(
                "Update View and reconnect to use Companion notifications."
            )
        if is_command(call.data["message"]):
            event, controls = command_payload(call.data)
            access = CommandAccess(call.context, controls)
            access.check(channel, user)
            event["device_command"] = True
            send_notification(channel, event, access=access)
            entity._async_record_notification()
            return
        event = payload(call.data)
        if event["message"] == STOP_TTS:
            # An older home can send the command name as ordinary diagnostic text.
            event["stop_speech"] = True
        elif channel.notifications_v2 and event["message"] not in SPECIAL:
            # Plain notify.send_message also uses structured delivery for diagnostics.
            # Only an explicit Companion request opts into formatting and dismissals.
            event["formatted"] = True
        send_notification(channel, event)
        entity._async_record_notification()
