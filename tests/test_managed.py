"""Signed tablets and actual HA administrator requests over isolated TLS."""

import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager

import pytest
import pytest_asyncio
from conftest import Client, run_core, settle
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.helpers import device_registry as dr
from lab_tls import LabTLS

pytestmark = pytest.mark.asyncio
OFF = {"finder": False, "reboot": False}
URL = "https://apps.view.test/reader-1.apk"
# Measured from two signed, non-debug builds of our inert reader fixture.
# No APK, keystore, signing key or external connection is needed for the simulator.
META = {
    "package_name": "com.smartqasa.lab.reader",
    "version_name": "1.0.1",
    "version_code": 1,
    "size": 8591,
    "sha256": "dd2d815e18d6645dd92a7ab06bbe8aaca1ddfad820f9baa91c20e1e6cb356caf",
    "signer_sha256": "7324c1da1090164dc7091cc5a3f4d23f3a00d6ec6f6dbd8f3dcaf28bfac820a8",
}
NEW = {
    **META,
    "version_name": "1.0.2",
    "version_code": 2,
    "sha256": "5dbdd75d93542918b72044ec3b5492705b286b66bd921660726ee9bd22d17dd1",
}


def result(message):
    assert message["success"], message.get("error")
    return message["result"]


def denied(message, reason="not_authorized"):
    assert not message["success"] and message["error"]["code"] == reason


async def account(lab, admin=False):
    auth = lab.hass.auth
    user = await auth.async_create_user(
        "Lab account", group_ids=[GROUP_ID_ADMIN if admin else GROUP_ID_USER], local_only=True
    )
    refresh = await auth.async_create_refresh_token(user, client_id="https://127.0.0.1/")
    return user, auth.async_create_access_token(refresh)


async def controller(lab, token=None):
    user = Client(lab, "operator", "browser", "1")
    if token:
        user.token = token
    await user.connect()
    return user


async def tablet(lab, name="Shared tablet", *, token=None):
    device = Client(lab, name, "Managed tablet", "0.1.0-beta.11")
    device.token = token or (await account(lab))[1]
    result(await device.open(enroll=True))
    await device.subscribe(permissions=OFF)
    assert result(await device.send("apk_state", enabled=True)) is None
    return device


@asynccontextmanager
async def secure_core(release, tmp_path, port, tls):
    async with run_core(release, tmp_path, port, tls=tls) as lab:
        if lab.view is None:
            await lab.setup()
        lab.admin = await controller(lab)
        yield lab


@pytest_asyncio.fixture
async def secure(release, tmp_path, unused_tcp_port):
    tls = LabTLS(tmp_path / "tls")
    async with secure_core(release, tmp_path, unused_tcp_port, tls) as lab:
        yield lab


async def event(client, kind="managed_apk"):
    msg = await asyncio.wait_for(client.ws.receive_json(), 3)
    assert msg["type"] == "event" and msg["id"] == 2, msg.get("error")
    info = msg["event"]
    assert info.keys() == {"kind", "request_id"} and info["kind"] == kind
    assert re.fullmatch("[a-f0-9]{32}", info["request_id"])
    return info["request_id"]


async def silent(client):
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(client.ws.receive_json(), 0.05)


async def target_for(admin, client):
    data = await command(admin)
    return next(d["target"] for d in data["devices"] if d["label"].endswith(client.device.id[-6:]))


PATH = "/api/smartqasa_view/v1/apps"
REMOVAL = "managed_app_removal"
ITEM = {k: v for k, v in NEW.items() if k not in ("size", "sha256")} | {
    "item_id": "a" * 32,
    "label": "Lab Reader",
}


async def command(admin, action="status", *, status=200, headers=None, **data):
    request_headers = {"Authorization": "Bearer " + admin.token, **(headers or {})}
    async with admin.lab.session.post(
        PATH, headers=request_headers, json={"action": action, **data}
    ) as resp:
        assert resp.status == status, (resp.status, action)
        if status == 200:
            assert resp.headers["Cache-Control"] == "no-store"
        return await resp.json()


