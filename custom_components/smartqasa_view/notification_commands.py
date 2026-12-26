"""Strict Companion Android command payloads for the per-device notify action."""

from homeassistant.exceptions import ServiceValidationError

from .notification_data import COMMON, STOP_TTS, envelope, integer, require, string

STREAM_CONTROLS = {
    "music_stream": "volume_media",
    "alarm_stream": "volume_alarm",
    "call_stream": "volume_call",
    "dtmf_stream": "volume_dtmf",
    "notification_stream": "volume_notification",
    "ring_stream": "volume_ring",
    "system_stream": "volume_system",
    "assistant_stream": "volume_assistant",
}


def is_command(message):
    return message == "request_location_update" or (
        message.startswith("command_") and message != STOP_TTS
    )


def command_payload(fields):
    """Return only canonical fields and every entity the command would control."""
    message = fields["message"]
    data = dict(fields.get("data", {}))
    keys = data.keys() - COMMON
    if message == "command_update_sensors":
        require(not keys, "data")
        controls = ("update_sensors_now",)
    elif message == "request_location_update":
        require(not keys, "data")
        controls = ("request_location",)
    elif message == "command_high_accuracy_mode":
        command = string(data, "command", 40)
        if command == "high_accuracy_set_update_interval":
            require(keys == {"command", "high_accuracy_update_interval"}, "data")
            integer(data, "high_accuracy_update_interval", 5, 86400)
        else:
            require(keys == {"command"}, "data")
            require(
                command in ("turn_on", "turn_off", "force_on", "force_off"), "command"
            )
        controls = ("live_tracking",)
    elif message == "command_volume_level":
        require(keys == {"command", "media_stream"}, "data")
        stream = string(data, "media_stream", 32)
        require(stream in STREAM_CONTROLS, "media_stream")
        integer(data, "command", -(2**31), 2**31 - 1)
        # Companion uses native Android steps. Only the device knows its maximum.
        data["command"] = max(0, data["command"])
        controls = (STREAM_CONTROLS[stream],)
    elif message == "command_screen_brightness_level":
        require(keys == {"command"}, "data")
        integer(data, "command", -(2**31), 2**31 - 1)
        data["command"] = min(255, max(0, data["command"]))
        controls = ("brightness",)
    elif message == "command_screen_on":
        controls = ("screen_content",)
        if keys:
            require(
                keys == {"command"} and data["command"] == "keep_screen_on", "command"
            )
            controls += ("keep_awake",)
    elif message == "command_persistent_connection":
        require(keys == {"persistent"}, "data")
        require(
            data["persistent"] in ("always", "home_wifi", "never", "screen_on"),
            "persistent",
        )
        controls = ()  # No corresponding entity. Administrator access required.
    else:
        raise ServiceValidationError("Unsupported View notification command.")
    return envelope(fields, message, data), controls
