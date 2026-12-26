"""Signed app management over a trusted HTTP route on isolated Home Assistant Core."""

import json
from base64 import b64decode, b64encode
from hashlib import sha256
from secrets import token_hex
from types import SimpleNamespace

import pytest
from aiohttp import ClientSession
from aiohttp.web import TCPSite
from conftest import Client, Lab, run_core
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_der_public_key
from lab_tls import LabTLS
from test_managed import (
    ITEM,
    META,
    NEW,
    OFF,
    REMOVAL,
    URL,
    account,
    claim_list,
    command,
    denied,
    event,
    report,
    result,
    second,
    secure_core,
    silent,
    tablet,
    target_for,
)
from yarl import URL as WebURL

pytestmark = pytest.mark.asyncio


class LanTablet(Client):
    """Model the Android wire format independently of the integration code."""

    pin = None

    def envelope(self, command, **fields):
        self.seq += 1
        body = json.dumps(
            {
                "seq": self.seq,
                "nonce": token_hex(16),
                "command": command,
                "fields": fields,
            },
            separators=(",", ":"),
        )
        return self.sign_body(body)

    def sign_body(self, body):
        signature = self.key.sign(
            f"smartqasa_view/v1:apps:request:{self.challenge}:{self.install}:{body}".encode(),
            ec.ECDSA(hashes.SHA256()),
        )
        return {"body": body, "signature": b64encode(signature).decode()}

    async def send(self, command, **fields):
        if command == "challenge":
            response = await super().send(command)
            challenge = result(response)
            assert "managed_apps_lan_v1" in challenge["features"]
            if self.pin is None:
                self.pin = challenge["apps_key"]
            assert challenge["apps_key"] == self.pin
            self.home = load_der_public_key(b64decode(self.pin, validate=True))
            assert isinstance(self.home.curve, ec.SECP256R1)
            self.challenge = challenge["nonce"]
            self.seq = 0
            return response
        if not command.startswith("apk_") or command == "apk_local":
            return await super().send(command, **fields)
        request = self.envelope(command, **fields)
        response = await super().send("apk_local", **request)
        if not response["success"]:
            return response
        reply = result(response)
        assert reply.keys() == {"body", "signature"}
        digest = sha256(request["body"].encode()).hexdigest()
        signed = f"smartqasa_view/v1:apps:reply:{self.challenge}:{self.install}:{digest}:"
        self.home.verify(
            b64decode(reply["signature"], validate=True),
            (signed + reply["body"]).encode(),
            ec.ECDSA(hashes.SHA256()),
        )
        return {**response, "result": json.loads(reply["body"])}


async def lan_tablet(lab, name="LAN tablet", *, enabled=True):
    if lab.view is None:
        await lab.setup()
    device = LanTablet(lab, name, "Managed tablet", "0.1.0-beta.12")
    device.token = (await account(lab))[1]
    result(await device.open(enroll=True))
    await device.subscribe(permissions=OFF)
    if enabled:
        result(await device.send("apk_state", enabled=True))
        result(await device.send("apk_removal_state", enabled=True))
    return device


async def lan_listed(device, apps):
    frame = await claim_list(device)
    raw = json.dumps({"apps": apps}).encode()
    await device.send_frame(frame, raw)
    result(
        await device.send(
            "apk_removal_result",
            request_id=frame["request_id"],
            stage="listed",
            list_sha256=sha256(raw).hexdigest(),
        )
    )
    return frame["request_id"]


async def panel(lab, action="status", **data):
    admin = Client(lab, "Administrator", "Browser", "1")
    headers = {"Origin": f"http://127.0.0.1:{lab.hass.http.server_port}"}
    return await command(admin, action, headers=headers, **data)


async def begin(lab, device, target, meta=META, url=URL):
    await panel(lab, "install", target=target, url=url)
    first = await event(device)
    assert result(await device.send("apk_claim", request_id=first)) == {
        "operation": "inspect",
        "url": url,
    }
    await report(device, first, "downloading", progress=50)
    await report(device, first, "verifying")
    return await second(device, first, meta, url)


