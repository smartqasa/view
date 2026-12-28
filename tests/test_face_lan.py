"""Exercise the local face wire format independently over real loopback HA."""

import json
import logging
from base64 import b64decode, b64encode
from secrets import token_bytes

import pytest
from conftest import Client
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from test_face_profiles import PEOPLE, REQUEST
from test_faces import kiosk, setup_people
from test_managed import account, denied, result

pytestmark = pytest.mark.asyncio


async def negotiate(device):
    await device.connect()
    challenge = result(await device.send("challenge"))
    assert "faces_lan_v1" in challenge["features"]
    assert "faces_v1" not in challenge["features"]
    nonce = challenge["nonce"]
    offer = result(
        await device.send("open", **device.proof(nonce), app_version="0.1.4")
    )
    binding = f"{nonce}:{device.install}:{offer['faces_key']}"
    home = serialization.load_der_public_key(b64decode(challenge["apps_key"]))
    home.verify(
        b64decode(offer["faces_signature"]),
        f"smartqasa_view/v1:faces:server:{binding}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    server = serialization.load_der_public_key(b64decode(offer["faces_key"]))
    assert isinstance(server.curve, ec.SECP256R1)

    def prepare(fields, *, signer=None, request_id=None):
        client = ec.generate_private_key(ec.SECP256R1())
        spki = client.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        key = b64encode(spki).decode()
        seq = request_id if request_id is not None else device.sequence + 1
        info = f"smartqasa_view/v1:faces:client:{binding}:{key}:{seq}".encode()
        signature = (signer or device.key).sign(info, ec.ECDSA(hashes.SHA256()))
        secret = HKDF(
            algorithm=hashes.SHA256(), length=32, salt=bytes.fromhex(nonce), info=info
        ).derive(client.exchange(ec.ECDH(), server))
        aead = AESGCM(secret)
        iv = token_bytes(12)
        request = json.dumps(fields).encode()
        body = iv + aead.encrypt(iv, request, info + b":request")

        def parse(response):
            outer = result(response)
            assert outer.keys() == {"body"}
            packet = b64decode(outer["body"], validate=True)
            assert packet[:12] != iv
            return json.loads(aead.decrypt(packet[:12], packet[12:], info + b":reply"))

        return {
            "key": key,
            "signature": b64encode(signature).decode(),
            "body": b64encode(body).decode(),
        }, parse

    return prepare


async def test_encrypted_messages_non_admin_registration_and_no_cleartext(lab, caplog):
    await setup_people(lab)
    caplog.set_level(
        logging.DEBUG, logger="homeassistant.components.websocket_api.http.connection"
    )
    _, token = await account(lab)
    device = await kiosk(lab, token)
    prepare = await negotiate(device)

    async def call(action, **kwargs):
        packet, parse = prepare({"action": action, **kwargs})
        response = await device.send("faces_lan", **packet)
        for secret in (PEOPLE[REQUEST["person_id"]], REQUEST["templates"][0]):
            assert secret not in str(packet) and secret not in str(response)
        return parse(response)

    assert not (await call("status"))["enabled"]
    assert await call("setting") == {
        "enabled": False,
        "remote_enabled": False,
        "household": True,
    }
    denied(await device.send("faces", action="enable"))
    enabled = await call("enable")
    assert enabled["enabled"]
    denied(await device.send("faces", action="status"))
    packet, _ = prepare(
        {"action": "enroll", "revision": enabled["revision"], **REQUEST, "name": "Alex"}
    )
    denied(await device.send("faces_lan", **packet), "invalid_format")
    saved = await call(
        "enroll", revision=enabled["revision"], household=True, **REQUEST
    )
    assert saved["profiles"][0]["name"] == PEOPLE[REQUEST["person_id"]]
    assert "household" not in saved["profiles"][0]
    packet, _ = prepare(
        {
            "action": "share",
            "profile_id": saved["profile_id"],
            "consent": True,
            "revision": saved["revision"],
        }
    )
    denied(await device.send("faces_lan", **packet), "invalid_format")
    gallery = await call("sync", model=REQUEST["model"])
    assert gallery["profiles"] == [
        {
            "id": saved["profile_id"],
            "initial": "A",
            "templates": REQUEST["templates"],
            "person_entity_id": "person.alex_sample",
        }
    ]
    assert "profiles" not in await call(
        "sync", model=REQUEST["model"], revision=gallery["revision"]
    )
    await call("delete", profile_id=saved["profile_id"])
    assert not (await call("sync", model=REQUEST["model"]))["profiles"]
    assert not (await call("disable"))["enabled"]
    for secret in (
        saved["profile_id"],
        PEOPLE[REQUEST["person_id"]],
        REQUEST["templates"][0],
    ):
        assert secret not in caplog.text


async def test_authenticated_binding_and_no_replay(lab):
    device = await kiosk(lab)
    prepare = await negotiate(device)
    enable = {"action": "enable"}
    foreign, _ = prepare(enable, signer=ec.generate_private_key(ec.SECP256R1()))
    denied(await device.send("faces_lan", **foreign))
    tampered, _ = prepare(enable)
    body = bytearray(b64decode(tampered["body"]))
    body[-1] ^= 1
    tampered["body"] = b64encode(body).decode()
    denied(await device.send("faces_lan", **tampered))
    wrong_id, _ = prepare(enable, request_id=device.sequence + 20)
    denied(await device.send("faces_lan", **wrong_id))
    malformed, _ = prepare({**enable, "id": 100})
    denied(await device.send("faces_lan", **malformed), "invalid_format")
    packet, parse = prepare({"action": "status"})
    assert not parse(await device.send("faces_lan", **packet))["enabled"]
    # Core already enforces increasing IDs. Check the envelope's independent guard too.
    session = next(
        s
        for s in lab.view.runtime_data.sessions.values()
        if s.faces_until and s.one_shot_until == 0
    )
    with pytest.raises(PermissionError):
        session.local_faces.open({**packet, "id": device.sequence})
    denied(await device.send("faces_lan", **packet))
    # Same account, same installation and matching sequence on another connection.
    old, _ = prepare(enable, request_id=3)
    fresh = await negotiate(device)
    denied(await device.send("faces_lan", **old))
    packet, parse = fresh({"action": "status"})
    assert not parse(await device.send("faces_lan", **packet))["enabled"]


async def test_no_offer_for_unreported_tablet_or_forwarded_http(lab):
    device = await lab.register("new")
    reply = result(await device.open())
    assert {"faces_key", "faces_signature"}.isdisjoint(reply)
    await device.subscribe()
    await device.report(display_mode="Kiosk")
    client = Client(lab, "ignored", "ignored", "ignored", device.key)
    client.ws = await lab.session.ws_connect("/api/websocket", headers={"Via": "proxy"})
    lab.sockets.append(client.ws)
    assert (await client.ws.receive_json())["type"] == "auth_required"
    await client.ws.send_json({"type": "auth", "access_token": client.token})
    assert (await client.ws.receive_json())["type"] == "auth_ok"
    client.sequence = 0
    challenge = result(await client.send("challenge"))
    assert "faces_lan_v1" not in challenge["features"]
    assert "faces_v1" not in challenge["features"]
    opened = result(
        await client.send(
            "open", **client.proof(challenge["nonce"]), app_version="0.1.4"
        )
    )
    assert {"faces_key", "faces_signature"}.isdisjoint(opened)
    denied(await client.send("faces_lan", key="", body="", signature=""))
    denied(await client.send("faces", action="enable"))
