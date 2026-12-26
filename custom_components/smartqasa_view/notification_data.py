"""Validate a bounded Android Companion payload before it leaves the home."""

import re
from time import time
from urllib.parse import unquote, urlsplit

from homeassistant.exceptions import ServiceValidationError

# Presence of a nested data object distinguishes a Companion request from text.
COMMON = {"ttl", "priority", "confirmation"}
ADVANCED = {
    "chronometer",
    "when",
    "when_relative",
    "progress",
    "progress_max",
    "progress_indeterminate",
    "notification_icon",
    "icon_url",
}
STOP_TTS = "command_stop_tts"
DISPLAY = (
    COMMON
    | ADVANCED
    | {
        "tag",
        "group",
        "channel",
        "importance",
        "vibrationPattern",
        "ledColor",
        "timeout",
        "persistent",
        "sticky",
        "alert_once",
        "visibility",
        "subject",
        "color",
        "clickAction",
        "uri",
        "url",
        "image",
        "actions",
    }
)
BUTTON = {
    "action",
    "title",
    "uri",
    "authenticationRequired",
    "behavior",
    "textInputPlaceholder",
    "textInputButtonTitle",
}
SPECIAL = {
    "TTS": {"tts_text", "media_stream"},
    STOP_TTS: set(),
    "remove_channel": {"channel"},
    "clear_notification": {"tag"},
}
CHOICES = {
    "importance": {"min", "low", "default", "high", "max"},
    "visibility": {"private", "public", "secret"},
    "media_stream": {"music_stream", "alarm_stream"},
}
COLORS = {
    "black",
    "blue",
    "cyan",
    "darkgray",
    "darkgrey",
    "gray",
    "grey",
    "green",
    "lightgray",
    "lightgrey",
    "magenta",
    "red",
    "white",
    "yellow",
    "aqua",
    "fuchsia",
    "lime",
    "maroon",
    "navy",
    "olive",
    "purple",
    "silver",
    "teal",
}
PANELS = {
    "lovelace",
    "map",
    "energy",
    "history",
    "logbook",
    "calendar",
    "todo",
    "dashboard",
    "portal",
    "overview",
    "home",
}
SECRET = {
    "access_token",
    "refresh_token",
    "token",
    "authsig",
    "api_password",
    "password",
    "code",
    "external_auth",
    "auth_callback",
}


def require(ok, key):
    if not ok:
        raise ServiceValidationError(f"Check the View notification field {key}.")


def string(data, key, limit, *, multiline=False):
    value = data.get(key)
    require(isinstance(value, str) and 0 < len(value) <= limit and value.strip(), key)
    if multiline:
        require("\0" not in value, key)
    else:
        require(value == value.strip() and value.isprintable(), key)
    return value


def boolean(data, key):
    if key not in data:
        return
    value = data[key]
    if isinstance(value, str) and value.lower() in ("true", "false"):
        data[key] = value.lower() == "true"
    else:
        require(type(value) is bool, key)


def validate_path(data, key, *, image=False):
    raw = string(data, key, 2048)
    require(not re.search(r"[\s\\]|%(?![\da-fA-F]{2})", raw), key)
    try:
        parsed = urlsplit(raw)
        if parsed.netloc:
            require(
                image
                and parsed.scheme in {"http", "https"}
                and parsed.hostname
                and parsed.username is None
                and parsed.port != 0,
                key,
            )
        else:
            require(raw.startswith("/") and not raw.startswith("//"), key)
        path = unquote(parsed.path, errors="strict")
        extra = unquote(parsed.query + "&" + parsed.fragment, errors="strict")
    except ValueError as err:
        raise ServiceValidationError("Invalid View notification path.") from err
    require(
        path.startswith("/")
        and "//" not in path
        and "\\" not in path
        and path.isprintable()
        and extra.isprintable()
        and not re.search(r"%2f|%25", parsed.path, re.IGNORECASE)
        and not {".", ".."}.intersection(path.split("/")),
        key,
    )
    if not image or key == "icon_url":
        require(
            not any(
                field.partition("=")[0].lower() in SECRET
                for field in re.split("[?&#;]", extra)
            ),
            key,
        )
    if image:
        # Only the recipient knows its active HA origin. It must also enforce
        # the origin and reject redirects before sending any credentials.
        require(
            not parsed.fragment
            and (
                re.fullmatch(
                    r"/api/(?:camera_proxy/camera|image_proxy/image)\.[a-z0-9_]+", path
                )
                or path.startswith(("/media/", "/local/"))
            ),
            key,
        )
        return
    panel = path.split("/")[1]
    require(
        path == "/"
        or panel in PANELS
        or (
            panel != "developer-tools"
            and re.fullmatch(r"[a-z0-9_]+(?:-[a-z0-9_]+)+", panel)
        ),
        key,
    )