async def test_local_install_update_inventory_and_uninstall(lab):
    a = await lan_tablet(lab)
    (device,) = (await panel(lab))["devices"]
    target = device["target"]
    assert device["install"] and device["removal"]
    await panel(lab, "install", target=target, url=URL.replace("https:", "http:"), status=400)
    await silent(a)
    for meta, url in ((META, URL), (NEW, URL.replace("1.apk", "2.apk"))):
        rid = await begin(lab, a, target, meta, url)
        assert result(await a.send("apk_commit", request_id=rid, metadata=meta)) == {
            "authorized": True
        }
        denied(await a.send("apk_commit", request_id=rid, metadata=meta))
        await report(a, rid, "installed", metadata=meta)
        job = (await panel(lab))["devices"][0]["job"]
        assert (job["stage"], job["version_name"]) == (
            "installed",
            meta["version_name"],
        )
    await panel(lab, "list", target=target)
    listing = await lan_listed(a, [ITEM])
    assert ITEM["label"] not in str(await panel(lab))
    job = (await panel(lab, list_id=listing))["devices"][0]["job"]
    assert job["apps"] == [{k: v for k, v in ITEM.items() if k != "signer_sha256"}]
    choice = {"list_id": listing, "item_id": ITEM["item_id"]}
    await panel(lab, "uninstall", target=target, **choice)
    rid = await event(a, REMOVAL)
    assert result(await a.send("apk_removal_claim", request_id=rid)) == {
        "operation": "uninstall",
        **choice,
    }
    assert result(await a.send("apk_removal_commit", request_id=rid, **choice)) == {
        "authorized": True
    }
    denied(await a.send("apk_removal_commit", request_id=rid, **choice))
    result(await a.send("apk_removal_result", request_id=rid, stage="uninstalled"))
    assert (await panel(lab))["devices"][0]["job"]["stage"] == "uninstalled"
    assert not any(k.startswith("diag_") for k in a.entities())


async def test_only_local_admin_can_target_an_opted_in_tablet(lab):
    a = await lan_tablet(lab, enabled=False)
    assert not (await panel(lab))["devices"]
    result(await a.send("apk_state", enabled=True))
    target = (await panel(lab))["devices"][0]["target"]
    headers = {"Origin": f"http://127.0.0.1:{lab.hass.http.server_port}"}
    await command(a, status=403, headers=headers)
    await command(a, "install", headers=headers, url=URL, target=target, status=403)
    admin = Client(lab, "Administrator", "Browser", "1")
    for origin in ("http://other.local", "https://127.0.0.1", "null"):
        await command(admin, headers={"Origin": origin}, status=403)
    await panel(lab, "list", target=target, status=403)
    await silent(a)


async def test_local_request_requires_current_device_and_socket(lab):
    a = await lan_tablet(lab, enabled=False)
    b = await lan_tablet(lab, enabled=False)
    for name in ("apk_state", "apk_removal_state"):
        denied(await Client.send(a, name, enabled=True), "secure_required")
    request = a.envelope("apk_state", enabled=True)
    denied(await b.send("apk_local", **request))
    changed = request["body"].replace("true", "false")
    denied(await a.send("apk_local", body=changed, signature=request["signature"]))
    assert not (await panel(lab))["devices"]
    result(await a.send("apk_local", **request))
    result(await a.send("apk_state", enabled=False))
    denied(await a.send("apk_local", **request))
    old = a.envelope("apk_state", enabled=True)
    await a.subscribe(permissions=OFF)
    denied(await a.send("apk_local", **old))
    assert not (await panel(lab))["devices"]
    result(await a.send("apk_state", enabled=True))
    assert len((await panel(lab))["devices"]) == 1


async def test_signed_body_does_not_bypass_command_or_field_validation(lab):
    device = await lan_tablet(lab, enabled=False)
    for command_name, fields in (
        ("unknown_state", {"enabled": True}),
        ("apk_state", {"enabled": "true"}),
        ("apk_state", {"enabled": True, "origin": "local"}),
        ("apk_removal_state", {}),
        ("apk_commit", {"request_id": token_hex(16)}),
        ("apk_removal_result", {"stage": "listed", "list_sha256": "a" * 64}),
        ("apk_local", {"body": "{}", "signature": ""}),
    ):
        request = device.envelope(command_name, **fields)
        denied(await device.send("apk_local", **request), "invalid_apk")
    original = device.envelope("apk_state", enabled=True)["body"]
    packet = json.loads(original)
    for invalid in (
        "null",
        original.replace('"enabled":true', '"enabled":false,"enabled":true'),
        json.dumps({**packet, "seq": True}),
        json.dumps({**packet, "nonce": "invalid"}),
    ):
        denied(await device.send("apk_local", **device.sign_body(invalid)), "invalid_apk")
    assert not (await panel(lab))["devices"]
    result(await device.send("apk_state", enabled=True))
    assert len((await panel(lab))["devices"]) == 1


async def test_inventory_is_bound_to_exact_binary_bytes(lab):
    a = await lan_tablet(lab)
    target = (await panel(lab))["devices"][0]["target"]
    raw = json.dumps({"apps": [ITEM]}).encode()
    for fields in ({}, {"list_sha256": sha256(raw).hexdigest()}):
        await panel(lab, "list", target=target)
        frame = await claim_list(a)
        rid = frame["request_id"]
        await a.send_frame(frame, raw.replace(b"Lab Reader", b"Other Reader"))
        reply = await a.send("apk_removal_result", request_id=rid, stage="listed", **fields)
        denied(reply, "invalid_apk")
        assert lab.view.runtime_data.managed.jobs[a.install].apps is None
        assert "apps" not in (await panel(lab, list_id=rid))["devices"][0]["job"]
        await panel(
            lab,
            "uninstall",
            target=target,
            list_id=rid,
            item_id=ITEM["item_id"],
            status=403,
        )


