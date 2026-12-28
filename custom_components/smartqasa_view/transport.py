"""Authenticated, installation-bound View WebSocket sessions, protocol v1."""

import base64
import unicodedata
from hashlib import sha256
from secrets import token_hex

import probatio as p
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from homeassistant.components import tag
from homeassistant.components import websocket_api as ws
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.http import current_request
from homeassistant.util import dt as dt_util

from . import app_lan, face_lan, tracking
from .controls import (
    CAPTURE,
    CONNECTION_DIAGNOSTICS,
    DOMAIN,
    FACE_CONTROL,
    IMAGE,
    KIOSK_MODE,
    POWER,
    PROTECTION,
    SENSOR_UPDATES,
    payload,
)
from .telemetry import STATUS_AGE, Batch, text

PREFIX = DOMAIN + "/v1/"
META = ("name", "manufacturer", "model", "platform", "os_version", "app_version")
RECEIPT_SECONDS = 10
MAX_PENDING = 16
PERMISSIONS = "device_permissions"
NOTIFICATIONS = "notifications_v1"
NOTIFICATIONS_V2 = "notifications_v2"
NOTIFICATION_COMMANDS = "notification_commands_v1"
NFC_TAGS = "nfc_tags_v1"
ANDROID_AUTO = "android_auto_v1"
CAMERA_POPUP = "camera_popup_v1"
INSTALLED_VERSION = "installed_app_version"
RETAIN_BATTERY = "retain_battery"
RETAIN_PHONE = "retain_phone_sensors"
PHONE_V2 = "phone_sensors_v2"
MANAGED_APKS = "managed_apks"


def read_permissions(value):
    """Only effective grants, never preferences, PINs or installation metadata."""
    if (
        not isinstance(value, dict)
        or value.keys() != {"finder", "reboot"}
        or any(type(granted) is not bool for granted in value.values())
    ):
        raise ValueError
    return frozenset(key for key, granted in value.items() if granted)


def fleet_for(hass, connection, msg):
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, DOMAIN)
    if not connection.user.is_active or connection.user.system_generated:
        connection.send_error(
            msg["id"], "not_authorized", "An active Home Assistant user is required."
        )
    elif not entry or entry.state is not ConfigEntryState.LOADED:
        connection.send_error(
            msg["id"], "unavailable", "Set up SmartQasa View in this home."
        )
    else:
        return entry.runtime_data
    return None