async def start(admin, a, url=URL):
    target = await target_for(admin, a)
    await command(admin, "install", url=url, target=target)
    rid = await event(a)
    assert result(await a.send("apk_claim", request_id=rid)) == {"operation": "inspect", "url": url}
    return rid


async def report(a, rid, stage, **data):
    assert result(await a.send("apk_result", request_id=rid, stage=stage, **data)) is None


async def second(a, initial, metadata=META, url=URL):
    await report(a, initial, "inspected", metadata=metadata)
    rid = await event(a)
    assert rid != initial
    assert result(await a.send("apk_claim", request_id=rid)) == {
        "operation": "install",
        "url": url,
        "expected": metadata,
    }
    return rid


async def inspect_for_install(admin, a, meta=META, url=URL):
    return await second(a, await start(admin, a, url), meta, url)


async def claim_list(a):
    rid = await event(a, REMOVAL)
    info = result(await a.send("apk_removal_claim", request_id=rid))
    assert info["operation"] == "list" and 1 <= info["handler_id"] <= 255
    return {"request_id": rid, "handler_id": info["handler_id"]}


async def listed(a, apps):
    frame = await claim_list(a)
    await a.send_frame(frame, json.dumps({"apps": apps}).encode())
    assert (
        result(await a.send("apk_removal_result", request_id=frame["request_id"], stage="listed"))
        is None
    )
    return frame["request_id"]


async def inventory(admin, a, items=None):
    target = await target_for(admin, a)
    await command(admin, "list", target=target)
    return await listed(a, [ITEM] if items is None else items)


async def remove(admin, a, list_id):
    target = await target_for(admin, a)
    await command(admin, "uninstall", target=target, list_id=list_id, item_id=ITEM["item_id"])
    rid = await event(a, REMOVAL)
    assert rid != list_id
    assert result(await a.send("apk_removal_claim", request_id=rid)) == {
        "operation": "uninstall",
        "list_id": list_id,
        "item_id": ITEM["item_id"],
    }
    return {"request_id": rid, "list_id": list_id, "item_id": ITEM["item_id"]}


async def test_direct_install_update_single_target_and_no_saved_approval(secure):
    admin = secure.admin
    a, b = await tablet(secure), await tablet(secure)
    before = dict(secure.view.data)
    entities = a.entities()
    data = await command(admin)
    assert len({d["label"] for d in data["devices"]}) == 2
    await command(a, status=403)
    denied(await admin.send("apk_state", enabled=True))
    target = await target_for(admin, a)
    for meta, url in ((META, URL), (NEW, URL.replace("1.apk", "2.apk"))):
        first = await start(admin, a, url)
        await report(a, first, "downloading", progress=0)
        await report(a, first, "downloading", progress=100)
        await report(a, first, "verifying")
        denied(await a.send("apk_commit", request_id=first, metadata=meta))
        rid = await second(a, first, meta, url)
        denied(await b.send("apk_claim", request_id=rid))
        denied(await a.send("apk_claim", request_id=first))
        denied(await a.send("apk_claim", request_id=rid))
        denied(await b.send("apk_commit", request_id=rid, metadata=meta))
        await command(admin, "install", target=target, url=url, status=403)
        assert result(await a.send("apk_commit", request_id=rid, metadata=meta)) == {
            "authorized": True
        }
        denied(await a.send("apk_commit", request_id=rid, metadata=meta))
        await command(admin, "cancel", target=target, request_id=rid, status=403)
        assert (await command(admin))["devices"][0]["job"]["stage"] == "installing"
        await report(a, rid, "installed", metadata=meta)
        denied(await a.send("apk_result", request_id=rid, stage="installed", metadata=meta))
        job = (await command(admin))["devices"][0]["job"]
        assert job["stage"] == "installed" and job["version_name"] == meta["version_name"]
        assert url not in str(job)
    await silent(b)
    assert secure.view.data == before and a.entities() == entities
    assert not any(k.startswith("diag_") for k in a.entities())


