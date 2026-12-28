"""Common entity lifecycle and targeting."""

from datetime import timedelta
from hashlib import sha256

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity
from homeassistant.util import dt as dt_util

from .controls import (
    ADJUSTABLE_VOLUMES,
    SENSOR_TRIGGERS,
    Report,
    is_app_version,
)
from .phone import PHONE_READINGS, valid_saved
from .telemetry import BATTERY, RESTORE_FIELDS
from .tracking import ACCURACY
from .transport import request

# Keep entity IDs independent of changes to translated display names, including
# when an installation first discovers an optional reading after an upgrade.
OBJECT_ID_BASES = {
    "brightness": "Brightness",
    "browser_recovery": "Browser recovery",
    "check_update": "Check for View updates",
    "clear_cache": "Clear View cache and reload",
    "connection_method": "Connection method",
    "connection_reliability": "Connection reliability",
    "diag_brightness": "View brightness",
    "diag_browser_recovery": "Browser recovery",
    "diag_display_mode": "Display mode",
    "diag_interactive": "Screen interactive",
    "diag_keep_awake": "Keep awake",
    "diag_kiosk_mode": "Kiosk mode active",
    "diag_kiosk_protection": "Android lockdown",
    "diag_phone_volume_accessibility": "Accessibility volume",
    "diag_phone_volume_alarm": "Alarm volume",
    "diag_phone_volume_assistant": "Assistant volume",
    "diag_phone_volume_call": "Call volume",
    "diag_phone_volume_dtmf": "Dial pad volume",
    "diag_phone_volume_media": "Media volume",
    "diag_phone_volume_notification": "Notification volume",
    "diag_phone_volume_ring": "Ringtone volume",
    "diag_phone_volume_system": "System volume",
    "diag_screen_content": "Display state",
    "diag_view_available": "View update available",
    "diag_view_channel": "View update channel",
    "diag_view_device_owner": "Device owner",
    "diag_view_installed": "View installed version",
    "diag_view_latest": "View latest version",
    "diag_view_overnight": "View automatic updates",
    "diag_view_remote_kiosk_protection": "Remote Kiosk Mode",
    "diag_view_remote_maintenance": "View remote maintenance",
    "diag_view_remote_updates": "View remote updates",
    "diag_view_update_status": "View update status",
    "diag_volume_accessibility": "Accessibility volume",
    "diag_volume_alarm": "Alarm volume",
    "diag_volume_assistant": "Assistant volume",
    "diag_volume_call": "Call volume",
    "diag_volume_dtmf": "Dtmf volume",
    "diag_volume_media": "Media volume",
    "diag_volume_notification": "Notification volume",
    "diag_volume_ring": "Ring volume",
    "diag_volume_system": "System volume",
    "find_phone": "Find my phone at maximum alarm volume",
    "high_accuracy_reason": "High Accuracy Reason",
    "keep_awake": "Keep awake",
    "face_recognition": "Face recognition",
    "last_connection_error": "Last connection error",
    "last_location_update": "Last Location Update",
    "last_recognized_person": "Last recognized person",
    "last_sensor_update": "Last sensor update",
    "last_successful_notification": "Last successful notification",
    "last_update_trigger": "Last update trigger",
    "live_tracking": "Live Tracking",
    "location_accuracy": "Location Accuracy",
    "location_source": "Last Location Update Source",
    "push_connected": "View push channel",
    "reboot": "Reboot Android device",
    "request_location": "Request Location",
    "restart": "Restart View",
    "screen_content": "View display",
    "sensor_update_frequency": "Sensor update frequency",
    "stop_ring": "Stop ringing",
    "test_notification": "Test notification",
    "tracking_duration": "Live Tracking Duration",
    "update_sensors_now": "Update sensors now",
    "update_view": "View app",
    "view_channel": "View release channel",
    "view_overnight": "Automatic updates",
    "volume_accessibility": "Accessibility volume",
    "volume_alarm": "Alarm volume",
    "volume_call": "Call volume",
    "volume_dtmf": "Dial pad volume",
    "volume_media": "Media volume",
    "volume_notification": "Notification volume",
    "volume_ring": "Ringtone volume",
    "volume_system": "System volume",
}
# The controls already display these values. Keep the sensors active for
# automations and diagnostics, with visibility still editable in Home Assistant.
MIRRORED_READINGS = ADJUSTABLE_VOLUMES | {
    "brightness", "browser_recovery", "keep_awake", "screen_content",
    "view_channel", "view_overnight",
}