class Session:
    """An opened socket has one immutable target. No arbitrary push destinations."""

    def __init__(self, fleet, row, device, connection, msg, order):
        self.fleet = fleet
        self.row_id = row.subentry_id
        self.device_id = device.id
        self.install_id = row.unique_id
        self.local_apps = None
        self.local_faces = None
        self.connection = connection
        self.order = order
        self.subscription = msg["id"]
        self.subscribed = msg["subscribe"]
        self.one_shot_until = (
            fleet.hass.loop.time() + 30
            if not self.subscribed
            and not msg["enroll"]
            and row.data["platform"] == "Android"
            else 0.0
        )
        self.camera_popup = msg.get(CAMERA_POPUP) is True
        self.faces_until = self.one_shot_until
        self.notification_commands = msg.get(NOTIFICATION_COMMANDS) is True
        self.opened = dt_util.utcnow()
        self.tracking = {}
        self.tracking_until = 0.0
        self.diagnostics = None
        self.diagnostics_until = 0.0
        self.notifications_since = None
        self.last_notification = None
        self.sensor_frequency = None
        self.sensor_background = False
        self.sensor_foreground = None
        self.sensor_until = 0.0
        self.admin_stamp = None
        batch = fleet.batches.get(self.install_id)
        self.phone_sensors = PHONE_V2 in msg
        self.phone_mode = self.phone_sensors or bool(
            batch and batch.values.get("display_mode") == "Phone"
        )
        self.reported = False
        self.grants = frozenset()
        self.grants_until = 0.0
        self.protection_stamp = None
        self.protection = None
        self.schedule_change = None
        self.face_state = None
        self.face_change = None
        self.pending = {}
        self.closed = False

    @property
    def permissions(self):
        if self.fleet.hass.loop.time() >= self.grants_until:
            return frozenset()
        return self.grants

    def set_permissions(self, grants):
        self.grants = grants
        self.grants_until = self.fleet.hass.loop.time() + STATUS_AGE.total_seconds()

    @property
    def live_diagnostics(self):
        if self.fleet.hass.loop.time() < self.diagnostics_until:
            return self.diagnostics
        return None

    @property
    def notification_feedback(self):
        diagnostics = self.live_diagnostics
        return bool(self.subscribed and diagnostics and diagnostics.notifications)

    def set_diagnostics(self, diagnostics):
        """A new grant cannot recover an old receipt after withdrawal or expiry."""
        now = self.fleet.hass.loop.time()
        if (
            not self.notification_feedback
            or not diagnostics
            or not diagnostics.notifications
        ):
            self.last_notification = None
            self.notifications_since = None
        self.diagnostics = diagnostics
        self.diagnostics_until = (
            now + STATUS_AGE.total_seconds() if diagnostics else 0.0
        )
        if self.notification_feedback and self.notifications_since is None:
            self.notifications_since = now

    def valid(self):
        user = self.connection.user
        row = self.fleet.entry.subentries.get(self.row_id)
        device = self.fleet.device(row)
        return bool(
            not self.closed
            and user.is_active
            and not user.system_generated
            and self.fleet.entry.state is ConfigEntryState.LOADED
            and self.fleet.sessions.get(self.connection) is self
            and device
            and not device.disabled
            and device.id == self.device_id
            and row.unique_id == self.install_id
            and row.data["owner"] == user.id
        )

    @callback
    def close(self, reason=None):
        if self.closed:
            return
        self.closed = True
        self.local_faces = None
        self.set_diagnostics(None)
        self.fleet.managed.detach(self)
        self.grants = frozenset()
        self.fleet.sessions.pop(self.connection, None)
        if self.fleet.channels.get(self.install_id) is self:
            del self.fleet.channels[self.install_id]
            if image := self.fleet.entities.get(f"{self.install_id}_{IMAGE}"):
                image.clear()
        if self.schedule_change:
            self.schedule_change.finish(False)
        if self.face_change and not self.face_change[1].done():
            self.face_change[1].set_result(False)
        if self.protection:
            self.protection.finish(False)
        for _, timer, _ in self.pending.values():
            timer.cancel()
        self.pending.clear()
        for pending in list(self.fleet.captures.values()):
            if pending.channel is self:
                pending.cancel()
        if reason:
            self.connection.subscriptions.pop(self.subscription, None)
            self.connection.send_event(self.subscription, {"kind": reason})
        self.fleet.schedule()

    def _expire(self, receipt):
        self.pending.pop(receipt, None)
        if self.schedule_change and self.schedule_change.receipt == receipt:
            self.schedule_change.finish(False)
        if self.protection and self.protection.receipt == receipt:
            self.protection.finish(False)
        for pending in list(self.fleet.captures.values()):
            if pending.channel is self and pending.confirm_id == receipt:
                pending.cancel()

    def send(self, key, event, *, access=None):
        if len(self.pending) >= MAX_PENDING or not self.valid() or not self.subscribed:
            raise HomeAssistantError(
                "View is offline or has too many unconfirmed requests."
            )
        receipt = token_hex(16)
        timer = self.fleet.hass.loop.call_later(RECEIPT_SECONDS, self._expire, receipt)
        self.pending[receipt] = (key, timer, access)
        kind = "notification" if key in ("notify", "test_notification") else "command"
        self.connection.send_event(
            self.subscription, {**event, "kind": kind, "hass_confirm_id": receipt}
        )
        return receipt

    async def confirm(self, msg):
        receipt = msg["confirm_id"]
        if not (item := self.pending.pop(receipt, None)):
            return False
        key, timer, access = item
        timer.cancel()
        change = self.protection if key == PROTECTION else None
        user_id = (
            change.user_id if change else access.context.user_id if access else None
        )
        user = await self.fleet.hass.auth.async_get_user(user_id) if user_id else None
        try:
            if access:
                access.check(self, user)
            _, channel = target(
                self.fleet.hass, self.fleet.entry, self.row_id, self.device_id, key
            )
        except HomeAssistantError:
            channel = None
        valid = channel is self and self.fleet.hass.loop.time() < timer.when()
        if change:
            if valid and change.authorize(user, msg):
                return True
            change.finish(False)
            return False
        if not valid or key == PROTECTION or "request_id" in msg or "value" in msg:
            if self.schedule_change and self.schedule_change.receipt == receipt:
                self.schedule_change.finish(False)
            return False
        if key in ("notify", "test_notification"):
            self.fleet.notifications.confirm(self, msg)
            return True
        if key == "view_overnight":
            if not self.schedule_change or self.schedule_change.receipt != receipt:
                return False
            self.schedule_change.confirmed = True
            return True
        for pending in list(self.fleet.captures.values()):
            if pending.channel is self and pending.confirm_id == receipt:
                if not pending.valid():
                    return False
                pending.confirmed = True
                return True
        return key != CAPTURE


