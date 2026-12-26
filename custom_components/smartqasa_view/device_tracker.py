"""Optional GPS position, independent of status and kiosk control."""

from homeassistant.components.device_tracker import TrackerEntity

from .entity import ViewEntity


async def async_setup_entry(hass, entry, async_add_entities):
    entry.runtime_data.platforms.append(({"tracker"}, ViewTracker, async_add_entities))


class ViewTracker(ViewEntity, TrackerEntity):
    _attr_name = None

    def refresh(self, report):
        # TrackerEntity forces a state event on every write. Do not turn an
        # unrelated status heartbeat into another GPS fix in HA history.
        if (
            self.report.location,
            self.report.zone_ids,
            self.report.tracking_state.get("last_location_update"),
        ) != (
            report.location,
            report.zone_ids,
            report.tracking_state.get("last_location_update"),
        ):
            super().refresh(report)

    @property
    def available(self):
        return self.report.location is not None or self.report.zone_ids is not None

    @property
    def in_zones(self):
        return list(self.report.zone_ids) if self.report.zone_ids is not None else None

    @property
    def latitude(self):
        return self.report.location[0] if self.report.location else None

    @property
    def longitude(self):
        return self.report.location[1] if self.report.location else None

    @property
    def location_accuracy(self):
        return self.report.location[2] if self.report.location else 0
