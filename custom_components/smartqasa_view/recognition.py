"""Per-registration, in-memory recognition. Never restore an old identity."""

from datetime import timedelta

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .controls import DOMAIN
from .entity import ViewEntity
from .face_profiles import visible
from .face_timing import RETURN

EVENT = f"{DOMAIN}_person_recognized"


class LastRecognizedPerson(ViewEntity, SensorEntity):
    """The profile reference is private and only distinguishes visits."""

    _profile = None
    _person = None
    _when = None
    _initial = None
    _absent = False

    @property
    def native_value(self):
        return self._person

    @property
    def available(self):
        data = self.entry.runtime_data.faces.data
        return bool(
            data
            and self.source_id in data["enabled"]
            and (self.report.face_state == "on" or self._profile is not None)
        )

    @property
    def extra_state_attributes(self):
        attrs = {"recognition_source": DOMAIN}
        if self._when is not None:
            attrs["recognized_at"] = self._when.isoformat()
            if self._initial:
                attrs["initial"] = self._initial
        return attrs

    async def async_will_remove_from_hass(self):
        await super().async_will_remove_from_hass()
        self.clear()

    @callback
    def clear(self):
        if self._profile is None:
            return
        self._profile = self._person = self._when = self._initial = None
        self._absent = False
        if self._listening:
            self.async_write_ha_state()

    @callback
    def review(self, data):
        """Retract on gallery or permission changes without creating a new visit."""
        if self._profile is None:
            return
        profile = next((p for p in data["profiles"] if p["id"] == self._profile), None)
        if (
            not profile
            or self.source_id not in data["enabled"]
            or not visible(profile, self.source_id)
            or profile.get("suspended")
            or profile.get("initial") != self._initial
            or self._person != self._profile_state(profile)
        ):
            self.clear()

    @callback
    def refresh(self, report):
        fleet = self.entry.runtime_data
        if self._profile is not None:
            channel = fleet.channels.get(self.source_id)
            permissions = channel.connection.user.permissions if channel else None
            device = fleet.device(fleet.row(self.source_id))
            if (
                report.face_state in ("off", "blocked")
                or not self.linked
                or not device
                or device.disabled
                or (report.connected and report.admin_ready and not report.kiosk)
                or (permissions and not self.readable(permissions))
            ):
                self.clear()
        super().refresh(report)

    def readable(self, permissions):
        return permissions.check_entity(self.entity_id, POLICY_READ) and (
            not self._person
            or not self._person.startswith("person.")
            or permissions.check_entity(self._person, POLICY_READ)
        )

    @staticmethod
    def _profile_state(profile):
        return profile.get("person_entity_id", "person")

    @callback
    def absent(self):
        self._absent = True

    @callback
    def recognize(self, profile, previous_match_age_ms=None):
        now = dt_util.utcnow()
        return_gap = timedelta(minutes=RETURN.value(self.entry.options))
        # A throttled tablet can confirm the same person locally between reports.
        # That evidence affects the gap check only and never becomes sensor state.
        recent_match = (
            previous_match_age_ms is not None
            and previous_match_age_ms < return_gap.total_seconds() * 1000
        )
        arrival = (
            self._absent
            or self._profile != profile["id"]
            or self._when is None
            or (not recent_match and now - self._when >= return_gap)
        )
        self._absent = False
        self._profile = profile["id"]
        self._when = now
        self._initial = profile.get("initial")
        self._person = self._profile_state(profile)
        self.async_write_ha_state()
        if arrival:
            event = {
                "device_id": self.device_id,
                "entity_id": self.entity_id,
                "recognized_at": now.isoformat(),
            }
            if person := profile.get("person_entity_id"):
                event["person_entity_id"] = person
            self.hass.bus.async_fire(EVENT, event)