async def test_insecure_route(lab):
    device = await lab.register("insecure")
    await device.subscribe(permissions=OFF)
    denied(await device.send("apk_state", enabled=True), "secure_required")
    denied(await device.send("apk_removal_state", enabled=True), "secure_required")
    assert (await command(device, status=403, headers={"X-Forwarded-Proto": "https"}))[
        "code"
    ] == "secure_required"
    await device.report(display_mode="Kiosk", battery_level=82)
    assert device.state("diag_battery_level").state == "82"


async def test_wrong_origin_and_nonadmin(secure):
    await command(secure.admin, status=403, headers={"Origin": "https://unrelated.test"})
    async with secure.session.post(PATH, json={"action": "status"}) as response:
        assert response.status == 401
    a = await tablet(secure)
    for action in ("install", "list", "uninstall", "status", "cancel"):
        await command(a, action, target=await target_for(secure.admin, a), status=403)
    await silent(a)


async def test_invalid_input_cannot_install_or_launch(secure):
    admin = secure.admin
    a = await tablet(secure)
    target = await target_for(admin, a)
    for url in (
        "file:///data/x.apk",
        "http://apps.view.test/a.apk",
        "https://user:pass@example.test/a.apk",
        "https://app.test/f.apk?x=1",
        "https://app.test/f.apk#here",
        "https://127.0.0.1/a.apk",
        "https://[::1]/a.apk",
        "https://169.254.169.254/a.apk",
        "https://admin.local/a.apk",
        "https://host/a.apk",
        "https://apps.test:80/f.apk",
        "https://apps.test/../a.apk",
        "https://apps.test/%2e%2e/f.apk",
        "https://apps.test/x.apks",
        "https://0x7f000001/a.apk",
        "https://example.test/\\evil.apk",
        "https://apps.test/a\n.apk",
    ):
        await command(admin, "install", target=target, url=url, status=400)
    for operation in ("launch", "inspect", "approve", "remove", "uninstall"):
        await command(admin, operation, target=target, url=URL, status=400)
    await command(admin, "install", target=target, url=URL, package_name="org.other", status=400)
    await silent(a)
    first = await start(
        admin, a, "https://github.com/example/reader/releases/download/v1/reader.apk"
    )
    await report(a, first, "downloading", progress=60)
    denied(
        await a.send("apk_result", request_id=first, stage="downloading", progress=50),
        "invalid_apk",
    )
    for invalid in (
        None,
        {},
        {**META, "extra": True},
        {**META, "size": 0},
        {**META, "size": 209715201},
        {**META, "version_code": -1},
        {**META, "version_name": "hi\n"},
        {**META, "sha256": "a" * 63},
        {**META, "signer_sha256": "AB" * 32},
        {**META, "package_name": "com.smartqasa.view"},
        {**META, "package_name": "com.android.settings"},
        {**META, "package_name": "file:ex"},
    ):
        rid = await start(admin, a)
        denied(
            await a.send("apk_result", request_id=rid, stage="inspected", metadata=invalid),
            "invalid_apk",
        )
    await silent(a)


async def test_failed_download_retry_mismatch_and_unconfirmed(secure):
    a = await tablet(secure)
    admin = secure.admin
    rid = await start(admin, a)
    await report(a, rid, "failed", error="network")
    assert (await command(admin))["devices"][0]["job"]["error"] == "network"
    for k, v in (
        ("size", 1234),
        ("sha256", "7" * 64),
        ("version_name", "3"),
        ("version_code", True),
        ("package_name", "org.example.fake"),
        ("signer_sha256", "f" * 64),
    ):
        rid = await inspect_for_install(admin, a)
        denied(await a.send("apk_commit", request_id=rid, metadata={**META, k: v}), "invalid_apk")
        denied(await a.send("apk_commit", request_id=rid, metadata=META))
    rid = await inspect_for_install(admin, a)
    denied(
        await a.send("apk_result", request_id=rid, stage="installed", metadata=META), "invalid_apk"
    )
    rid = await inspect_for_install(admin, a)
    result(await a.send("apk_commit", request_id=rid, metadata=META))
    denied(
        await a.send("apk_result", request_id=rid, stage="installed", metadata=NEW), "invalid_apk"
    )
    assert (await command(admin))["devices"][0]["job"]["stage"] == "unconfirmed"
    rid = await inspect_for_install(admin, a)
    result(await a.send("apk_commit", request_id=rid, metadata=META))
    await a.ws.close()
    await settle(secure.hass)
    await a.subscribe(permissions=OFF)
    result(await a.send("apk_state", enabled=True))
    assert (await command(admin))["devices"][0]["job"]["stage"] == "unconfirmed"
    denied(await a.send("apk_commit", request_id=rid, metadata=META))


