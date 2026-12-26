"""An authorized press, a confirmed socket claim and one bounded binary reply."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from secrets import token_hex
from time import time

import probatio
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from PIL import Image

from .controls import CAPTURE, DOMAIN
from .entity import ViewEntity
from .image import DashboardImage
from .transport import Session, target

TIMEOUT = 30
COOLDOWN = 10
MAX_PENDING = 4
MAX_BYTES = 524288
MAX_EDGE = 1600
INVALID = "View returned an invalid dashboard image."
DECLINED = "View declined or could not capture the dashboard."
DISCONNECTED = "Dashboard capture cancelled. Check the connection and permissions."
EXPIRED = "Dashboard capture timed out. Check that View is open and opted in."


def validate_jpeg(data: bytes) -> bytes | None:
    """Decode within fixed bounds off the event loop. Never serve the input file."""
    if (
        len(data) > MAX_BYTES
        or not data.startswith(b"\xff\xd8\xff")
        or not data.endswith(b"\xff\xd9")
        or data.find(b"\xff\xd9") != len(data) - 2
    ):
        return None
    try:
        with Image.open(BytesIO(data), formats=("JPEG",)) as image:
            if (
                max(image.size) > MAX_EDGE
                or image.mode not in ("RGB", "L")
                or image.info.get("progressive")
                or "exif" in image.info
                or getattr(image, "n_frames", 1) != 1
            ):
                return None
            image.load()
            image.info.clear()
            # A detailed dashboard may already have been compressed to fit
            # the wire limit. Bound both the stored size and the work here.
            for quality in (88, 70, 45):
                with BytesIO() as output:
                    image.save(output, "JPEG", quality=quality)
                    if output.tell() <= MAX_BYTES:
                        return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    return None


def authorized(user: User, button: ViewEntity, image: DashboardImage) -> bool:
    """The operator presses a button. The device login merely answers it."""
    return (
        user.is_active
        and user.is_admin
        and not user.system_generated
        and user.permissions.check_entity(button.entity_id, POLICY_CONTROL)
        and user.permissions.check_entity(image.entity_id, POLICY_READ)
    )


@dataclass(slots=True, repr=False)
class Pending:
    """Transient request state. Never serialize this object or its contents."""

    button: ViewEntity
    image: DashboardImage
    operator: User
    source: ConfigSubentry
    channel: Session
    request_id: str
    deadline: float
    reply: asyncio.Future[tuple[bytes, datetime] | str]
    confirm_id: str | None = None
    socket: websocket_api.ActiveConnection | None = None
    unsubscribe: Callable[[], None] | None = None
    cancelled: bool = False
    confirmed: bool = False

    def valid(self) -> bool:
        """Revalidate at claim, upload and after decoding, including channel rotation."""
        button = self.button
        if (
            self.cancelled
            or button.hass.loop.time() >= self.deadline
            or not button.linked
            or not self.image.linked
            or self.image.row_id != button.row_id
            or self.image.device_id != button.device_id
            or not authorized(self.operator, button, self.image)
        ):
            return False
        try:
            source, channel = target(
                button.hass, button.entry, button.row_id, button.device_id, CAPTURE
            )
        except HomeAssistantError:
            return False
        return (
            source.unique_id == self.source.unique_id
            and channel is self.channel
            and (self.socket is None or self.socket is channel.connection)
        )

    def unbind(self) -> None:
        if self.unsubscribe is not None:
            self.unsubscribe()
            self.unsubscribe = None

    def cancel(self) -> None:
        self.cancelled = True
        self.unbind()
        if not self.reply.done():
            self.reply.set_result(DISCONNECTED)

    def claim(self, connection: websocket_api.ActiveConnection, msg: dict) -> int | None:
        if (
            self.socket is not None
            or self.reply.done()
            or not self.valid()
            or msg["confirm_id"] != self.confirm_id
            or not self.confirmed
            or connection is not self.channel.connection
        ):
            return None
        try:
            handler, self.unsubscribe = connection.async_register_binary_handler(self.receive)
        except RuntimeError:
            self.cancel()
            return None
        self.socket = connection
        return handler

    @callback
    def receive(
        self, hass: HomeAssistant, connection: websocket_api.ActiveConnection, data: bytes
    ) -> None:
        """The first frame consumes the handler, including a decline or malformed reply."""
        self.unbind()
        if self.reply.done():
            return
        if connection is not self.socket or not self.valid():
            self.cancel()
        elif len(data) > 32 + MAX_BYTES or not data.startswith(self.request_id.encode("ascii")):
            self.reply.set_result(INVALID)
        elif len(data) == 32:
            self.reply.set_result(DECLINED)
        else:
            self.reply.set_result((data[32:], dt_util.utcnow()))

    async def send(self) -> None:
        """No retries. A receipt must precede a separate successful claim."""

        push = {
            "message": "view_capture_dashboard",
            "data": {"request_id": self.request_id, "issued_at": int(time())},
        }
        self.confirm_id = self.channel.send(CAPTURE, push)
        try:
            async with asyncio.timeout_at(self.deadline):
                response = await self.reply
                if isinstance(response, str):
                    raise HomeAssistantError(response)
                raw, received = response
                jpeg = await self.button.hass.async_add_executor_job(validate_jpeg, raw)
                if not jpeg:
                    raise HomeAssistantError(INVALID)
                if not self.valid():
                    raise HomeAssistantError(DISCONNECTED)
                self.image.publish(self.source, jpeg, received)
        except TimeoutError:
            raise HomeAssistantError(EXPIRED) from None


@callback
@websocket_api.websocket_command(
    {
        probatio.Required("type"): "smartqasa_view/v1/capture_claim",
        probatio.Required("request_id"): str,
        probatio.Required("confirm_id"): str,
    }
)
def claim(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """A claim cannot create a request or nominate an upload destination."""
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, DOMAIN)
    if (
        entry
        and entry.state is ConfigEntryState.LOADED
        and len(msg["request_id"]) == 32
        and (pending := entry.runtime_data.captures.get(msg["request_id"]))
        and (handler := pending.claim(connection, msg))
    ):
        connection.send_result(msg["id"], {"handler_id": handler, "request_id": pending.request_id})
        return
    connection.send_error(msg["id"], "not_authorized", "No matching dashboard capture.")


async def request_capture(button: ViewEntity, image: DashboardImage, user: User) -> None:
    """Reserve one slot per device and bound concurrent uploads across the home."""
    fleet = button.entry.runtime_data
    if len(fleet.captures) >= MAX_PENDING or any(
        pending.button.source_id == button.source_id for pending in fleet.captures.values()
    ):
        raise HomeAssistantError("A dashboard capture is already in progress. Try again later.")
    source, channel = target(button.hass, button.entry, button.row_id, button.device_id, CAPTURE)
    pending = Pending(
        button,
        image,
        user,
        source,
        channel,
        token_hex(16),
        button.hass.loop.time() + TIMEOUT,
        button.hass.loop.create_future(),
    )
    if not pending.valid():
        raise HomeAssistantError(DISCONNECTED)
    fleet.captures[pending.request_id] = pending
    try:
        await pending.send()
    finally:
        fleet.captures.pop(pending.request_id, None)
        pending.cancel()
