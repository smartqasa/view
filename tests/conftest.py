"""Isolated Core, independent registrations and authenticated WebSockets."""

import asyncio
import json
import re
import sys
import time
from base64 import b64encode
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest
import pytest_asyncio
from aiohttp import ClientSession, TCPConnector
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from homeassistant import bootstrap, loader
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.config_entries import ConfigEntries, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from package_view import package

DOMAIN = "smartqasa_view"


@pytest.fixture(scope="session")
def release(tmp_path_factory):
    root = tmp_path_factory.mktemp("view")
    target = package(root)
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        assert json.loads(target.with_suffix(".inventory.json").read_text()) == {
            name: sha256(archive.read(name)).hexdigest() for name in archive.namelist()
        }
        assert all(
            name.startswith("custom_components/smartqasa_view/") and "__pycache__" not in name
            for name in archive.namelist()
        )
        archive.extractall(root)
    sys.path.insert(0, str(root))
    yield root
    sys.path.remove(str(root))


async def settle(hass):
    await asyncio.sleep(0)
    await hass.async_block_till_done()
    await asyncio.sleep(0)
    await hass.async_block_till_done()


class Client:
    """Real v1 client over an authenticated loopback HA WebSocket."""

    def __init__(self, lab, name, model, version, key=None):
        self.lab = lab
        self.token = lab.token
        self.metadata = {
            "name": name,
            "manufacturer": "Google",
            "model": model,
            "os_version": "17",
            "platform": "Android",
            "app_version": version,
        }
        self.key = key or ec.generate_private_key(ec.SECP256R1())
        self.public = self.key.public_key().public_bytes(
            Encoding.DER, PublicFormat.SubjectPublicKeyInfo
        )
        self.install = sha256(self.public).hexdigest()
        self.ws = None
        self.subscribed = False
        self.permissions = {"finder": True, "reboot": False}

    @property
    def row(self):
        return next(r for r in self.lab.view.subentries.values() if r.unique_id == self.install)

    @property
    def device(self):
        return dr.async_get(self.lab.hass).async_get_device_by_identifier(
            (DOMAIN, self.install), self.lab.view.entry_id
        )

    def entities(self):
        prefix = self.install + "_"
        return {
            item.unique_id.removeprefix(prefix): item.entity_id
            for item in er.async_entries_for_config_entry(
                er.async_get(self.lab.hass), self.lab.view.entry_id
            )
            if item.unique_id.startswith(prefix)
        }

    def controls(self):
        return {
            k: v
            for k, v in self.entities().items()
            if not k.startswith("diag_") and k not in ("notify", "tracker")
        }

    def state(self, key):
        return self.lab.hass.states.get(self.entities()[key])

    async def call(self, key, action, **kwargs):
        entity_id = self.entities()[key]
        await self.lab.hass.services.async_call(
            entity_id.split(".")[0], action, {"entity_id": entity_id, **kwargs}, blocking=True
        )

    async def disable(self, key):
        er.async_get(self.lab.hass).async_update_entity(
            self.entities()[key], disabled_by=er.RegistryEntryDisabler.USER
        )
        await settle(self.lab.hass)

    async def connect(self):
        self.ws = await self.lab.session.ws_connect("/api/websocket")
        self.lab.sockets.append(self.ws)
        assert (await self.ws.receive_json())["type"] == "auth_required"
        await self.ws.send_json({"type": "auth", "access_token": self.token})
        assert (await self.ws.receive_json())["type"] == "auth_ok"
        self.sequence = 0

    async def send(self, command, **data):
        """Send Android's current status contract. Use raw() for deliberate omissions."""
        if command == "report" and self.subscribed:
            if isinstance(data.get("status"), dict):
                data.setdefault("permissions", self.permissions)
            if (
                isinstance(grants := data.get("permissions"), dict)
                and set(grants) == {"finder", "reboot"}
                and all(type(value) is bool for value in grants.values())
            ):
                self.permissions = grants
        return await self.raw(command, **data)

    async def raw(self, command, **data):
        self.sequence += 1
        await self.ws.send_json(
            {"id": self.sequence, "type": "smartqasa_view/v1/" + command, **data}
        )
        response = await asyncio.wait_for(self.ws.receive_json(), 3)
        assert response["type"] == "result" and response["id"] == self.sequence, response.get(
            "error"
        )
        return response

    def proof(self, nonce, enroll=False, subscribe=False):
        mode = "enroll" if enroll else "open"
        signature = self.key.sign(
            f"smartqasa_view/v1:{nonce}:{mode}".encode(), ec.ECDSA(hashes.SHA256())
        )
        return dict(
            public_key=b64encode(self.public).decode(),
            signature=b64encode(signature).decode(),
            enroll=enroll,
            subscribe=subscribe,
            **(self.metadata if enroll else {}),
        )

    async def open(self, *, enroll=False, subscribe=False, **extras):
        await self.connect()
        challenge = await self.send("challenge")
        assert challenge["success"], challenge
        assert "device_permissions" in challenge["result"]["features"]
        if not enroll:
            extras.setdefault("app_version", self.metadata["app_version"])
        if subscribe:
            extras.setdefault("permissions", self.permissions)
            extras.setdefault("notifications_v1", True)
            extras.setdefault("notifications_v2", True)
        response = await self.send(
            "open", **self.proof(challenge["result"]["nonce"], enroll, subscribe), **extras
        )
        if response["success"]:
            self.subscribed = subscribe
            if subscribe:
                self.permissions = extras["permissions"]
            assert response["result"]["install_id"] == self.install
            assert set(response["result"]["features"]) == {"kiosk_protection", "device_permissions", "kiosk_mode"}
        await settle(self.lab.hass)
        return response

    async def subscribe(self, **extras):
        if self.ws and not self.ws.closed:
            await self.ws.close()
        result = await self.open(subscribe=True, **extras)
        assert result["success"], result

    async def report(self, **values):
        values.setdefault("last_check_in", dt_util.utcnow().isoformat())
        response = await self.send("report", status=values)
        assert response["success"], response
        await settle(self.lab.hass)

    async def receive_protection(self, desired):
        event = await asyncio.wait_for(self.ws.receive_json(), 3)
        assert event["id"] == 2 and event["type"] == "event"
        message = event["event"]
        assert set(message) == {"kind", "message", "data", "hass_confirm_id"}
        assert re.fullmatch("[0-9a-f]{32}", message["hass_confirm_id"])
        assert message["kind"] == "command" and message["message"] == "view_maintenance"
        data = message["data"]
        assert set(data) == {"command", "value", "request_id", "issued_at"}
        assert data["command"] == "kiosk_protection"
        assert type(data["value"]) is int and data["value"] == int(desired)
        assert re.fullmatch("[0-9a-f]{32}", data["request_id"])
        assert abs(time.time() - data["issued_at"]) < 5
        return {
            "confirm_id": message["hass_confirm_id"],
            "request_id": data["request_id"],
            "value": data["value"],
        }

    async def receipt(self, kind="command"):
        event = await asyncio.wait_for(self.ws.receive_json(), 2)
        assert event["id"] == 2 and event["type"] == "event"
        message = event["event"]
        assert message.pop("kind") == kind
        await self.confirm(message.pop("hass_confirm_id"))
        return message

    async def confirm(self, confirm_id):
        result = await self.send("confirm", confirm_id=confirm_id)
        assert result["success"], result

    async def claim(self, message, **overrides):
        return await self.send(
            "capture_claim",
            **{
                "request_id": message["data"]["request_id"],
                "confirm_id": message["hass_confirm_id"],
                **overrides,
            },
        )

    async def send_frame(self, result, jpeg=b""):
        header = bytes([result["handler_id"]]) + result["request_id"].encode("ascii")
        await self.ws.send_bytes(header + jpeg)


