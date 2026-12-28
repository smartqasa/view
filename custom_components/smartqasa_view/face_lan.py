"""Encrypted face messages for a signed, direct local View session."""

import base64
import json
from secrets import token_bytes

from cryptography.exceptions import InvalidSignature, InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import app_lan

FEATURE = "faces_lan_v1"
PREFIX = "smartqasa_view/v1:faces:"


class LocalFaces:
    """One server key per open socket, one derived key per signed request."""

    def __init__(self, device_key, nonce, install):
        self._device = device_key
        self._secret = ec.generate_private_key(ec.SECP256R1())
        self._public = app_lan.public_key(self._secret)
        self._binding = f"{nonce}:{install}:{self._public}"
        self._salt = bytes.fromhex(nonce)
        self._last_id = 0

    def offer(self, signer):
        message = f"{PREFIX}server:{self._binding}".encode()
        proof = signer.sign(message, ec.ECDSA(hashes.SHA256()))
        return {
            "faces_key": self._public,
            "faces_signature": base64.b64encode(proof).decode("ascii"),
        }

    def open(self, msg):
        """Authenticate before parsing. Never retain a decrypted request on the session."""
        seq, key, signature, body = msg["id"], msg["key"], msg["signature"], msg["body"]
        if (
            type(seq) is not int
            or not self._last_id < seq <= 9007199254740991
            or not all(isinstance(s, str) for s in (key, signature, body))
            or len(key) != 124
            or len(signature) > 100
            or not 40 <= len(body) <= 16384
        ):
            raise PermissionError
        info = f"{PREFIX}client:{self._binding}:{key}:{seq}".encode()
        try:
            self._device.verify(
                base64.b64decode(signature, validate=True),
                info,
                ec.ECDSA(hashes.SHA256()),
            )
            der = base64.b64decode(key, validate=True)
            peer = serialization.load_der_public_key(der)
            if (
                not isinstance(peer, ec.EllipticCurvePublicKey)
                or not isinstance(peer.curve, ec.SECP256R1)
                or peer.public_bytes(
                    serialization.Encoding.DER,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
                != der
            ):
                raise PermissionError
            shared = self._secret.exchange(ec.ECDH(), peer)
            cipher = AESGCM(
                HKDF(
                    algorithm=hashes.SHA256(), length=32, salt=self._salt, info=info
                ).derive(shared)
            )
            raw = base64.b64decode(body, validate=True)
            plain = cipher.decrypt(raw[:12], raw[12:], info + b":request")
        except (ValueError, InvalidSignature, InvalidTag, UnsupportedAlgorithm) as err:
            raise PermissionError from err
        self._last_id = seq
        fields = json.loads(
            plain.decode("utf-8"), object_pairs_hook=app_lan.unique_fields
        )
        if not isinstance(fields, dict) or fields.keys() & {"id", "type"}:
            raise ValueError

        def reply(result):
            nonce = token_bytes(12)
            data = json.dumps(result, separators=(",", ":"), allow_nan=False).encode()
            packet = nonce + cipher.encrypt(nonce, data, info + b":reply")
            return {"body": base64.b64encode(packet).decode("ascii")}

        return fields, reply
