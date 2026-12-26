"""A local, time-limited camera popup for explicitly selected View tablets."""

import logging
from dataclasses import dataclass
from secrets import token_hex
from time import time

import probatio as p
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .controls import DOMAIN
from .transport import target

_LOGGER = logging.getLogger(__name__)
SCREEN = "screen_content"
SCHEMA = p.Schema(
    {
        p.Required("device_id"): p.All(
            cv.ensure_list, p.Length(min=1), [cv.fake_uuid4_hex]
        ),
        p.Required("camera"): p.All(cv.strict_entity_id, cv.entity_domain("camera")),
        p.Optional("lock"): p.All(cv.strict_entity_id, cv.entity_domain("lock")),
        p.Optional("duration", default=30): p.All(int, p.Range(min=5, max=300)),
        p.Optional("wake", default=True): bool,
        p.Optional("fullscreen", default=False): bool,
    }
)


def register(hass: HomeAssistant) -> None:
    hass.services.async_register(DOMAIN, "show_camera", show_camera, schema=SCHEMA)


def _unavailable():
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key="tablet_unavailable"
    )


@dataclass(frozen=True, slots=True)
class CameraAccess:
    """Recheck the same caller, recipient and entities at delivery confirmation."""

    context: Context
    camera: str
    lock: str | None
    # Session.send already binds the delivery to the screen_content control.
    controls = ()

    def _require(self, actor, entity_id, permission):
        if (
            not actor
            or not actor.is_active
            or not actor.permissions.check_entity(entity_id, permission)
        ):
            raise Unauthorized(
                context=self.context, entity_id=entity_id, permission=permission
            )

    def _check_entities(self, actor):
        self._require(actor, self.camera, POLICY_READ)
        if self.lock:
            self._require(actor, self.lock, POLICY_READ)
            self._require(actor, self.lock, POLICY_CONTROL)

    def check(self, channel, user):
        if not channel.camera_popup or channel.phone_mode:
            raise _unavailable()
        fleet = channel.fleet
        screen = fleet.entities.get(f"{channel.install_id}_{SCREEN}")
        if not screen or not screen.linked:
            raise _unavailable()
        # Automations may run without an initiating user. The tablet always
        # needs its own authorization, even for a trusted automation.
        if self.context.user_id is not None:
            self._require(user, screen.entity_id, POLICY_CONTROL)
            self._check_entities(user)
        self._check_entities(channel.connection.user)
        for entity_id in (self.camera, self.lock):
            if entity_id is None:
                continue
            state = fleet.hass.states.get(entity_id)
            item = er.async_get(fleet.hass).async_get(entity_id)
            if (
                not state
                or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
                or (item and item.disabled)
            ):
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="camera_unavailable"
                )


async def show_camera(call: ServiceCall) -> None:
    """Dispatch once per live tablet. Never queue for a later connection."""
    hass = call.hass
    user_id = call.context.user_id
    user = await hass.auth.async_get_user(user_id) if user_id else None
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, DOMAIN)
    if not entry or entry.state is not ConfigEntryState.LOADED:
        raise _unavailable()
    access = CameraAccess(call.context, call.data["camera"], call.data.get("lock"))
    devices = dr.async_get(hass)
    fields = dict(call.data)
    recipients = dict.fromkeys(fields.pop("device_id"))
    errors = []
    for device_id in recipients:
        try:
            device = devices.async_get(
                device_id, include_child_devices=False, include_composite_devices=False
            )
            if not device or device.config_entry_id != entry.entry_id:
                raise _unavailable()
            _, channel = target(
                hass, entry, device.config_subentry_id, device_id, SCREEN
            )
            access.check(channel, user)
            channel.send(
                SCREEN,
                {
                    "message": "view_camera",
                    "data": {
                        **fields,
                        "request_id": token_hex(16),
                        "issued_at": int(time()),
                    },
                },
                access=access,
            )
        except HomeAssistantError as err:
            errors.append(err)
    if len(errors) == len(recipients):
        raise errors[0]
    if errors:
        _LOGGER.warning(
            "Skipped %d of %d View tablets for Show camera. Check connections and permissions.",
            len(errors),
            len(recipients),
        )