class Lab:
    view = None

    def __init__(self, hass, session, token):
        self.hass = hass
        self.session = session
        self.token = token
        self.sockets = []

    async def setup(self):
        flows = self.hass.config_entries.flow
        form = await flows.async_init(DOMAIN, context={"source": "user"})
        result = await flows.async_configure(form["flow_id"], {})
        await settle(self.hass)
        self.view = result["result"]
        assert self.view.state is ConfigEntryState.LOADED

    async def register(
        self, label, *, name="Office", version="Demo", model="Pixel Tablet", key=None
    ):
        """The label identifies the test case. Only the key determines wire identity."""
        if self.view is None:
            await self.setup()
        client = Client(self, name, model, version, key)
        result = await client.open(enroll=True)
        assert result["success"], result
        return client


@asynccontextmanager
async def run_core(release, tmp_path: Path, unused_tcp_port, *, tls=None):
    if not (tmp_path / "custom_components").exists():
        (tmp_path / "custom_components").symlink_to(
            release / "custom_components", target_is_directory=True
        )
    hass = HomeAssistant(str(tmp_path))
    loader.async_setup(hass)
    hass.config.skip_pip = True
    config = {
        "http": {"server_host": ["127.0.0.1"], "server_port": unused_tcp_port},
        "homeassistant": {
            "latitude": 0.0,
            "longitude": 0.0,
            "name": "View test",
            "time_zone": "UTC",
            "unit_system": "metric",
            "country": "US",
        },
    }
    if tls:
        config["http"].update(tls.config)
    hass.config_entries = ConfigEntries(hass, config)
    assert await bootstrap.async_load_base_functionality(hass)
    await bootstrap.async_process_ha_core_config(hass, config["homeassistant"])
    for name in ["homeassistant", "persistent_notification", "labs", "websocket_api"]:
        assert await async_setup_component(hass, name, config)
    existing = hass.config_entries.async_entries(DOMAIN)
    if existing:
        assert await async_setup_component(hass, DOMAIN, config)
    await hass.async_start()
    await settle(hass)
    user = await hass.auth.async_get_owner() or await hass.auth.async_create_user(
        "View tester", group_ids=[GROUP_ID_ADMIN], local_only=True
    )
    base = f"{'https' if tls else 'http'}://127.0.0.1:{unused_tcp_port}"
    refresh = await hass.auth.async_create_refresh_token(user, client_id=base + "/")
    connector = TCPConnector(ssl=tls.context) if tls else None
    async with ClientSession(base_url=base, connector=connector) as session:
        lab = Lab(hass, session, hass.auth.async_create_access_token(refresh))
        if existing:
            lab.view = existing[0]
        try:
            yield lab
        finally:
            for ws in lab.sockets:
                await ws.close()
            await hass.async_stop(force=True)


@pytest_asyncio.fixture
async def lab(release, tmp_path, unused_tcp_port):
    async with run_core(release, tmp_path, unused_tcp_port) as lab:
        yield lab
