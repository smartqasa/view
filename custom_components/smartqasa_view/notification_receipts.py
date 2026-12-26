"""One-time, authenticated notification callbacks. Never retain titles, text or images."""

from dataclasses import dataclass

import probatio as p
from homeassistant.components import websocket_api as ws
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .notification_data import STOP_TTS
from .transport import PREFIX, RECEIPT_SECONDS, fleet_for

MAX_AGE = 24 * 60 * 60
STATUS_AGE = 120
MAX_DELIVERIES = 128  # per registration
SUCCESS = {
    "TTS": "speech_requested",
    STOP_TTS: "speech_stopped",
    "remove_channel": "channel_removed",
    "clear_notification": "cleared",
}


@dataclass(slots=True, repr=False)
class Delivery:
    order: int
    device_id: str
    tag: str | None
    channel: str | None
    actions: dict[str, bool]
    confirmation: bool
    status: str | None
    sent: float
    deadline: float
    test: bool = False
    confirmed: bool = False
    dismissible: bool = False

    def consume(self):
        # A single interaction wins, even if another callback is already in flight.
        self.actions.clear()
        self.dismissible = False

    def metadata(self):
        data = {"device_id": self.device_id}
        if self.tag:
            data["tag"] = self.tag
        if self.channel:
            data["channel"] = self.channel
        return data


class Notifications:
    def __init__(self):
        self.deliveries: dict[str, dict[str, Delivery]] = {}

    def prune(self, fleet):
        now = fleet.hass.loop.time()
        for install, sent in list(self.deliveries.items()):
            entity = fleet.entities.get(f"{install}_notify")
            if entity and entity.linked:
                for receipt, item in list(sent.items()):
                    if not item.confirmed:
                        stale = now >= item.sent + RECEIPT_SECONDS
                    else:
                        interactive = item.actions or (
                            item.dismissible and item.status is None
                        )
                        stale = (not interactive or now >= item.deadline) and (
                            not item.status or now >= item.sent + STATUS_AGE
                        )
                    if stale or item.device_id != entity.device_id:
                        del sent[receipt]
                if sent:
                    continue
            del self.deliveries[install]

    def add(self, session, receipt, event):
        data = event["data"]
        tag = data.get("tag")
        channel = data.get("channel")
        remove = event["message"] == "remove_channel"
        sent = self.deliveries.setdefault(session.install_id, {})
        # Supersede even a pending delivery before an out-of-order confirm can
        # redisplay it or authorize a button on the previous notification.
        for earlier, item in list(sent.items()):
            if (tag and item.tag == tag) or (remove and item.channel == channel):
                del sent[earlier]
                if pending := session.pending.pop(earlier, None):
                    pending[1].cancel()
        if len(sent) >= MAX_DELIVERIES:
            del sent[next(iter(sent))]
        now = session.fleet.hass.loop.time()
        sent[receipt] = Delivery(
            order=session.order,
            test=session.pending[receipt][0] == "test_notification",
            dismissible=session.notifications_v2 and event.get("formatted") is True,
            device_id=session.device_id,
            tag=tag,
            channel=channel,
            actions={
                button["action"]: button["action"] == "REPLY"
                or button.get("behavior") == "textInput"
                for button in data.get("actions", ())
                if button["action"] != "URI"
            },
            confirmation=data.get("confirmation", False),
            status="command_accepted"
            if event.get("device_command") is True
            else SUCCESS.get(event["message"], "posted"),
            sent=now,
            deadline=now + min(data.get("timeout") or MAX_AGE, MAX_AGE),
        )

    def confirm(self, session, msg):
        item = self.deliveries.get(session.install_id, {}).get(msg["confirm_id"])
        if not item or session.order != item.order:
            return  # Plain messages without negotiated feedback have no receipt.
        item.confirmed = True
        if item.confirmation:
            session.fleet.hass.bus.async_fire(
                "mobile_app_notification_received",
                item.metadata(),
                context=session.connection.context(msg),
            )

    def respond(self, session, msg):
        fleet = session.fleet
        now = fleet.hass.loop.time()
        item = self.deliveries.get(session.install_id, {}).get(msg["confirm_id"])
        entity = fleet.entities.get(f"{session.install_id}_notify")
        if (
            not item
            or not item.confirmed
            or item.device_id != session.device_id
            or not entity
            or not entity.linked
            or fleet.channels.get(session.install_id) is not session
            or not session.notifications
            or not session.valid()
        ):
            return False
        data = item.metadata()
        if "status" in msg:
            status = msg["status"]
            current = (
                session.notification_feedback
                and session.notifications_since is not None
                and item.sent >= session.notifications_since
            )
            if item.test:
                button = fleet.entities.get(f"{session.install_id}_test_notification")
                if not current or not button or not button.linked:
                    return False
            if (
                not item.status
                or session.order != item.order
                or now >= item.sent + STATUS_AGE
                or (
                    status not in {item.status, "blocked", "failed"}
                    and not (
                        item.status == "command_accepted" and status == "unsupported"
                    )
                )
            ):
                return False
            item.status = None
            if status != "posted":
                item.consume()
            elif current:
                # Receipt time at HA, never a claim that the person saw the message.
                session.last_notification = dt_util.utcnow()
                fleet.schedule(install=session.install_id)
            data["status"] = status
            name = "smartqasa_view_notification_status"
        elif msg["type"] == PREFIX + "notification_cleared":
            # Only an originally negotiated notification Android reported as posted.
            if (
                not session.notifications_v2
                or not item.dismissible
                or item.status is not None
                or now >= item.deadline
            ):
                return False
            item.consume()
            name = "mobile_app_notification_cleared"
        else:
            action = msg["action"]
            if now >= item.deadline or action not in item.actions:
                return False
            if item.actions[action] != ("reply_text" in msg):
                return False
            if "reply_text" in msg:
                reply = msg["reply_text"]
                if not reply.strip() or len(reply) > 4000 or "\0" in reply:
                    return False
                data["reply_text"] = reply
            item.consume()
            data["action"] = action
            name = "mobile_app_notification_action"
        fleet.hass.bus.async_fire(name, data, context=session.connection.context(msg))
        return True


def feedback(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    session = fleet.sessions.get(connection)
    if session and fleet.notifications.respond(session, msg):
        connection.send_result(msg["id"])
    else:
        connection.send_error(
            msg["id"], "not_authorized", "No matching View notification."
        )


@callback
@ws.websocket_command(
    {
        "type": PREFIX + "notification_action",
        "confirm_id": str,
        "action": str,
        p.Optional("reply_text"): str,
    }
)
def notification_action(hass, connection, msg):
    feedback(hass, connection, msg)


@callback
@ws.websocket_command(
    {"type": PREFIX + "notification_status", "confirm_id": str, "status": str}
)
def notification_status(hass, connection, msg):
    feedback(hass, connection, msg)


@callback
@ws.websocket_command({"type": PREFIX + "notification_cleared", "confirm_id": str})
def notification_cleared(hass, connection, msg):
    feedback(hass, connection, msg)