async def test_revoke_expire_and_reconnect_before_commit(lab):
    a = await lan_tablet(lab, enabled=False)
    manager = lab.view.runtime_data.managed
    for action in ("revoke", "expire", "reconnect"):
        result(await a.send("apk_state", enabled=True))
        target = (await panel(lab))["devices"][0]["target"]
        rid = await begin(lab, a, target)
        if action == "revoke":
            result(await a.send("apk_state", enabled=False))
        elif action == "expire":
            manager.leases[a.install].until["managed_apk"] = 0
            await panel(lab)
            assert await event(a, "managed_apk_cancel") == rid
        else:
            await a.subscribe(permissions=OFF)
        assert not (await panel(lab))["devices"]
        denied(await a.send("apk_commit", request_id=rid, metadata=META))
        await panel(lab, "install", target=target, url=URL, status=403)


async def test_http_operator_cannot_use_https_only_grants(
    release, tmp_path, unused_tcp_port_factory
):
    tls = LabTLS(tmp_path / "tls")
    async with secure_core(release, tmp_path, unused_tcp_port_factory(), tls) as core:
        device = await tablet(core)
        result(await device.send("apk_removal_state", enabled=True))
        target = await target_for(core.admin, device)
        port = unused_tcp_port_factory()
        site = TCPSite(core.hass.http.runner, "127.0.0.1", port)
        await site.start()
        try:
            origin = f"http://127.0.0.1:{port}"
            async with ClientSession(base_url=origin) as client:
                local = Lab(core.hass, client, core.token)
                admin = Client(local, "Administrator", "Browser", "1")
                headers = {"Origin": origin}
                assert not (await command(admin, headers=headers))["devices"]
                await command(
                    admin,
                    "install",
                    headers=headers,
                    target=target,
                    url=URL,
                    status=403,
                )
                await command(admin, "list", headers=headers, target=target, status=403)
                await silent(device)
        finally:
            await site.stop()
        assert await target_for(core.admin, device) == target


async def test_lan_home_identity_persists_without_restoring_grants(
    release, tmp_path, unused_tcp_port
):
    async with run_core(release, tmp_path, unused_tcp_port) as core:
        device = await lan_tablet(core)
        assert (await panel(core))["devices"]
    async with run_core(release, tmp_path, unused_tcp_port) as restarted:
        assert not (await panel(restarted))["devices"]
        replacement = await lan_tablet(restarted)
        assert replacement.pin == device.pin


async def test_trusted_route_checks_both_ends_and_rejects_forwarding(lab):
    await lab.setup()
    from custom_components.smartqasa_view.app_lan import direct_local

    peer = "192.168.42.23"
    req = SimpleNamespace(
        transport=SimpleNamespace(get_extra_info=lambda _: (peer, 8000)),
        remote=peer,
        scheme="http",
        headers={},
    )
    for host in ("192.168.42.10", "10.0.2.2", "172.31.100.1", "homeassistant.local", "[::1]"):
        req.url = WebURL(f"http://{host}:8123")
        assert direct_local(req)
    for host in ("example.org", "house.local.example.org", "192.0.2.1", "172.32.0.1", "0.0.0.0"):
        req.url = WebURL(f"http://{host}:8123")
        assert not direct_local(req)
    req.url = WebURL("http://homeassistant.local:8123")
    for header in ("Forwarded", "X-Forwarded-For", "X-Forwarded-Proto", "X-Real-IP", "Via"):
        req.headers = {header: "localhost"}
        assert not direct_local(req)
    req.headers = {}
    req.remote = "8.8.8.8"
    assert not direct_local(req)
    req.remote = peer
    peer = "8.8.8.8"
    assert not direct_local(req)


async def test_direct_admin_requires_matching_origin_and_no_proxy(lab):
    await lan_tablet(lab)
    admin = Client(lab, "Administrator", "Browser", "1")
    origin = f"http://127.0.0.1:{lab.hass.http.server_port}"
    for headers in (
        {},
        {"Origin": origin, "Via": "1.1 proxy"},
        {"Origin": origin, "X-Real-IP": "127.0.0.1"},
        {"Host": "example.org", "Origin": "http://example.org"},
    ):
        assert (await command(admin, headers=headers, status=403))["code"] == "secure_required"
    assert len((await panel(lab))["devices"]) == 1


async def test_invalid_local_key_does_not_disable_ordinary_controls(lab):
    await lab.setup()
    from custom_components.smartqasa_view.app_lan import key_store

    store = key_store(lab.hass, lab.view)
    await store.async_save({"key": "invalid"})
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    device = await lab.register("regular")
    await device.subscribe(permissions=OFF)
    assert lab.view.runtime_data.app_signer is None
    assert not (await panel(lab))["devices"]
    await device.report(display_mode="Kiosk", battery_level=47)
    assert device.state("diag_battery_level").state == "47"
    assert (await store.async_load()) == {"key": "invalid"}
    await lab.hass.config_entries.async_remove(lab.view.entry_id)
    assert await store.async_load() is None
