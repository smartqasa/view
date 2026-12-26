"""Mutually signed app operations for an explicitly trusted local connection."""

import base64
import json
import logging
import re
from hashlib import sha256
from ipaddress import ip_address, ip_network

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .controls import DOMAIN

FEATURE = "managed_apps_lan_v1"
_NETWORKS = tuple(
    ip_network(value) for value in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)
_LOCAL_NAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+local")
_LOGGER = logging.getLogger(__name__)


def _private(host):
    address = ip_address(host)
    address = getattr(address, "ipv4_mapped", None) or address
    return address.is_loopback or any(address in subnet for subnet in _NETWORKS)


def direct_local(request):
    """Only plain direct LAN peers and local Host names. Never trust proxy hints."""
    if (
        request is None
        or request.scheme != "http"
        or any(
            header.lower() in {"forwarded", "via", "x-real-ip"}
            or header.lower().startswith("x-forwarded-")
            for header in request.headers
        )
    ):
        return False
    peer = request.transport.get_extra_info("peername") if request.transport else None
    try:
        if not peer or not _private(peer[0]) or not _private(request.remote):
            return False
        host = request.url.raw_host
        return bool(host and (host == "localhost" or _LOCAL_NAME.fullmatch(host) or _private(host)))
    except (TypeError, ValueError):
        return False


def key_store(hass, entry):
    return Store(hass, 1, f"{DOMAIN}.apps.{entry.entry_id}", private=True, atomic_writes=True)


async def load_signer(hass, entry):
    """Keep the home identity separate from config entries, diagnostics and devices."""
    store = key_store(hass, entry)
    try:
        stored = await store.async_load()
        if stored is None:
            key = ec.generate_private_key(ec.SECP256R1())
            encoded = key.private_bytes(
                serialization.Encoding.DER,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            await store.async_save({"key": base64.b64encode(encoded).decode("ascii")})
        else:
            key = serialization.load_der_private_key(
                base64.b64decode(stored["key"], validate=True), password=None
            )
            if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
                key.curve, ec.SECP256R1
            ):
                raise ValueError
        return key
    except (
        HomeAssistantError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        UnsupportedAlgorithm,
    ):
        _LOGGER.error("Local app management unavailable. Check the View signing key and storage")
        return None


def public_key(signer):
    return base64.b64encode(
        signer.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    ).decode("ascii")


def unique_fields(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError
    return obj


class LocalApps:
    """Bound to one authenticated WebSocket, installation and challenge."""

    def __init__(self, signer, device_key, nonce, installation):
        self._signer = signer
        self._device_key = device_key
        self._binding = f"{nonce}:{installation}:".encode("ascii")
        self._sequence = 0

    def verify(self, body, signature):
        # Verify the exact body, without reserializing client JSON or trusting the WS id.
        if len(body) > 8192 or len(signature) > 100:
            raise ValueError
        try:
            self._device_key.verify(
                base64.b64decode(signature, validate=True),
                b"smartqasa_view/v1:apps:request:" + self._binding + body.encode(),
                ec.ECDSA(hashes.SHA256()),
            )
        except (InvalidSignature, ValueError) as err:
            raise PermissionError from err
        packet = json.loads(body, object_pairs_hook=unique_fields)
        if (
            type(packet) is not dict
            or packet.keys() != {"seq", "nonce", "command", "fields"}
            or type(packet["seq"]) is not int
            or type(packet["nonce"]) is not str
            or not re.fullmatch("[0-9a-f]{32}", packet["nonce"])
            or type(packet["command"]) is not str
            or type(packet["fields"]) is not dict
        ):
            raise ValueError
        if not self._sequence < packet["seq"] <= 9007199254740991:
            raise PermissionError
        self._sequence = packet["seq"]
        return packet["command"], packet["fields"]

    def reply(self, request_body, result):
        body = json.dumps(result, separators=(",", ":"), allow_nan=False)
        digest = sha256(request_body.encode()).hexdigest().encode("ascii")
        signature = self._signer.sign(
            b"smartqasa_view/v1:apps:reply:" + self._binding + digest + b":" + body.encode(),
            ec.ECDSA(hashes.SHA256()),
        )
        return {"body": body, "signature": base64.b64encode(signature).decode("ascii")}