async def test_inventory_is_ephemeral_and_single_uninstall(secure, caplog):
    caplog.set_level(logging.DEBUG, logger="homeassistant.components.websocket_api")
    a, b = await tablet(secure), await tablet(secure)
    admin = secure.admin
    target = await target_for(admin, a)
    await command(admin, "list", target=target, status=403)
    result(await a.send("apk_removal_state", enabled=True))
    result(await b.send("apk_removal_state", enabled=True))
    await silent(a)
    await silent(b)
    first = await inventory(admin, a)
    assert ITEM["label"] not in str(await command(admin))
    assert (await command(admin, list_id=first))["devices"][0]["job"]["apps"] == [
        {k: v for k, v in ITEM.items() if k != "signer_sha256"}
    ]
    assert ITEM["label"] not in str(secure.view.data)
    other = await controller(secure, (await account(secure, True))[1])
    assert ITEM["label"] not in str(await command(other, list_id=first))
    values = {"target": target, "list_id": first, "item_id": ITEM["item_id"]}
    await command(other, "uninstall", **values, status=403)
    await command(
        admin, "uninstall", **{**values, "target": await target_for(admin, b)}, status=403
    )
    await command(admin, "uninstall", **{**values, "item_id": "0" * 32}, status=403)
    commit = await remove(admin, a, first)
    await command(admin, "uninstall", **values, status=403)
    denied(await b.send("apk_removal_commit", **commit))
    assert ITEM["label"] not in str(await command(admin, list_id=first))
    assert result(await a.send("apk_removal_commit", **commit)) == {"authorized": True}
    denied(await a.send("apk_removal_commit", **commit))
    assert (await command(admin))["devices"][0]["job"]["stage"] == "removing"
    result(await a.send("apk_removal_result", request_id=commit["request_id"], stage="uninstalled"))
    assert (await command(admin))["devices"][0]["job"]["stage"] == "uninstalled"
    denied(await a.send("apk_removal_result", request_id=commit["request_id"], stage="uninstalled"))
    await silent(b)
    assert ITEM["label"] not in caplog.text and ITEM["package_name"] not in caplog.text
    assert ITEM["label"] not in str(secure.view.data)


async def test_expiry_revocation_and_replaced_channels(secure):
    admin = secure.admin
    a = await tablet(secure)
    manager = secure.view.runtime_data.managed
    for case in ("off", "expiry", "replaced", "malformed", "demoted"):
        if case == "demoted":
            user, token = await account(secure, True)
            actor = await controller(secure, token)
        else:
            actor = admin
        target = await target_for(admin, a)
        rid = await inspect_for_install(actor, a)
        if case == "off":
            result(await a.send("apk_state", enabled=False))
        elif case == "expiry":
            manager.leases[a.install].until["managed_apk"] = 0
            await command(admin)
            assert await event(a, "managed_apk_cancel") == rid
        elif case == "replaced":
            await a.subscribe(permissions=OFF)
        elif case == "malformed":
            denied(await a.send("apk_state", enabled="yes"), "invalid_apk")
        else:
            await secure.hass.auth.async_update_user(user, group_ids=[GROUP_ID_USER])
            await command(admin)
            assert await event(a, "managed_apk_cancel") == rid
            await command(actor, status=403)
            result(await a.send("apk_state", enabled=False))
        assert not (await command(admin))["devices"]
        result(await a.send("apk_state", enabled=True))
        denied(await a.send("apk_commit", request_id=rid, metadata=META))
        await command(admin, "install", url=URL, target=target, status=403)