def buttons(value):
    require(isinstance(value, list) and 1 <= len(value) <= 3, "actions")
    output = []
    ids = set()
    for item in value:
        require(isinstance(item, dict) and item.keys() <= BUTTON, "actions")
        action = dict(item)
        name = string(action, "action", 128)
        string(action, "title", 100)
        boolean(action, "authenticationRequired")
        if "behavior" in action:
            require(action["behavior"] == "textInput", "behavior")
        reply = name == "REPLY" or "behavior" in action
        for key in ("textInputButtonTitle", "textInputPlaceholder"):
            if key in action:
                require(reply, key)
                string(action, key, 100)
        if name == "URI":
            require(not reply, "URI")
            validate_path(action, "uri")
        else:
            require("uri" not in action and name not in ids, "action")
            ids.add(name)
        output.append(action)
    return output


def vibration(raw):
    if isinstance(raw, str):
        require(len(raw) <= 160, "vibrationPattern")
        raw = [part.strip() for part in raw.split(",")]
    require(isinstance(raw, list) and 1 <= len(raw) <= 16, "vibrationPattern")
    pattern = []
    for part in raw:
        if isinstance(part, str) and re.fullmatch("[0-9]{1,5}", part):
            part = int(part)
        require(type(part) is int and part >= 0, "vibrationPattern")
        pattern.append(part)
    require(0 < sum(pattern) <= 60_000, "vibrationPattern")
    return ",".join(map(str, pattern))


def integer(data, key, minimum, maximum):
    value = data[key]
    # Templates can produce decimal strings. Reject floats, bools and oversized input.
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,12}", value):
        data[key] = value = int(value)
    require(type(value) is int and minimum <= value <= maximum, key)


def advanced_display(data):
    for key in ("chronometer", "when_relative", "progress_indeterminate"):
        boolean(data, key)
    if data.get("chronometer") or data.get("when_relative"):
        require("when" in data, "when")
    if "when" in data:
        if data.get("when_relative"):
            integer(data, "when", -2_419_200, 2_419_200)
        else:
            # Unix seconds through year 9999, before Android converts to milliseconds.
            integer(data, "when", 0, 253_402_300_799)
    if "progress_max" in data:
        integer(data, "progress_max", 1, 2_147_483_647)
    if data.get("progress_indeterminate"):
        data.setdefault("progress", 0)
    if "progress" in data:
        integer(data, "progress", -1, data.get("progress_max", 1))
        require(
            data["progress"] != -1 or not data.get("progress_indeterminate"), "progress"
        )
    else:
        require(
            "progress_max" not in data and "progress_indeterminate" not in data,
            "progress",
        )
    if "notification_icon" in data:
        icon = string(data, "notification_icon", 128)
        require(re.fullmatch("mdi:[a-z0-9]+(?:-[a-z0-9]+)*", icon), "notification_icon")
    if "icon_url" in data:
        # Only relative paths. View resolves them against this session's home.
        validate_path(data, "icon_url", image=True)
        require(data["icon_url"].startswith("/"), "icon_url")


def payload(fields):
    message = string(fields, "message", 4096, multiline=True)
    require(
        message == STOP_TTS
        or not message.strip().lower().startswith(("command_", "view_")),
        "message",
    )
    data = dict(fields.get("data", {}))
    allowed = COMMON | SPECIAL[message] if message in SPECIAL else DISPLAY
    require(data.keys() <= allowed, "data")
    if data.keys() & ADVANCED:
        advanced_display(data)
    if message == "TTS":
        string(data, "tts_text", 4000, multiline=True)
    if message == "remove_channel":
        require("channel" in data and data["channel"] != "General", "channel")
    for key in ("sticky", "persistent", "alert_once"):
        boolean(data, key)
    if message == "clear_notification" or data.get("persistent"):
        require("tag" in data, "tag")
    for key, size in (("tag", 128), ("group", 128), ("channel", 100), ("subject", 256)):
        if key in data:
            string(data, key, size)
    for key, choices in CHOICES.items():
        if key in data:
            require(isinstance(data[key], str) and data[key] in choices, key)
    seconds(data, "timeout")
    for key in ("color", "ledColor"):
        if key in data:
            color = string(data, key, 16).lower()
            require(
                color in COLORS or re.fullmatch("#[a-f0-9]{6}(?:[a-f0-9]{2})?", color),
                key,
            )
    if "vibrationPattern" in data:
        data["vibrationPattern"] = vibration(data["vibrationPattern"])
    if "actions" in data:
        data["actions"] = buttons(data["actions"])
    if "image" in data:
        validate_path(data, "image", image=True)
    links = data.keys() & {"clickAction", "url", "uri"}
    for key in links:
        validate_path(data, key)
    require(len({data[key] for key in links}) <= 1, "clickAction")
    if "uri" in data:
        data["clickAction"] = data.pop("uri")
    return envelope(fields, message, data)


def seconds(data, key):
    if key in data:
        value = data[key]
        if isinstance(value, str) and re.fullmatch("[0-9]{1,7}", value):
            data[key] = value = int(value)
        require(type(value) is int and 0 <= value <= 2_419_200, key)


def envelope(fields, message, data):
    """The same delivery options apply to posted alerts and device commands."""
    seconds(data, "ttl")
    boolean(data, "confirmation")
    if "priority" in data:
        require(data["priority"] in ("normal", "high"), "priority")
    event = {"message": message, "data": data, "issued_at": int(time())}
    if fields.get("title"):
        event["title"] = string(fields, "title", 256, multiline=True)
    return event