def target(hass, entry, row_id, device_id, key):
    row = entry.subentries.get(row_id)
    if entry.state is not ConfigEntryState.LOADED or not row:
        raise HomeAssistantError("View registration no longer active.")
    fleet = entry.runtime_data
    channel = fleet.channels.get(row.unique_id)
    entity = fleet.entities.get(f"{row.unique_id}_{key}")
    if (
        not entity
        or not entity.linked
        or not channel
        or channel.device_id != device_id
        or channel.row_id != row_id
        or not channel.valid()
    ):
        raise HomeAssistantError("This View device is not connected.")
    report = fleet.report(row)
    if key == PROTECTION and not report.allows(key):
        raise HomeAssistantError(
            "Enable Remote Kiosk Mode and open the View dashboard on this tablet."
        )
    if not report.allows(key) or (key == "update_view" and not report.has_update):
        raise HomeAssistantError("Check View permissions and the latest device report.")
    return row, channel


def request(hass, entry, row_id, device_id, key, value):
    if key == PROTECTION:
        raise HomeAssistantError(
            "Use the Kiosk Mode switch directly as an administrator."
        )
    row, channel = target(hass, entry, row_id, device_id, key)
    if key == "screen_content":
        report = channel.fleet.report(row)
        if value == "Screensaver" and report.values.get(key) == value:
            # The Portal saver is display-only. Re-selecting it does nothing.
            return
        if value not in POWER:
            raise HomeAssistantError(
                "This tablet does not support that display action."
            )
    try:
        message = payload(key, value)
    except ValueError as err:
        raise HomeAssistantError(str(err)) from err
    channel.send(key, message)


