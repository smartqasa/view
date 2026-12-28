"""SmartQasa View switch controls."""

import asyncio

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CALL_SERVICE, STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import FACE_CONTROL, FACE_SWITCH, KIOSK_STATE, PROTECTION, payload
from .entity import ViewEntity
from .transport import target

PROTECTION_TIMEOUT = 20
FACE_TIMEOUT = 15
SCHEDULE_TIMEOUT = 8


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    entry.runtime_data.platforms.append(
        ({"live_tracking"}, LiveTracking, async_add_entities)
    )
    entry.runtime_data.platforms.append(
        ({"keep_awake", "browser_recovery"}, ViewSwitch, async_add_entities)
    )
    entry.runtime_data.platforms.append(
        ({"view_overnight"}, AutomaticUpdatesSwitch, async_add_entities)
    )
    entry.runtime_data.platforms.append(
        ({PROTECTION}, KioskModeSwitch, async_add_entities)
    )
    entry.runtime_data.platforms.append(
        ({FACE_SWITCH}, FaceRecognitionSwitch, async_add_entities)
    )


class ViewSwitch(ViewEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool | None:
        return self.report.values.get(self.key) == STATE_ON if self.available else None

    async def async_turn_on(self, **kwargs) -> None:
        self.request(True)

    async def async_turn_off(self, **kwargs) -> None:
        self.request(False)


class FaceRecognitionSwitch(ViewSwitch):
    """Report the actual tablet setting and request changes through private storage."""

    _attr_entity_category = None

    @property
    def is_on(self):
        return self.report.face_state == STATE_ON if self.available else None

    async def async_turn_on(self, **kwargs):
        await self._set(True)

    async def async_turn_off(self, **kwargs):
        await self._set(False)

    async def _set(self, enabled):
        if not self.linked:
            raise HomeAssistantError("This View tablet is no longer registered.")
        row, channel = target(self.hass, self.entry, self.row_id, self.device_id, self.key)
        if channel.face_change:
            raise HomeAssistantError("Wait for this tablet to confirm Face recognition.")
        fleet = channel.fleet
        desired = STATE_ON if enabled else "off"
        current = fleet.report(row).face_state
        if current == desired and (self.source_id in fleet.faces.data["enabled"]) == enabled:
            return
        done = self.hass.loop.create_future()
        channel.face_change = (desired, done)
        try:
            await fleet.faces.set_enabled(self.source_id, enabled)
            if channel.valid() and self.linked and current != desired:
                # Send only a wake-up hint. The tablet reads the actual choice
                # through its private face connection and reports back.
                channel.connection.send_event(channel.subscription, {"kind": FACE_CONTROL})
                async with asyncio.timeout(FACE_TIMEOUT):
                    await done
            self.refresh(fleet.report(row))
            if self.linked and channel.valid() and self.is_on is enabled:
                return
        except TimeoutError:
            pass
        finally:
            channel.face_change = None
        raise HomeAssistantError(
            "Home Assistant saved the setting, but View hasn't confirmed it. "
            "Check the tablet connection, motion wake and camera permission."
        )


class LiveTracking(ViewSwitch):
    @property
    def is_on(self):
        return self.report.tracking_state.get("live") if self.available else None


class AutomaticUpdatesSwitch(ViewSwitch):
    """Wait for the actual schedule, not just a WebSocket delivery receipt."""

    async def async_turn_on(self, **kwargs):
        await self._set_schedule(True)

    async def async_turn_off(self, **kwargs):
        await self._set_schedule(False)

    async def _set_schedule(self, desired):
        if not self.linked:
            raise HomeAssistantError(
                "The View control is no longer linked to this registration."
            )
        row, channel = target(
            self.hass, self.entry, self.row_id, self.device_id, self.key
        )
        if channel.schedule_change:
            raise HomeAssistantError("Wait for View to confirm Automatic updates.")
        current = channel.fleet.report(row).values[self.key] == STATE_ON
        if current == desired:
            return
        change = ScheduleChange(self, channel, desired)
        if not await change.run():
            raise HomeAssistantError(
                "View did not confirm Automatic updates. Check Remote updates and reopen the dashboard."
            )


class ScheduleChange:
    """Accept only a fresh matching status after this command was delivered."""

    def __init__(self, switch, channel, desired):
        self.switch = switch
        self.channel = channel
        self.desired = desired
        self.confirmed = False
        self.done = switch.hass.loop.create_future()

    async def run(self):
        key = self.switch.key
        self.receipt = self.channel.send(key, payload(key, self.desired))
        self.channel.schedule_change = self
        try:
            async with asyncio.timeout(SCHEDULE_TIMEOUT):
                return await self.done
        except TimeoutError:
            return False
        finally:
            self.finish(False)

    def observe(self, report, new_status):
        key = self.switch.key
        if not self.switch.linked or not report.allows(key):
            self.finish(False)
        elif (
            new_status
            and self.confirmed
            and (report.values[key] == STATE_ON) == self.desired
        ):
            # Core writes switch state when the service returns. Update from the
            # signed report first so that it cannot write the previous value.
            self.switch.refresh(report)
            self.finish(True)

    def finish(self, success):
        if self.channel.schedule_change is self:
            self.channel.schedule_change = None
            if pending := self.channel.pending.pop(self.receipt, None):
                pending[1].cancel()
        if not self.done.done():
            self.done.set_result(success)


class KioskModeSwitch(ViewSwitch):
    """Control protection on a fixed Kiosk installation. Never change its configuration."""

    _attr_entity_category = None
    _direct = None

    @property
    def is_on(self) -> bool | None:
        return self.report.kiosk_mode == STATE_ON if self.available else None

    @property
    def available(self):
        # A fresh reading remains meaningful when View temporarily loses
        # focus or withdraws write access. target() always rechecks authority.
        report = self.report
        return (
            self._registered
            and report.connected
            and report.admin_ready
            and report.kiosk
            and KIOSK_STATE <= report.values.keys()
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        # Observe the original call before Core expands areas, groups or scripts
        # into per-domain calls with the same context.
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._record_target)
        )

    @callback
    def _record_target(self, event):
        context = event.context
        if (
            context.origin_event is not event
            or not context.user_id
            or context.parent_id
            or event.data.get("domain") not in ("switch", "homeassistant")
            or event.data.get("service") not in ("turn_on", "turn_off", "toggle")
        ):
            return
        data = event.data.get("service_data", {})
        if set(data) == {"entity_id"} and data["entity_id"] in (
            self.entity_id,
            [self.entity_id],
        ):
            channel = self.entry.runtime_data.channels.get(self.source_id)
            if self.available and channel:
                self._direct = (
                    context,
                    event.data["service"],
                    self.hass.loop.time(),
                    channel,
                )

    def authorized(self, user):
        return (
            self.linked
            and user is not None
            and user.is_active
            and user.is_admin
            and not user.system_generated
            and user.permissions.check_entity(self.entity_id, POLICY_CONTROL)
            and user.permissions.check_entity(self.entity_id, POLICY_READ)
        )

    async def async_turn_on(self, **kwargs):
        await self._change(True)

    async def async_turn_off(self, **kwargs):
        await self._change(False)

    async def _change(self, desired):
        context = self._context
        direct, self._direct = self._direct, None
        if (
            not context
            or not direct
            or direct[0] is not context
            or direct[1] not in ("toggle", "turn_on" if desired else "turn_off")
            or self.hass.loop.time() - direct[2] > 5
        ):
            raise HomeAssistantError(
                "Use Kiosk Mode directly for one tablet as an administrator."
            )
        user = await self.hass.auth.async_get_user(context.user_id)
        if not self.authorized(user):
            raise Unauthorized(context=context)
        row, channel = target(
            self.hass, self.entry, self.row_id, self.device_id, self.key
        )
        if channel is not direct[3] or channel.protection or self.is_on is None:
            raise HomeAssistantError("Wait for the tablet to report Kiosk Mode.")
        current = channel.fleet.report(row).kiosk_mode == STATE_ON
        if current == desired:
            return
        change = ProtectionChange(self, channel, user.id, desired)
        if not await change.run():
            raise HomeAssistantError(
                "View did not confirm the requested Kiosk Mode state. Check the tablet."
            )


