"""View's diagnostic capabilities and strict Android command vocabulary."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from time import time
from uuid import uuid4

from . import tracking

DOMAIN = "smartqasa_view"
CONNECTION_DIAGNOSTICS = "connection_diagnostics_v1"
CONNECTION_SENSORS = {
    "connection_method",
    "connection_reliability",
    "last_connection_error",
    "last_successful_notification",
}
CONNECTION_METHODS = ("internal", "external", "link")
CONNECTION_ERRORS = (
    "none",
    "offline",
    "network",
    "timeout",
    "server",
    "certificate",
    "permission",
    "address",
    "authentication",
    "authorization",
    "registration",
    "unavailable",
    "invalid_report",
    "invalid",
)
SENSOR_UPDATES = "sensor_updates_v1"
FREQUENCIES = {
    "Normal": "normal",
    "Fast While Charging": "fast_while_charging",
    "Fast Always": "fast_always",
}
SENSOR_CONTROLS = {"sensor_update_frequency", "update_sensors_now"}
SENSOR_HISTORY = {"last_sensor_update", "last_update_trigger"}
SENSOR_TRIGGERS = (
    "startup",
    "periodic",
    "manual",
    "settings",
    "event",
    "charging",
    "battery",
    "wifi",
    "bluetooth",
    "connectivity",
    "screen",
    "power",
)

VOLUMES = {
    f"volume_{channel}"
    for channel in (
        "media",
        "alarm",
        "notification",
        "ring",
        "system",
        "call",
        "dtmf",
        "accessibility",
        "assistant",
    )
}
DELAYS = ("0", "1", "2", "5", "10", "15", "30", "60")
SCREENS = {
    "Dashboard": "screen_on",
    "Screensaver": "screensaver",
    "Blank": "screen_off",
}
POWER = ("Dashboard", "Blank")
CHANNELS = {"Stable": "channel_stable", "Beta": "channel_beta"}
DISPLAY = {
    "brightness",
    "keep_awake",
    "saver_minutes",
    "browser_recovery",
    "screen_content",
}
UPDATES = {"check_update", "update_view", "view_overnight", "view_channel"}
MAINTENANCE = {"restart", "clear_cache"}
FINDER = {"find_phone", "stop_ring"}
CAPTURE = "capture_dashboard"
IMAGE = "last_dashboard"
LEGACY_OPTIONS = {
    **dict.fromkeys(MAINTENANCE, "maintenance"),
    **dict.fromkeys(FINDER, "finder"),
    CAPTURE: "capture",
    IMAGE: "capture",
    "reboot": "reboot",
}
PROTECTION = "kiosk_protection"
PROTECTION_GRANT = "view_remote_kiosk_protection"
KIOSK_MODE = "kiosk_mode"
DEVICE_OWNER = "view_device_owner"
KIOSK_STATE = {PROTECTION, PROTECTION_GRANT, KIOSK_MODE, DEVICE_OWNER}
BINARY = {
    *KIOSK_STATE,
    "charging",
    "dashboard_capture",
    "interactive",
    "view_remote_maintenance",
    "keep_awake",
    "browser_recovery",
    "view_overnight",
    "view_remote_updates",
    "view_available",
}
DIAGNOSTICS = (
    DISPLAY
    | VOLUMES
    | BINARY
    | {
        "battery_level",
        "last_check_in",
        "display_mode",
        "view_installed",
        "view_latest",
        "view_channel",
        "view_update_status",
    }
)
_RELEASE = r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}"
_VERSION = re.compile(rf"{_RELEASE}(?:-beta\.[1-9][0-9]{{0,5}})?")
_INTERNAL = re.compile(rf"{_RELEASE}-internal\.[1-9][0-9]{{0,5}}")


def is_app_version(value) -> bool:
    """Play builds are valid device metadata, never managed updater releases."""
    return isinstance(value, str) and bool(
        _VERSION.fullmatch(value) or _INTERNAL.fullmatch(value)
    )


@dataclass(frozen=True, repr=False)
class ConnectionDiagnostics:
    """An Android summary. Never accept arbitrary error text, URLs or network IDs."""

    method: str
    attempts: int
    successes: int
    background_restricted: bool
    last_error: str
    notifications: bool

    @classmethod
    def parse(cls, data):
        if data is None:
            return None
        if (
            not isinstance(data, dict)
            or data.keys()
            != {
                "method",
                "attempts",
                "successes",
                "background_restricted",
                "last_error",
                "notifications",
            }
            or data["method"] not in CONNECTION_METHODS
            or data["last_error"] not in CONNECTION_ERRORS
            or type(data["attempts"]) is not int
            or type(data["successes"]) is not int
            or not 0 <= data["successes"] <= data["attempts"] <= 20
            or type(data["background_restricted"]) is not bool
            or type(data["notifications"]) is not bool
        ):
            raise ValueError
        return cls(**data)


@dataclass(frozen=True, repr=False)
class Report:
    """Current diagnostic batch. Known IDs may outlive both data and consent."""

    connected: bool
    known: set[str]
    values: dict[str, str]
    capabilities: set[str]
    location: tuple[float, float, float] | None = None
    zone_ids: tuple[str, ...] | None = None
    tracking_state: dict = field(default_factory=dict)
    tracking_capable: bool = False
    connection_capable: bool = False
    connection: ConnectionDiagnostics | None = None
    test_notification: bool = False
    last_notification: datetime | None = None
    sensor_capable: bool = False
    sensor_frequency: str | None = None
    permissions: frozenset[str] | None = None
    admin_ready: bool = False
    image_enabled: bool = True
    # For display only. Never add these to values, which authorize live requests.
    retained: dict[str, str] = field(default_factory=dict)
    legacy_saver: bool = False
    reading_times: dict[str, datetime] = field(default_factory=dict)

    @property
    def kiosk(self) -> bool:
        return self.values.get("display_mode") == "Kiosk"

    @property
    def kiosk_mode(self) -> str | None:
        """New clients distinguish the app mode from Android lock task enforcement."""
        return self.values.get(KIOSK_MODE, self.values.get(PROTECTION))

    @property
    def capture_permitted(self) -> bool:
        return (
            self.connected
            and self.admin_ready
            and self.image_enabled
            and self.kiosk
            and "capture" in self.capabilities
            and self.values.get("dashboard_capture") == "on"
        )

    @property
    def controls(self) -> set[str]:
        """Do not manufacture capabilities from device names or version metadata."""
        keys = {"push_connected"} | FINDER | (self.known & (VOLUMES | DISPLAY))
        if self.tracking_capable:
            keys |= tracking.ENTITIES
        if self.connection_capable:
            keys |= CONNECTION_SENSORS | {
                "background_operation_restricted",
                "test_notification",
            }
        if self.sensor_capable:
            keys |= SENSOR_CONTROLS | SENSOR_HISTORY
        if "managed" in self.capabilities:
            keys |= UPDATES | {"reboot"}
        if "maintenance" in self.capabilities:
            keys |= MAINTENANCE
        if "capture" in self.capabilities:
            keys |= {CAPTURE, IMAGE}
        if {PROTECTION, PROTECTION_GRANT} <= self.known:
            keys.add(PROTECTION)
        return keys | {"notify", "tracker"} | {"diag_" + name for name in self.known}

    def version(self, key: str) -> str | None:
        value = self.values.get(key, "")
        return value if _VERSION.fullmatch(value) else None

    @property
    def installing(self) -> bool:
        return self.values.get("view_update_status", "").startswith(
            ("Downloading", "Verifying", "Installing ")
        )

    @property
    def has_update(self) -> bool:
        latest = self.version("view_latest")
        installed = self.version("view_installed")
        return bool(
            installed
            and latest
            and installed != latest
            and self.values.get("view_available") == "on"
            and self.values.get("view_update_status") == "Update available"
        )

    def allows(self, key: str) -> bool:
        """Permission to *request* an action. Android always makes the final decision."""
        if not self.connected or key not in self.controls:
            return False
        if key in tracking.COMMANDS:
            return self.tracking_state.get("remote") is True
        if key in SENSOR_CONTROLS:
            return self.sensor_frequency is not None
        if key == "test_notification":
            return self.test_notification
        if key == "notify":
            return True
        if key in FINDER:
            # Earlier clients enforce finder locally and have no permission report.
            return self.permissions is None or "finder" in self.permissions
        if not self.kiosk or not self.admin_ready:
            return False
        if key == PROTECTION:
            return self.values.get(PROTECTION_GRANT) == "on" and self.values.get(
                key
            ) in (
                "on",
                "off",
            )
        if key == CAPTURE:
            # A missing optional screen reading is not proof of visibility.
            # Reject known blank/inactive displays. View checks focus and privacy.
            return (
                self.capture_permitted
                and self.values.get("interactive") != "off"
                and self.values.get("screen_content") in (None, "Dashboard")
            )
        if key in MAINTENANCE:
            return self.values.get("view_remote_maintenance") == "on"
        if self.values.get(DEVICE_OWNER) == "off" and (key in UPDATES or key == "reboot"):
            return False
        if key == "reboot":
            if self.values.get("view_remote_updates") not in ("on", "off"):
                return False
            if self.permissions is None:
                return self.values.get("view_remote_maintenance") == "on"
            return "reboot" in self.permissions
        value = self.values.get(key)
        if key == "volume_assistant":
            # Android restricts this audio stream to system components.
            return False
        if key == "brightness" or key in VOLUMES:
            if (
                not value
                or not value.isascii()
                or not value.isdecimal()
                or int(value) > 100
            ):
                return False
            if key in VOLUMES:
                return True
        if key in UPDATES:
            if self.values.get("view_remote_updates") != "on" or not self.version(
                "view_installed"
            ):
                return False
            if key == "update_view":
                if (
                    not self.version("view_latest")
                    or self.values.get("view_channel") not in CHANNELS
                ):
                    return False
                if self.installing or self.has_update:
                    return True
                status = self.values.get("view_update_status", "")
                return self.values.get("view_available") == "off" and (
                    status in ("Up to date", "Installed version is newer")
                    or status.startswith("Installed ")
                )
            if key == "view_overnight":
                # Enabling automatic updates itself triggers a check. The
                # independent schedule remains authoritative during Checking.
                return not self.installing and value in ("on", "off")
            if self.installing or self.values.get("view_update_status") == "Checking":
                return False
            if key == "check_update":
                return True
            if key == "view_channel":
                return value in CHANNELS
        if key == "screen_content":
            return value in SCREENS
        if key == "saver_minutes":
            return value in DELAYS
        return key == "brightness" or value in ("on", "off")


def payload(key: str, value: float | str | bool | None = None) -> dict:
    """Build only the exact fields accepted by Gate.accept or the finder."""
    fields = {}
    command = key
    if key in SENSOR_CONTROLS:
        if key == "sensor_update_frequency":
            if not isinstance(value, str) or value not in FREQUENCIES:
                raise ValueError("Choose a supported sensor update frequency.")
            value = FREQUENCIES[value]
        elif value is not None:
            raise ValueError("Update sensors now does not accept a value.")
        return {
            "message": "view_sensors",
            "data": {"command": key, "issued_at": int(time()), "value": value},
        }
    if key in tracking.COMMANDS:
        if key == "tracking_duration":
            value = tracking.duration(value)
        elif key == "live_tracking" and type(value) is not bool:
            raise ValueError("Expected a live tracking switch state")
        elif key == "request_location" and value is not None:
            raise ValueError("Unexpected request location value")
        return {
            "message": "view_location",
            "data": {"command": key, "issued_at": int(time()), "value": value},
        }
    if key in VOLUMES or key == "brightness":
        if (
            type(value) not in (int, float)
            or not 0 <= value <= 100
            or value != int(value)
        ):
            raise ValueError("Expected a whole percentage")
        fields["value"] = int(value)
        if key in VOLUMES:
            command = "volume"
            fields["channel"] = key.removeprefix("volume_")
    elif key in (
        PROTECTION,
        "keep_awake",
        "browser_recovery",
        "view_overnight",
    ) and isinstance(value, bool):
        if key == "view_overnight":
            command = "overnight_on" if value else "overnight_off"
        else:
            fields["value"] = int(value)
    elif key == "saver_minutes" and value in DELAYS:
        fields["value"] = int(value)
    elif key == "screen_content" and value in SCREENS:
        command = SCREENS[value]
    elif key == "view_channel" and value in CHANNELS:
        command = CHANNELS[value]
    elif value is None and key in FINDER:
        return {"message": f"view_{key}"}
    elif value is not None or key not in MAINTENANCE | {
        "reboot",
        "check_update",
        "update_view",
    }:
        raise ValueError("Unsupported View command or value")
    return {
        "message": "view_maintenance",
        "data": {
            "command": command,
            "request_id": uuid4().hex,
            "issued_at": int(time()),
            **fields,
        },
    }