@callback
@ws.websocket_command({"type": PREFIX + "challenge"})
def challenge(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    if connection in fleet.sessions or len(fleet.challenges) >= 256:
        connection.send_error(
            msg["id"], "unavailable", "Use a fresh connection and retry later."
        )
        return
    if old := fleet.challenges.pop(connection, None):
        old[1].cancel()
    nonce = token_hex(32)
    timer = hass.loop.call_later(30, fleet.challenges.pop, connection, None)
    # Order by challenge issuance so a delayed open cannot supersede a newer proof.
    fleet.challenges[connection] = (nonce, timer, next(fleet.challenge_order))
    features = [
        PERMISSIONS,
        INSTALLED_VERSION,
        RETAIN_BATTERY,
        MANAGED_APKS,
        "managed_app_removal",
        NOTIFICATIONS,
        NOTIFICATIONS_V2,
        NOTIFICATION_COMMANDS,
        SENSOR_UPDATES,
        CONNECTION_DIAGNOSTICS,
        NFC_TAGS,
        ANDROID_AUTO,
        CAMERA_POPUP,
    ]
    features.extend((PHONE_V2, tracking.FEATURE))
    request = current_request.get()
    if request is not None and request.scheme == "https" and fleet.faces.data is not None:
        features.append("faces_v1")
    result = {"nonce": nonce, "features": features, "suite": fleet.suite}
    if fleet.app_signer and app_lan.direct_local(current_request.get()):
        features.append(app_lan.FEATURE)
        if fleet.faces.data is not None:
            features.append(face_lan.FEATURE)
        result["apps_key"] = app_lan.public_key(fleet.app_signer)
    if "faces_v1" in features or face_lan.FEATURE in features:
        features.append(FACE_CONTROL)
    connection.send_result(msg["id"], result)


def verify(msg, nonce):
    # Only the fixed-length SubjectPublicKeyInfo representation of a P-256 public key.
    if len(msg["public_key"]) != 124 or len(msg["signature"]) > 100:
        raise ValueError
    der = base64.b64decode(msg["public_key"], validate=True)
    signature = base64.b64decode(msg["signature"], validate=True)
    key = serialization.load_der_public_key(der)
    if (
        not isinstance(key, ec.EllipticCurvePublicKey)
        or not isinstance(key.curve, ec.SECP256R1)
        or key.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        != der
    ):
        raise ValueError
    purpose = "enroll" if msg["enroll"] else "open"
    key.verify(
        signature,
        f"smartqasa_view/v1:{nonce}:{purpose}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    return sha256(der).hexdigest(), key


@callback
@ws.websocket_command(
    {
        "type": PREFIX + "open",
        "public_key": str,
        "signature": str,
        "enroll": bool,
        "subscribe": bool,
        p.Optional("permissions"): object,
        p.Optional(PHONE_V2): object,
        p.Optional(CAMERA_POPUP): object,
        p.Optional(NOTIFICATIONS): object,
        p.Optional(NOTIFICATIONS_V2): object,
        p.Optional(NOTIFICATION_COMMANDS): object,
        **{p.Optional(key): str for key in META},
    }
)
def open_session(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    challenge = fleet.challenges.pop(connection, None)
    try:
        if not challenge or connection in fleet.sessions:
            raise ValueError
        nonce, timer, order = challenge
        timer.cancel()
        if hass.loop.time() >= timer.when():
            raise ValueError
        install, device_key = verify(msg, nonce)
        if msg["subscribe"] and msg["enroll"]:
            raise ValueError
        if msg["subscribe"]:
            grants = read_permissions(msg.get("permissions"))
            if msg.get(NOTIFICATIONS) is not True or msg.get(NOTIFICATIONS_V2) is not True:
                raise ValueError
        elif msg.keys() & {"permissions", NOTIFICATIONS, NOTIFICATIONS_V2, NOTIFICATION_COMMANDS}:
            raise ValueError
        if NOTIFICATION_COMMANDS in msg and msg[NOTIFICATION_COMMANDS] is not True:
            raise ValueError
        if CAMERA_POPUP in msg and (
            msg[CAMERA_POPUP] is not True
            or not msg["subscribe"]
            or msg["enroll"]
            or PHONE_V2 in msg
        ):
            raise ValueError
        if PHONE_V2 in msg and (
            msg[PHONE_V2] is not True or not msg["subscribe"] or msg["enroll"]
        ):
            raise ValueError
        version = text(msg.get("app_version"))
        if msg["enroll"]:
            metadata = {key: text(msg.get(key)) for key in META}
            if metadata["platform"] not in ("Android", "iOS"):
                raise ValueError
        elif msg.keys() & (set(META) - {"app_version"}):
            raise ValueError
    except (ValueError, InvalidSignature, UnsupportedAlgorithm):
        connection.send_error(
            msg["id"], "not_authorized", "Invalid View enrollment or proof."
        )
        return
    row = fleet.row(install)
    if not row:
        if install in fleet.entry.data.get("issued", ()):
            connection.send_error(
                msg["id"], "revoked", "This installation has been removed."
            )
            return
        if not msg["enroll"]:
            connection.send_error(
                msg["id"], "not_registered", "Enroll this installation in View."
            )
            return
        row = fleet.enroll(install, connection.user.id, metadata)
    device = fleet.device(row)
    if row.data["owner"] != connection.user.id or not device or device.disabled:
        connection.send_error(
            msg["id"], "not_authorized", "This View registration is unavailable."
        )
        return
    data = dict(row.data)
    if (
        data["platform"] != "Android"
        and msg.keys() & {PHONE_V2, NOTIFICATION_COMMANDS, CAMERA_POPUP}
    ) or (CAMERA_POPUP in msg and data.get("phone_personal")):
        connection.send_error(
            msg["id"], "not_authorized", "Unsupported Android features."
        )
        return
    if PHONE_V2 in msg:
        # Metadata only. No readings, eligibility to administer, or authorization.
        data["phone_personal"] = True
    if not msg["enroll"]:
        fleet.batches.setdefault(install, Batch()).record_version(data, order, version)
    if data != row.data:
        hass.config_entries.async_update_subentry(fleet.entry, row, data=data)
        row = fleet.entry.subentries[row.subentry_id]
    session = Session(fleet, row, device, connection, msg, order)
    if (
        session.subscribed
        and fleet.app_signer
        and app_lan.direct_local(current_request.get())
    ):
        session.local_apps = app_lan.LocalApps(
            fleet.app_signer, device_key, nonce, install
        )
    face_offer = {}
    if (
        session.one_shot_until
        and row.data.get("phone_personal") is False
        and fleet.app_signer
        and fleet.faces.data is not None
        and app_lan.direct_local(current_request.get())
    ):
        session.local_faces = face_lan.LocalFaces(device_key, nonce, install)
        face_offer = session.local_faces.offer(fleet.app_signer)
    if session.subscribed:
        session.set_permissions(grants)
        if old := fleet.channels.get(install):
            old.close("replaced")
        fleet.channels[install] = session
    fleet.sessions[connection] = session
    if session.subscribed:
        fleet.sync_optional(session, msg)
    connection.subscriptions[msg["id"]] = session.close
    connection.send_result(
        msg["id"],
        {
            "install_id": install,
            "device_id": device.id,
            "features": [PROTECTION, PERMISSIONS, KIOSK_MODE],
            **face_offer,
        },
    )
    fleet.schedule()


def take_android_session(hass, connection, msg):
    """Consume a fresh non-enrollment proof before validation or any await."""
    if not (fleet := fleet_for(hass, connection, msg)):
        return None
    session = fleet.sessions.get(connection)
    if (
        not session
        or not session.valid()
        or session.reported
        or hass.loop.time() >= session.one_shot_until
    ):
        connection.send_error(msg["id"], "not_authorized", "Open a fresh View session.")
        return None
    connection.subscriptions.pop(session.subscription, None)
    session.close()
    return session


@ws.websocket_command({"type": PREFIX + "scan_tag", "tag_id": str})
@ws.async_response
async def scan_tag(hass, connection, msg):
    """Consume one signed, fresh Android session for one standard HA tag scan."""
    if not (session := take_android_session(hass, connection, msg)):
        return
    value = msg["tag_id"]
    if (
        not 1 <= len(value) <= 128
        or value.strip() != value
        or value in {".", ".."}
        or any(c in "/\\?#%" or unicodedata.category(c) in {"Cc", "Cs"} for c in value)
    ):
        connection.send_error(
            msg["id"], "invalid_tag", "Invalid Home Assistant tag ID."
        )
        return
    try:
        await tag.async_scan_tag(
            hass, value, session.device_id, context=connection.context(msg)
        )
    except HomeAssistantError:
        connection.send_error(msg["id"], "unavailable", "Tag scanning is unavailable.")
        return
    connection.send_result(msg["id"])


@callback
@ws.websocket_command(
    {
        "type": PREFIX + "report",
        # Fleet.accept validates all supplied fields together. Even a malformed
        # replacement status must reach Fleet.accept to revoke prior access.
        p.Optional("status"): object,
        p.Optional(RETAIN_BATTERY): object,
        p.Optional(RETAIN_PHONE): object,
        p.Optional("location"): object,
        p.Optional(tracking.FEATURE): object,
        p.Optional(SENSOR_UPDATES): object,
        p.Optional(CONNECTION_DIAGNOSTICS): object,
        p.Optional(FACE_CONTROL): object,
        p.Optional("permissions"): object,
    }
)
def report_status(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    session = fleet.sessions.get(connection)
    if not session or not session.valid():
        connection.send_error(msg["id"], "not_authorized", "Open a View session first.")
        return
    try:
        fleet.accept(session, msg)
    except (ValueError, OverflowError):
        connection.send_error(
            msg["id"], "invalid_report", "Invalid or out-of-order View report."
        )
        return
    response = {}
    if session.tracking.get("zones") and tracking.FEATURE in msg:
        response.update(tracking.zone_config(hass, connection.user))
    if FACE_CONTROL in msg and (data := fleet.faces.data) is not None:
        # Recover a missed change on reconnect. This is a cue to check the
        # private setting, never authorization to turn on the camera.
        install = session.install_id
        if (
            session.face_state == "on" and install not in data["enabled"]
            or session.face_state == "off" and install in data.get("remote_enabled", ())
        ):
            response[FACE_CONTROL] = True
    connection.send_result(msg["id"], response or None)


@ws.websocket_command(
    {
        "type": PREFIX + "confirm",
        "confirm_id": str,
        p.Optional("request_id"): str,
        p.Optional("value"): int,
    }
)
@ws.async_response
async def confirm(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    session = fleet.sessions.get(connection)
    if session and session.valid() and await session.confirm(msg):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "not_authorized", "No matching View delivery.")