async def test_disabled_removed_phone_ios_and_invalid_permissions(secure):
    admin = secure.admin
    ios = Client(secure, "Other", "Tablet", "1")
    ios.metadata["platform"] = "iOS"
    result(await ios.open(enroll=True))
    await ios.subscribe(permissions=OFF)
    denied(await ios.send("apk_state", enabled=True))
    denied(await ios.send("apk_removal_state", enabled=True))
    a = await tablet(secure)
    shadow = Client(secure, "Other", "Other", "1", a.key)
    shadow.token = a.token
    result(await shadow.open())
    denied(await shadow.send("apk_state", enabled=True))
    assert not (await a.open(subscribe=True, permissions=None))["success"]
    await a.subscribe(permissions=OFF)
    result(await a.send("apk_state", enabled=True))
    original = await target_for(admin, a)
    await a.report(display_mode="Kiosk", battery_level=0, charging=False)
    result(await a.send("report", status=None, permissions=OFF))
    assert original == await target_for(admin, a)
    rid = await start(admin, a)
    await a.report(display_mode="Phone")
    denied(await a.send("apk_state", enabled=True))
    denied(await a.send("apk_result", request_id=rid, stage="inspected", metadata=META))
    assert not (await command(admin))["devices"]
    await a.subscribe(permissions=OFF)
    denied(await a.send("apk_state", enabled=True))
    assert a.state("push_connected").state == "on"
    b = await tablet(secure)
    rid = await inspect_for_install(admin, b)
    registry = dr.async_get(secure.hass)
    registry.async_update_device(b.device.id, disabled_by=dr.DeviceEntryDisabler.USER)
    await settle(secure.hass)
    assert not (await command(admin))["devices"]
    registry.async_update_device(b.device.id, disabled_by=None)
    await settle(secure.hass)
    await b.subscribe(permissions=OFF)
    result(await b.send("apk_state", enabled=True))
    denied(await b.send("apk_commit", request_id=rid, metadata=META))
    await start(admin, b)
    secure.hass.config_entries.async_remove_subentry(secure.view, b.row.subentry_id)
    await settle(secure.hass)
    assert not (await command(admin))["devices"]
    assert b.install not in secure.view.runtime_data.managed.jobs


async def test_invalid_binary_and_protected_items(secure):
    a = await tablet(secure)
    result(await a.send("apk_removal_state", enabled=True))
    admin = secure.admin
    target = await target_for(admin, a)
    for raw in (
        b'{"apps":[],"apps":[]}',
        b"\xff",
        b"[]",
        b" " * 524289,
        *(
            json.dumps({"apps": items}).encode()
            for items in (
                [ITEM, ITEM],
                [ITEM, {**ITEM, "item_id": "1" * 32}],
                [{**ITEM, "label": "bad\n"}],
                [{**ITEM, "package_name": "com.android.settings"}],
                [{**ITEM, "package_name": "com.smartqasa.view.kiosk"}],
                [{**ITEM, "package_name": "com.google.android.gms"}],
                [{**ITEM, "version_code": False}],
                [{**ITEM, "extra": "secret"}],
                [ITEM] * 513,
            )
        ),
    ):
        await command(admin, "list", target=target)
        frame = await claim_list(a)
        await a.send_frame(frame, raw)
        denied(await a.send("apk_removal_result", request_id=frame["request_id"], stage="listed"))
        assert secure.view.runtime_data.managed.jobs[a.install].apps is None
    await command(admin, "list", target=target)
    frame = await claim_list(a)
    await a.send_frame({**frame, "request_id": "0" * 32}, b'{"apps":[]}')
    denied(await a.send("apk_removal_result", request_id=frame["request_id"], stage="listed"))
    rid = await inventory(admin, a, [])
    assert (await command(admin, list_id=rid))["devices"][0]["job"]["apps"] == []


