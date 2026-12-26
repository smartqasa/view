"""Location-specific state. Never persist a position, zone membership, or live grant."""

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import zone

FEATURE = "location_v1"
COMMANDS = {"live_tracking", "tracking_duration", "request_location"}
ACCURACY = {"phone_high_accuracy_mode", "phone_high_accuracy_update_interval"}
READINGS = {
    "high_accuracy_reason",
    "location_accuracy",
    "last_location_update",
    "location_source",
}
ENTITIES = COMMANDS | READINGS | {"diag_" + key for key in ACCURACY}
SOURCES = {"background", "zone_entry", "zone_exit", "single", "high_accuracy"}


def duration(value):
    if type(value) not in (int, float) or not 5 <= value <= 360 or value % 5:
        raise ValueError("Choose 5 to 360 minutes in steps of 5.")
    return int(value)


def state(value):
    """Only the current subscription can advertise remote location controls."""
    if not isinstance(value, dict) or value.keys() != {
        "mode",
        "remote",
        "live",
        "minutes",
        "interval",
        "reasons",
        "zones",
    }:
        raise ValueError
    if (
        value["mode"] not in ("off", "exact", "zones", "recovery")
        or any(type(value[key]) is not bool for key in ("remote", "live", "zones"))
        or type(value["interval"]) is not int
        or not 5 <= value["interval"] <= 86400
        or type(value["minutes"]) is not int
        or value["mode"] == "off"
        and (value["remote"] or value["zones"])
    ):
        raise ValueError
    duration(value["minutes"])
    reasons = value["reasons"]
    if (
        not isinstance(reasons, list)
        or any(r not in ("Zone", "Bluetooth", "Live Tracking") for r in reasons)
        or len(set(reasons)) != len(reasons)
        or value["live"] != ("Live Tracking" in reasons)
        or value["mode"] == "off"
        and reasons
    ):
        raise ValueError
    return value


def allowed_zone(hass, user, entity_id):
    return (
        isinstance(entity_id, str)
        and entity_id.startswith("zone.")
        and user.permissions.check_entity(entity_id, POLICY_READ)
        and hass.states.get(entity_id) is not None
    )


def zone_config(hass, user):
    """Filter even passive zones by the authenticated user's read permissions."""
    zones = []
    for item in hass.states.async_all("zone"):
        if not allowed_zone(hass, user, item.entity_id):
            continue
        attrs = item.attributes
        coords = [attrs.get(key) for key in ("latitude", "longitude", "radius")]
        if all(type(n) in (int, float) for n in coords) and coords[2] > 0:
            zones.append(
                {
                    "id": item.entity_id,
                    "name": item.name,
                    "latitude": coords[0],
                    "longitude": coords[1],
                    "radius": coords[2],
                }
            )
    improved = getattr(zone, "async_is_improved_presence_detection_enabled", None)
    return {"zones": zones, "improved": bool(improved and improved(hass))}
