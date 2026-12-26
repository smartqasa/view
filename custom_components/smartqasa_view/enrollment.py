"""One signed, revisioned catalog for all tablet enrollment screens."""

import asyncio
import json
import logging
import re
from base64 import b64decode
from datetime import datetime, timedelta
from hashlib import sha256

import probatio as p
from aiohttp import ClientError
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from homeassistant.components import websocket_api as ws
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .controls import DOMAIN
from .transport import PREFIX, fleet_for

_LOGGER = logging.getLogger(__name__)
FEED = "https://raw.githubusercontent.com/smartqasa/view-android/main/updates/enrollment.json"
KEY = Ed25519PublicKey.from_public_bytes(
    bytes.fromhex("0cb3005c3c44600d2aff604e3eb0fdec85e81097ab369c876a132d55825bf9b6")
)
SIGNER = "84e531b7a2dc74ad9bbac7ae660b55dea091b4d6eec04b55e468b442ea0b52e8"
ADMIN = "com.smartqasa.view/com.smartqasa.view.mobile.ViewAdmin"
DOWNLOAD = "https://github.com/smartqasa/view-android/releases/download"
CHANNELS = ("stable", "beta")
LIMIT = 192 * 1024


def _check_release(channel, item):
    if (
        not isinstance(item, dict)
        or type(item.get("code")) is not int
        or item["code"] <= 0
    ):
        raise ValueError("Missing build code")
    if item.keys() == {"code", "withdrawn"} and item["withdrawn"] is True:
        return
    version = item["version"]
    suffix = "" if channel == "stable" else r"-beta\.\d+"
    if not (
        item.keys()
        == {
            "version",
            "code",
            "size",
            "apk_url",
            "apk_sha256",
            "signer",
            "admin",
            "qr_sha256",
            "png",
        }
        and re.fullmatch(r"\d+\.\d+\.\d+" + suffix, version)
        and item["apk_url"] == f"{DOWNLOAD}/v{version}/View-Android-{version}.apk"
        and type(item["size"]) is int
        and 0 < item["size"] <= 128 * 1024 * 1024
        and re.fullmatch("[a-f0-9]{64}", item["apk_sha256"])
        and item["signer"] == SIGNER
        and item["admin"] == ADMIN
    ):
        raise ValueError("Unexpected Android enrollment metadata")
    # The release signer verifies the decoded QR against the signed APK before publication.
    png = b64decode(item["png"], validate=True)
    if not (
        png.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
        and 0 < int.from_bytes(png[16:20], "big") <= 2048
        and png[16:20] == png[20:24]
        and len(png) <= 65536
        and sha256(png).hexdigest() == item["qr_sha256"]
    ):
        raise ValueError("Unexpected enrollment image")


def verify(envelope, previous=None):
    if not isinstance(envelope, dict) or envelope.keys() != {"payload", "signature"}:
        raise ValueError("Invalid enrollment envelope")
    payload = envelope["payload"]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    KEY.verify(b64decode(envelope["signature"], validate=True), encoded)
    if not (
        isinstance(payload, dict)
        and payload.keys() == {"schema", "revision", "channels"}
        and type(payload["schema"]) is int
        and payload["schema"] == 1
        and type(payload["revision"]) is int
        and payload["revision"] > 0
        and isinstance(payload["channels"], dict)
        and payload["channels"].keys() == set(CHANNELS)
    ):
        raise ValueError("Unsupported enrollment schema")
    if previous and payload != previous and payload["revision"] <= previous["revision"]:
        raise ValueError("Invalid catalog revision")
    for channel, item in payload["channels"].items():
        _check_release(channel, item)
        if previous:
            old = previous["channels"][channel]
            if item["code"] < old["code"] or (
                item["code"] == old["code"]
                and item != old
                and not item.get("withdrawn")
            ):
                raise ValueError("Release rollback or replacement")
    return payload


async def _download(hass):
    async with asyncio.timeout(6):
        async with async_get_clientsession(hass).get(
            FEED, allow_redirects=False
        ) as response:
            if response.status != 200:
                raise ValueError("Enrollment feed unavailable")
            data = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                data.extend(chunk)
                if len(data) > LIMIT:
                    raise ValueError("Enrollment feed too large")
            return json.loads(data)


class Enrollment:
    """Cache both channels atomically. Always recheck the signature after restart."""

    def __init__(self, hass):
        self.hass = hass
        self.store = Store(hass, 1, DOMAIN + ".enrollment", atomic_writes=True)
        self.catalog = None
        self.verified_at = None
        self._lock = asyncio.Lock()

    async def setup(self, entry):
        try:
            saved = await self.store.async_load()
            if saved:
                catalog = verify(saved["envelope"])
                timestamp = datetime.fromisoformat(saved["verified_at"])
                if timestamp.tzinfo is not None:
                    self.catalog, self.verified_at = catalog, timestamp
        except (ValueError, TypeError, InvalidSignature, KeyError, RecursionError):
            _LOGGER.warning("Ignoring invalid View enrollment cache")
        # Network access never delays registration or Home Assistant startup.
        entry.async_on_unload(async_call_later(self.hass, 30, self.refresh))
        entry.async_on_unload(
            async_track_time_interval(self.hass, self.refresh, timedelta(hours=6))
        )

    async def refresh(self, _now=None):
        async with self._lock:
            try:
                envelope = await _download(self.hass)
                catalog = verify(envelope, self.catalog)
            except (
                ClientError,
                TimeoutError,
                OSError,
                ValueError,
                TypeError,
                InvalidSignature,
                KeyError,
                RecursionError,
            ) as error:
                _LOGGER.debug(
                    "Could not refresh View enrollment (%s)", type(error).__name__
                )
                return False
            self.catalog = catalog
            self.verified_at = dt_util.utcnow()
            await self.store.async_save(
                {"envelope": envelope, "verified_at": self.verified_at.isoformat()}
            )
            return True


@ws.websocket_command(
    {
        "type": PREFIX + "provision_tablet",
        p.Optional("channel", default="stable"): p.In(CHANNELS),
    }
)
@ws.require_admin
@ws.async_response
async def provision_tablet(hass, connection, msg):
    if not (fleet := fleet_for(hass, connection, msg)):
        return
    service = fleet.enrollment
    fresh = await service.refresh()
    if not connection.user.is_admin or not connection.user.is_active or fleet._stopped:
        connection.send_error(
            msg["id"], "unauthorized", "Reopen View as an administrator."
        )
        return
    channel = msg["channel"]
    if (
        not service.catalog
        or not timedelta()
        <= dt_util.utcnow() - service.verified_at
        <= timedelta(days=30)
    ):
        connection.send_error(
            msg["id"], "enrollment_unavailable", "Reconnect and retry enrollment."
        )
        return
    item = service.catalog["channels"][channel]
    if item.get("withdrawn"):
        connection.send_error(
            msg["id"], "enrollment_withdrawn", "This installer was withdrawn."
        )
        return
    connection.send_result(
        msg["id"],
        {
            "version": item["version"],
            "channel": channel,
            "image": "data:image/png;base64," + item["png"],
            "cached": not fresh,
            "verified_at": service.verified_at.isoformat(),
        },
    )
