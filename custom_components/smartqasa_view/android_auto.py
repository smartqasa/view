"""Per-phone Android Auto layouts and tightly scoped Home Assistant actions."""

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api as ws
from homeassistant.components.cover import CoverEntityFeature
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback, valid_entity_id
from homeassistant.util import dt as dt_util

from .transport import ANDROID_AUTO, PREFIX, fleet_for, take_android_session

COMMON_ICONS = (
    "house",
    "lock",
    "trees",
    "waves",
    "shield-check",
    "car-front",
    "sun",
    "moon",
)
TAB_ICONS = COMMON_ICONS + ("favorites", "scenes", "status", "lightbulb")
ITEM_ICONS = COMMON_ICONS + (
    "auto",
    "garage",
    "gate",
    "arrive",
    "leave",
    "porch",
    "off",
)
ACTIONS = {
    "cover": ("toggle", "open", "close"),
    "light": ("toggle", "on", "off"),
    "switch": ("toggle", "on", "off"),
    "scene": ("run",),
    "script": ("run",),
    "lock": (),
    "alarm_control_panel": (),
    "sensor": (),
    "binary_sensor": (),
}
EMPTY = {"revision": 0, "tabs": []}


def _phone(fleet, row):
    if (
        row
        and row.data["platform"] == "Android"
        and row.data.get("phone_personal") is True
    ):
        device = fleet.device(row)
        if device and not device.disabled:
            return device
    return None


def _profile(fleet, row, device):
    session = fleet.channels.get(row.unique_id)
    return {
        "id": row.unique_id,
        "name": device.name_by_user or row.title,
        "connected": bool(session and session.valid()),
        **row.data.get(ANDROID_AUTO, EMPTY),
    }


def _text(value, limit):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= limit
        and value.strip() == value
        and value.isprintable()
    )


def _valid_item(item):
    if (
        not isinstance(item, dict)
        or item.keys() != {"entity", "label", "icon", "action", "confirm"}
        or not _text(item["label"], 24)
        or item["icon"] not in ITEM_ICONS
        or type(item["confirm"]) is not bool
        or not isinstance(item["entity"], str)
        or len(item["entity"]) > 255
        or not valid_entity_id(item["entity"])
    ):
        return False
    actions = ACTIONS.get(item["entity"].partition(".")[0])
    if actions is None:
        return False
    if item["action"] == "status":
        return not item["confirm"]
    return item["action"] in actions


def _valid_layout(hass, user, tabs, previous):
    if not isinstance(tabs, list) or not 2 <= len(tabs) <= 4:
        return False
    known = {
        (item["entity"], item["action"]) for tab in previous for item in tab["items"]
    }
    for tab in tabs:
        if (
            not isinstance(tab, dict)
            or tab.keys() != {"title", "icon", "mode", "items"}
            or not _text(tab["title"], 14)
            or tab["icon"] not in TAB_ICONS
            or tab["mode"] not in ("grid", "list")
            or not isinstance(tab["items"], list)
            or len(tab["items"]) > 6
        ):
            return False
        for item in tab["items"]:
            if not _valid_item(item):
                return False
            entity = item["entity"]
            # Permit an existing control to survive an integration outage. Never
            # authorize a new action against a target the editor cannot inspect.
            if (
                not user.permissions.check_entity(entity, POLICY_READ)
                or item["action"] != "status"
                and not user.permissions.check_entity(entity, POLICY_CONTROL)
                or hass.states.get(entity) is None
                and (entity, item["action"]) not in known
            ):
                return False
    return True