async def test_uninstall_expiry_change_revocation_and_in_use(secure):
    a = await tablet(secure)
    admin = secure.admin
    result(await a.send("apk_removal_state", enabled=True))
    manager = secure.view.runtime_data.managed
    target = await target_for(admin, a)
    first = await inventory(admin, a)
    manager.jobs[a.install].until = 0
    await command(
        admin, "uninstall", target=target, list_id=first, item_id=ITEM["item_id"], status=403
    )
    assert await event(a, REMOVAL + "_cancel") == first
    assert manager.jobs[a.install].apps is None
    for case in ("id", "stale", "changed", "in_use", "revoked", "timeout", "lost"):
        listing = await inventory(admin, a)
        commit = await remove(admin, a, listing)
        if case == "id":
            denied(await a.send("apk_removal_commit", **{**commit, "item_id": "c" * 32}))
        elif case == "stale":
            denied(await a.send("apk_removal_commit", **{**commit, "list_id": first}))
        elif case in ("changed", "in_use"):
            result(
                await a.send(
                    "apk_removal_result",
                    request_id=commit["request_id"],
                    stage="failed",
                    error="mismatch" if case == "changed" else "in_use",
                )
            )
        elif case == "revoked":
            result(await a.send("apk_removal_state", enabled=False))
            result(await a.send("apk_removal_state", enabled=True))
        elif case == "timeout":
            manager.jobs[a.install].until = 0
            await command(admin)
            assert await event(a, REMOVAL + "_cancel") == commit["request_id"]
        else:
            result(await a.send("apk_removal_commit", **commit))
            await a.subscribe(permissions=OFF)
            result(await a.send("apk_removal_state", enabled=True))
            assert (await command(admin))["devices"][0]["job"]["stage"] == "unconfirmed"
        denied(await a.send("apk_removal_commit", **commit))
        assert manager.jobs[a.install].apps is None


async def test_cancel_claim_timeout_and_delete_after_admin_revocation(secure):
    a = await tablet(secure)
    admin = secure.admin
    manager = secure.view.runtime_data.managed
    target = await target_for(admin, a)
    await command(admin, "install", target=target, url=URL)
    rid = await event(a)
    manager.jobs[a.install].until = 0
    await command(admin)
    assert await event(a, "managed_apk_cancel") == rid
    denied(await a.send("apk_claim", request_id=rid))
    rid = await start(admin, a)
    await command(admin, "cancel", target=target, request_id=rid)
    assert await event(a, "managed_apk_cancel") == rid
    denied(await a.send("apk_result", request_id=rid, stage="inspected", metadata=META))
    first = await start(admin, a)
    final = await second(a, first)
    await command(admin, "cancel", target=target, request_id=first)
    assert await event(a, "managed_apk_cancel") == final
    denied(await a.send("apk_commit", request_id=final, metadata=META))
    result(await a.send("apk_removal_state", enabled=True))
    user, token = await account(secure, True)
    operator = await controller(secure, token)
    old = await inventory(operator, a)
    await secure.hass.auth.async_update_user(user, group_ids=[GROUP_ID_USER])
    await command(admin)
    assert await event(a, REMOVAL + "_cancel") == old
    assert manager.jobs[a.install].apps is None
    await command(
        operator, "uninstall", target=target, list_id=old, item_id=ITEM["item_id"], status=403
    )


async def test_no_work_or_list_restored_by_reload_or_restart(release, tmp_path, unused_tcp_port):
    tls = LabTLS(tmp_path / "tls")
    async with secure_core(release, tmp_path, unused_tcp_port, tls) as lab:
        device = await tablet(lab)
        another = await tablet(lab)
        result(await another.send("apk_removal_state", enabled=True))
        rid = await inspect_for_install(lab.admin, device)
        old = await inventory(lab.admin, another)
        assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
        await settle(lab.hass)
        assert await command(lab.admin, list_id=old) == {"devices": []}
        await device.subscribe(permissions=OFF)
        result(await device.send("apk_state", enabled=True))
        denied(await device.send("apk_commit", request_id=rid, metadata=META))
        assert not lab.view.runtime_data.managed.jobs
    async with secure_core(release, tmp_path, unused_tcp_port, tls) as lab:
        assert await command(lab.admin, list_id=old) == {"devices": []}
        assert not lab.view.runtime_data.managed.jobs
        assert len(lab.view.subentries) == 2 and set(lab.view.data) == {"issued"}
        for path in (tmp_path / ".storage").glob("*"):
            if path.is_file():
                assert ITEM["package_name"].encode() not in path.read_bytes()
                assert ITEM["label"].encode() not in path.read_bytes()
                assert URL.encode() not in path.read_bytes()