class ViewEntity(Entity):
    """Attach to the single device owned by this registration."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _listening = False

    def __init__(
        self,
        entry: ConfigEntry,
        row: ConfigSubentry,
        device: DeviceEntry,
        key: str,
        report: Report,
    ) -> None:
        self.entry = entry
        self.row_id = row.subentry_id
        self.source_id = row.unique_id
        self.device_id = device.id
        self.device_entry = device
        self.key = key
        self.report = report
        self._attr_unique_id = f"{row.unique_id}_{key}"
        self._attr_translation_key = key
        reading = key.removeprefix("diag_")
        if key.startswith("diag_") and reading in MIRRORED_READINGS and report.kiosk:
            self._attr_entity_registry_visible_default = False
        if reading in PHONE_READINGS:
            # Let HA display all choices under its collapsed list of disabled sensors.
            self._attr_entity_registry_enabled_default = (
                reading in row.data.get("phone_sensors", ())
                or reading in ACCURACY
                and report.tracking_capable
            )
        if key == "diag_interactive" and row.data.get("phone_personal"):
            self._attr_translation_key = "diag_phone_interactive"

    @property
    def suggested_object_id(self) -> str | None:
        return OBJECT_ID_BASES.get(self.translation_key) or super().suggested_object_id

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._listening = True
        self.entry.runtime_data.sync_visibility(self)

    async def async_will_remove_from_hass(self) -> None:
        self._listening = False
        await super().async_will_remove_from_hass()

    @callback
    def refresh(self, report: Report) -> None:
        if self.report != report:
            self.report = report
            if self._listening:
                self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self.report.allows(self.key)

    @property
    def linked(self) -> bool:
        """A disabled, removed or reassigned entity cannot issue commands."""
        return (
            self._registered
            and self.entry.runtime_data.entities.get(self.unique_id) is self
        )

    @property
    def _registered(self) -> bool:
        """Check identity even during eager entity addition, before Fleet publishes its map."""
        item = self.registry_entry
        row = self.entry.subentries.get(self.row_id)
        return bool(
            self._listening
            and item
            and not item.disabled
            and item.device_id == self.device_id
            and item.config_entry_id == self.entry.entry_id
            and item.config_subentry_id == self.row_id
            and row
            and row.unique_id == self.source_id
        )

    @callback
    def request(self, value: float | str | bool | None = None) -> None:
        if not self.linked:
            raise HomeAssistantError(
                "The View control is no longer linked to this registration."
            )
        request(self.hass, self.entry, self.row_id, self.device_id, self.key, value)


class LastReading(ViewEntity, RestoreEntity):
    """A reported reading is never part of the live control or permission snapshot."""

    reading: str

    @property
    def reading_value(self):
        state = self.report.tracking_state
        if self.reading == "phone_geocoded_location" and "address" in state:
            return state["address"]
        if self.report.tracking_capable and self.reading in ACCURACY:
            if not state.get("mode") or state["mode"] == "off":
                return None
            if self.reading == "phone_high_accuracy_mode":
                return "on" if state["reasons"] else "off"
            return str(state["interval"])
        if self.reading in BATTERY or self.reading in PHONE_READINGS:
            return self.report.retained.get(self.reading)
        if (
            self.reading in ("last_check_in", "interactive")
            and self.reading in self.report.retained
        ):
            return self.report.retained[self.reading]
        return self.report.values.get(
            self.reading, self.report.retained.get(self.reading)
        )

    @property
    def available(self):
        return self._registered and self.reading_value is not None

    @callback
    def refresh(self, report: Report) -> None:
        # Ignore sibling changes, including the device heartbeat. Always keep
        # the new snapshot for the next read and for permission checks.
        before = (self.reading_value, self.report.reading_times.get(self.reading))
        self.report = report
        if self._listening and before != (
            self.reading_value,
            report.reading_times.get(self.reading),
        ):
            self.async_write_ha_state()

    def _restore_key(self):
        row = self.entry.subentries.get(self.row_id)
        if not row or row.unique_id != self.source_id:
            return None
        field = next(
            name for name, keys in RESTORE_FIELDS.items() if self.reading in keys
        )
        key = row.data.get(field, {}).get(self.reading)
        if not key:
            return None
        # Bind the private restore record to this user, registration and reading.
        scope = (
            self.entry.entry_id,
            self.row_id,
            row.data["owner"],
            self.unique_id,
            key,
        )
        return sha256("|".join(scope).encode()).hexdigest()

    @property
    def extra_restore_state_data(self):
        # Never trust user-editable state, a recycled entity ID or a namesake.
        batch = self.entry.runtime_data.batches.get(self.source_id)
        key = self._restore_key()
        if (
            not key
            or not batch
            or self.reading not in batch.sampled_at
            or self.reading not in batch.retained
            or (self.registry_entry and self.registry_entry.disabled)
        ):
            return None
        return RestoredExtraData(
            {
                "key": key,
                "device": self.device_id,
                "reading": batch.retained[self.reading],
                "reported_at": dt_util.as_utc(
                    batch.sampled_at[self.reading]
                ).isoformat(),
                "changed_at": dt_util.as_utc(
                    batch.changed_at[self.reading]
                ).isoformat(),
            }
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        saved = await self.async_get_last_extra_data()
        key = self._restore_key()
        if not saved or not key or not self._registered:
            return
        data = saved.as_dict()
        fleet = self.entry.runtime_data
        batch = fleet.batches.get(self.source_id)
        if (
            not batch
            or self.reading in batch.retained
            or data.get("key") != key
            or data.get("device") != self.device_id
        ):
            return
        value = data.get("reading")
        if self.reading == "battery_level":
            if (
                not isinstance(value, str)
                or not value.isascii()
                or not value.isdecimal()
                or len(value) > 3
                or int(value) > 100
            ):
                return
        elif self.reading in PHONE_READINGS:
            if not valid_saved(self.reading, value):
                return
        elif self.reading == "display_mode":
            if value != "Phone":
                return
        elif self.reading == "view_installed":
            row = self.entry.subentries[self.row_id]
            if not is_app_version(value) or value != row.data.get("app_version"):
                return
        elif self.reading == "last_update_trigger":
            if value not in SENSOR_TRIGGERS:
                return
        elif self.reading in ("last_check_in", "last_sensor_update"):
            if not isinstance(value, str) or len(value) > 40:
                return
        elif self.reading not in ("charging", "interactive") or value not in (
            "on",
            "off",
        ):
            return
        stamp = data.get("reported_at")
        if not isinstance(stamp, str) or len(stamp) > 40:
            return
        when = dt_util.parse_datetime(stamp)
        if (
            not when
            or not when.tzinfo
            or when > dt_util.utcnow() + timedelta(seconds=30)
        ):
            return
        if (
            self.reading in ("last_check_in", "last_sensor_update")
            and dt_util.parse_datetime(value) != when
        ):
            return
        changed = data.get("changed_at")
        if not isinstance(changed, str) or len(changed) > 40:
            return
        since = dt_util.parse_datetime(changed)
        if not since or not since.tzinfo or since > when:
            return
        batch.changed_at[self.reading] = since
        batch.retained[self.reading] = value
        batch.sampled_at[self.reading] = when
        if not batch.sample_floor or when > batch.sample_floor:
            batch.sample_floor = when  # Reject replays. Do not restore a live check-in.
        fleet.schedule()

    @property
    def extra_state_attributes(self):
        if (
            self.reading == "phone_geocoded_location"
            and "address" in self.report.tracking_state
        ):
            return {
                "reported_at": self.report.tracking_state[
                    "last_location_update"
                ].isoformat()
            }
        if self.available and (when := self.report.reading_times.get(self.reading)):
            return {"reported_at": dt_util.as_utc(when).isoformat()}
        return None