@callback
@ws.websocket_command({"type": PREFIX + "auto_list"})
@ws.require_admin
def auto_list(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    phones = [
        _profile(fleet, row, device)
        for row in fleet.entry.subentries.values()
        if (device := _phone(fleet, row))
    ]
    connection.send_result(msg["id"], {"phones": phones})


@callback
@ws.websocket_command(
    {"type": PREFIX + "auto_save", "phone": str, "revision": int, "tabs": list}
)
@ws.require_admin
def auto_save(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    row = fleet.row(msg["phone"])
    if not (device := _phone(fleet, row)):
        connection.send_error(
            msg["id"], "unavailable", "Select an active personal View phone."
        )
        return
    current = row.data.get(ANDROID_AUTO, EMPTY)
    if type(msg["revision"]) is not int or msg["revision"] != current["revision"]:
        connection.send_error(
            msg["id"], "conflict", "Reload the latest Android Auto layout."
        )
        return
    if not _valid_layout(hass, connection.user, msg["tabs"], current["tabs"]):
        connection.send_error(
            msg["id"], "invalid_layout", "Check the tabs and controls."
        )
        return
    # No await between the revision comparison and replacement. Other subentry
    # fields (including notification and sensor capabilities) remain untouched.
    layout = {"revision": current["revision"] + 1, "tabs": msg["tabs"]}
    hass.config_entries.async_update_subentry(
        fleet.entry, row, data={**row.data, ANDROID_AUTO: layout}
    )
    updated = fleet.entry.subentries[row.subentry_id]
    connection.send_result(msg["id"], _profile(fleet, updated, device))


def _layout(hass, connection, msg):
    if not (session := take_android_session(hass, connection, msg)):
        return None
    row = session.fleet.entry.subentries.get(session.row_id)
    if not _phone(session.fleet, row):
        connection.send_error(
            msg["id"], "not_authorized", "Open a personal View phone session."
        )
        return None
    return row.data.get(ANDROID_AUTO, EMPTY)


def _permitted(user, item):
    """Recheck the phone owner's rights for each read and again on every tap."""
    entity = item["entity"]
    return user.permissions.check_entity(entity, POLICY_READ) and (
        item["action"] == "status"
        or user.permissions.check_entity(entity, POLICY_CONTROL)
    )


def _service(state, action):
    """Resolve toggle to a specific direction. Never toggle a moving or unknown door."""
    domain, value = state.domain, state.state
    if action not in ACTIONS.get(domain, ()) or value == STATE_UNAVAILABLE:
        return None
    if domain == "scene":
        # A newly created scene has no previous activation timestamp.
        return "turn_on"
    if domain == "script":
        return "turn_on" if value == "off" else None
    if domain == "cover":
        if value not in ("open", "closed"):
            return None
        opening = value == "closed" if action == "toggle" else action == "open"
        direction = CoverEntityFeature.OPEN if opening else CoverEntityFeature.CLOSE
        features = state.attributes.get("supported_features")
        if features is not None and (
            not isinstance(features, int) or not features & direction
        ):
            return None
        return "open_cover" if opening else "close_cover"
    if domain in ("light", "switch") and value in ("on", "off"):
        turn_on = value == "off" if action == "toggle" else action == "on"
        return "turn_on" if turn_on else "turn_off"
    return None


def _display(state, action, device_class):
    value = state.state
    if value == STATE_UNAVAILABLE:
        return "Unavailable"
    if state.domain == "scene":
        if action == "run":
            return "Run scene"
        if timestamp := dt_util.parse_datetime(value):
            return dt_util.as_local(timestamp).strftime("Last run %H:%M")
    if value == STATE_UNKNOWN:
        return "Unknown"
    if state.domain == "script":
        return (
            "Running" if value == "on" else "Run script" if action == "run" else "Idle"
        )
    if state.domain == "sensor":
        unit = state.attributes.get("unit_of_measurement")
        if isinstance(unit, str) and unit:
            return value + ("" if unit.startswith(("%", "°")) else " ") + unit
        return value
    if state.domain == "binary_sensor":
        if device_class in ("door", "garage_door", "window", "opening"):
            return "Open" if value == "on" else "Closed"
        if device_class == "moisture":
            return "Wet" if value == "on" else "Dry"
        if device_class == "lock":
            return "Unlocked" if value == "on" else "Locked"
    return value.replace("_", " ").capitalize()


def _snapshot(hass, user, item):
    if not _permitted(user, item):
        # Even the configured label or icon can disclose private information.
        # Preserve the slot so later indices still address the intended controls.
        return {
            "entity": "",
            "label": "Unavailable",
            "icon": "auto",
            "action": "status",
            "confirm": False,
            "state": STATE_UNAVAILABLE,
            "display": "Unavailable",
            "available": False,
            "device_class": "",
        }
    state = hass.states.get(item["entity"])
    if not state or state.state == STATE_UNAVAILABLE:
        return {
            **item,
            "state": STATE_UNAVAILABLE,
            "display": "Unavailable" if state else "Entity missing",
            "available": False,
            "device_class": "",
        }
    device_class = state.attributes.get("device_class")
    if not _text(device_class, 64):
        device_class = ""
    action = item["action"]
    # State text can contain line breaks, bidi markers or other formatting.
    # Keep the raw comparison value intact and send only printable car text.
    display = "".join(
        c if c.isprintable() else " " for c in _display(state, action, device_class)
    )
    return {
        **item,
        "state": state.state,
        "display": " ".join(display.split())[:32],
        "available": state.state != STATE_UNKNOWN
        if action == "status"
        else _service(state, action) is not None,
        "device_class": device_class,
    }


@callback
@ws.websocket_command({"type": PREFIX + "auto_get"})
def auto_get(hass, connection, msg):
    if (layout := _layout(hass, connection, msg)) is None:
        return
    tabs = [
        {
            **tab,
            "items": [_snapshot(hass, connection.user, item) for item in tab["items"]],
        }
        for tab in layout["tabs"]
    ]
    connection.send_result(msg["id"], {"revision": layout["revision"], "tabs": tabs})


@ws.websocket_command(
    {
        "type": PREFIX + "auto_tap",
        "revision": int,
        "tab": int,
        "item": int,
        "confirmed": bool,
        "state": str,
    }
)
@ws.async_response
async def auto_tap(hass, connection, msg):
    if (layout := _layout(hass, connection, msg)) is None:
        return
    tab, index = msg["tab"], msg["item"]
    if (
        type(msg["revision"]) is not int
        or msg["revision"] != layout["revision"]
        or type(tab) is not int
        or not 0 <= tab < len(layout["tabs"])
        or type(index) is not int
        or not 0 <= index < len(layout["tabs"][tab]["items"])
    ):
        connection.send_error(msg["id"], "conflict", "Refresh the Android Auto layout.")
        return
    item = layout["tabs"][tab]["items"][index]
    if item["action"] == "status" or not _permitted(connection.user, item):
        connection.send_error(
            msg["id"], "not_authorized", "This control is unavailable."
        )
        return
    if item["confirm"] and msg["confirmed"] is not True:
        connection.send_error(
            msg["id"], "confirmation_required", "Confirm this action first."
        )
        return
    state = hass.states.get(item["entity"])
    if not state:
        connection.send_error(msg["id"], "unavailable", "The entity is missing.")
        return
    if msg["state"] != state.state:
        connection.send_error(msg["id"], "conflict", "Refresh the current state first.")
        return
    service = _service(state, item["action"])
    if not service or not hass.services.has_service(state.domain, service):
        connection.send_error(msg["id"], "unavailable", "This action is unavailable.")
        return
    try:
        await hass.services.async_call(
            state.domain,
            service,
            target={"entity_id": state.entity_id},
            blocking=True,
            context=connection.context(msg),
        )
    except Exception:  # noqa: BLE001
        # Third-party service failures may include private state values.
        connection.send_error(
            msg["id"], "action_failed", "The action could not be confirmed."
        )
        return
    connection.send_result(msg["id"])