class ProtectionChange:
    """One short-lived administrator request, bound to a single delivery socket."""

    def __init__(self, switch, channel, user_id, desired):
        self.switch = switch
        self.channel = channel
        self.user_id = user_id
        self.desired = desired
        self.confirmed = False
        self.done = switch.hass.loop.create_future()
        self.message = payload(PROTECTION, desired)

    async def run(self):
        self.receipt = self.channel.send(PROTECTION, self.message)
        self.channel.protection = self
        try:
            async with asyncio.timeout(PROTECTION_TIMEOUT):
                return await self.done
        except TimeoutError:
            # Delivery was authorized, so the old reading may no longer be true.
            if self.confirmed:
                self.channel.protection_stamp = None
                self.channel.fleet.schedule()
            return False
        finally:
            self.finish(False)

    def authorize(self, user, msg):
        """A receipt alone cannot authorize locking or unlocking."""
        if (
            self.channel.protection is not self
            or self.done.done()
            or self.confirmed
            or msg["confirm_id"] != self.receipt
            or msg.get("request_id") != self.message["data"]["request_id"]
            or type(msg.get("value")) is not int
            or msg["value"] != int(self.desired)
            or not self.switch.authorized(user)
        ):
            return False
        self.confirmed = True
        return True

    def observe(self, report, new_status):
        if not self.switch.linked or not report.allows(PROTECTION):
            self.finish(False)
        elif new_status:
            matches = (report.kiosk_mode == STATE_ON) == self.desired
            if self.confirmed or matches:
                # A change before confirmation supersedes the remote request.
                self.finish(self.confirmed and matches)

    def finish(self, success):
        if self.channel.protection is self:
            self.channel.protection = None
            if pending := self.channel.pending.pop(self.receipt, None):
                pending[1].cancel()
        if not self.done.done():
            self.done.set_result(success)
