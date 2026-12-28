"""Installed View builds on the native HA device, independent of optional entities."""

from datetime import timedelta

import pytest
from conftest import Client, run_core, settle
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

pytestmark = pytest.mark.asyncio
OFF = {"finder": False, "reboot": False}
MANAGED = {
    "display_mode": "Kiosk",
    "kiosk_mode": True,
    "view_device_owner": True,
    "kiosk_protection": True,
    "view_remote_kiosk_protection": False,
    "view_installed": "0.1.0-beta.10",
    "view_latest": "0.1.0-beta.11",
    "view_channel": "Beta",
    "view_available": True,
    "view_remote_updates": True,
    "view_update_status": "Update available",
}


def check(client, version):
    assert client.device.sw_version == f"Android 17 · View {version}"
    assert client.row.data["app_version"] == version


def snapshot(version, **overrides):
    return {
        "display_mode": "Phone",
        "view_installed": version,
        "last_check_in": dt_util.utcnow().isoformat(),
        **overrides,
    }


async def test_only_version_on_reconnect_with_reporting_off(lab):
    phone = await lab.register("phone", version="0.1.0-internal.3")
    tablet = await lab.register("tablet", version="0.1.0-internal.1")
    assert phone.row.title != tablet.row.title and phone.device.name == tablet.device.name
    await phone.subscribe(permissions=OFF)
    before = dict(phone.row.data)
    ids = phone.entities()
    reporter = Client(lab, "ignored", "ignored", "ignored", phone.key)
    await reporter.connect()
    challenge = (await reporter.send("challenge"))["result"]
    assert set(challenge["features"]) == {
        "installed_app_version",
        "device_permissions",
        "retain_battery",
        "phone_sensors_v2",
        "location_v1",
        "notifications_v1",
        "notifications_v2",
        "notification_commands_v1",
        "sensor_updates_v1",
        "connection_diagnostics_v1",
        "nfc_tags_v1",
        "android_auto_v1",
        "camera_popup_v1",
        "managed_apks",
        "managed_app_removal",
        "managed_apps_lan_v1",
        "faces_lan_v1",
        "face_control_v1",
    }
    proof = reporter.proof(challenge["nonce"])
    assert (await reporter.send("open", **proof, app_version="0.1.0-internal.4"))["success"]
    await settle(lab.hass)
    check(phone, "0.1.0-internal.4")
    check(tablet, "0.1.0-internal.1")
    assert phone.row.data == {
        **before,
        "app_version": "0.1.0-internal.4",
        "version_replay_floor": None,
    }
    assert phone.entities() == ids and not any(key.startswith("diag_") for key in ids)
    assert not {"tracker", "find_phone", "stop_ring"} & ids.keys()
    assert phone.state("push_connected").state == "on"
    assert lab.view.runtime_data.channels[phone.install].permissions == frozenset()
    # An authenticated downgrade is real. A retry of enrollment is not a refresh.
    await phone.subscribe(app_version="0.1.0-internal.2")
    assert (await reporter.open(enroll=True))["success"]
    assert (await phone.send("report", permissions=OFF, status=None, location=None))["success"]
    await settle(lab.hass)
    check(phone, "0.1.0-internal.2")
    assert not any(key.startswith("diag_") for key in phone.entities())


async def test_managed_installed_only_and_no_unchanged_writes(lab):
    tablet = await lab.register("managed", version="0.1.0-beta.9")
    await tablet.subscribe()
    await tablet.report(**MANAGED)
    check(tablet, "0.1.0-beta.10")
    assert tablet.state("diag_view_installed").state == "0.1.0-beta.10"
    update = tablet.state("update_view")
    assert update.attributes["installed_version"] == "0.1.0-beta.10"
    assert update.attributes["latest_version"] == "0.1.0-beta.11"
    device, modified = tablet.device, lab.view.modified_at
    await tablet.call("update_view", "install")
    assert (await tablet.receipt())["data"]["command"] == "update_view"
    await tablet.report(**MANAGED)
    await tablet.subscribe(app_version="0.1.0-beta.10")
    await tablet.report(**{**MANAGED, "view_update_status": "Installing 0.1.0-beta.11"})
    check(tablet, "0.1.0-beta.10")
    assert tablet.device is device and lab.view.modified_at == modified
    await tablet.report(display_mode="Kiosk", view_latest="0.1.0-beta.11", view_channel="Stable")
    check(tablet, "0.1.0-beta.10")
    assert tablet.state("diag_view_installed").state == "unavailable"
    await tablet.report(display_mode="Kiosk", view_installed="0.1.0-beta.11", brightness=45)
    check(tablet, "0.1.0-beta.11")
    assert tablet.state("diag_view_installed").state == "0.1.0-beta.11"
    assert tablet.entities()["brightness"]
    await tablet.subscribe(app_version="0.1.0")
    check(tablet, "0.1.0")
    assert tablet.state("diag_view_installed").state == "unavailable"


async def test_only_subscribed_report_socket_and_disabled_diagnostics(lab):
    kiosk = await lab.register("play", version="0.1.0-internal.1")
    await kiosk.subscribe()
    reporter = Client(lab, "ignored", "ignored", "ignored", kiosk.key)
    assert (await reporter.open())["success"]
    assert not (await reporter.send("report", status=snapshot("0.1.0-internal.2")))["success"]
    check(kiosk, "0.1.0-internal.1")
    await kiosk.subscribe()
    await kiosk.report(display_mode="Kiosk", view_installed="0.1.0-internal.2")
    check(kiosk, "0.1.0-internal.2")
    ids = kiosk.entities()
    assert "update_view" not in ids
    for key in ("diag_view_installed", "diag_last_check_in"):
        await kiosk.disable(key)
    await kiosk.report(display_mode="Kiosk", view_installed="0.1.0-internal.3")
    check(kiosk, "0.1.0-internal.3")
    assert ids == kiosk.entities()
    for key in ("diag_view_installed", "diag_last_check_in"):
        assert er.async_get(lab.hass).async_get(ids[key]).disabled
        assert kiosk.state(key) is None
    await kiosk.subscribe(app_version="0.1.0-internal.4")
    check(kiosk, "0.1.0-internal.4")
    assert "check_update" not in kiosk.entities()


async def test_invalid_missing_and_out_of_order_reports_never_replace_version(lab):
    phone = await lab.register("phone", version="0.1.0-internal.3")
    await phone.subscribe(permissions=OFF)
    current = snapshot("0.1.0-internal.4")
    await phone.report(**current)
    for invalid in (
        {"status": snapshot(None)},
        {"status": snapshot(11)},
        {"status": snapshot("0.1.0\nbeta.5")},
        {"status": snapshot("0.1.0", last_check_in=current["last_check_in"])},
        {
            "status": snapshot(
                "0.1.0", last_check_in=(dt_util.utcnow() - timedelta(minutes=8)).isoformat()
            )
        },
        {
            "status": snapshot(
                "0.1.0", last_check_in=(dt_util.utcnow() + timedelta(minutes=1)).isoformat()
            )
        },
        {"status": snapshot("0.1.0"), "location": {}},
        {"status": snapshot("0.1.0"), "permissions": {"finder": True}},
        {"status": snapshot("0.1.0", device_id="ignored")},
    ):
        assert (await phone.send("report", **invalid))["error"]["code"] == "invalid_report"
        await settle(lab.hass)
        check(phone, "0.1.0-internal.4")
    # V1 accepts arbitrary printable diagnostic strings. Do not persist them as firmware.
    for value in ("unknown", "unavailable", "0.1.0-beta.0", "0.1.0-internal.3 extra", "9" * 110):
        await phone.report(display_mode="Phone", view_installed=value)
        check(phone, "0.1.0-internal.4")
        assert value not in str(phone.row.data)
    for fields in ({"status": None}, {"location": None}, {"permissions": OFF}):
        assert (await phone.send("report", **fields))["success"]
    await phone.report(display_mode="Phone")
    check(phone, "0.1.0-internal.4")
    assert phone.state("diag_view_installed").state == "unavailable"


async def test_reconnect_rejects_wrong_owner_key_proof_disabled_and_retired(lab):
    client = await lab.register("phone", version="0.1.0")
    other = Client(lab, "other", "other", "other", client.key)
    user = await lab.hass.auth.async_create_user("Second", group_ids=[GROUP_ID_USER])
    refresh = await lab.hass.auth.async_create_refresh_token(user, client_id="http://127.0.0.1/")
    other.token = lab.hass.auth.async_create_access_token(refresh)
    assert (await other.open(app_version="0.2.0"))["error"]["code"] == "not_authorized"
    await client.connect()
    nonce = (await client.send("challenge"))["result"]["nonce"]
    proof = client.proof(nonce)
    bad = {**proof, "signature": client.proof("a" * 64)["signature"]}
    assert not (await client.send("open", **bad, app_version="0.2.0"))["success"]
    assert not (await client.send("open", **proof, app_version="0.2.0"))["success"]
    for value in (None, False, "", " ", "0.2.0\n", "9" * 81):
        assert not (await client.open(app_version=value))["success"]
    assert not (await client.open(app_version="0.2.0", permissions=OFF))["success"]
    assert not (await client.open(app_version="unknown", os_version="18", name="ignored"))["success"]
    check(client, "0.1.0")
    assert client.device.name == "Office" and client.row.data["os_version"] == "17"
    dr.async_get(lab.hass).async_update_device(
        client.device.id, disabled_by=dr.DeviceEntryDisabler.USER
    )
    await settle(lab.hass)
    assert (await client.open(app_version="0.2.0"))["error"]["code"] == "not_authorized"
    check(client, "0.1.0")
    lab.hass.config_entries.async_remove_subentry(lab.view, client.row.subentry_id)
    await settle(lab.hass)
    assert (await client.open(app_version="0.2.0"))["error"]["code"] == "revoked"
    assert not client.device and not lab.view.subentries


async def test_older_socket_and_delayed_open_cannot_roll_back_another_socket(lab):
    first = await lab.register("test", version="0.1.0-beta.9")
    await first.subscribe(app_version="0.1.0-beta.10")
    delayed = Client(lab, "ignored", "ignored", "ignored", first.key)
    await delayed.connect()
    proof = delayed.proof((await delayed.send("challenge"))["result"]["nonce"])
    current = Client(lab, "ignored", "ignored", "ignored", first.key)
    assert (await current.open(app_version="0.1.0-beta.11"))["success"]
    assert (await delayed.send("open", **proof, app_version="0.1.0-beta.9"))["success"]
    assert not (await delayed.send("open", **proof, app_version="0.1.0-beta.9"))["success"]
    for old in (first, delayed):
        assert not (await old.send("report", status=snapshot("0.1.0-beta.10")))["success"]
        if old is first:
            await old.report(display_mode="Kiosk", view_latest="0.1.0-beta.12")
        check(old, "0.1.0-beta.11")
    await current.subscribe(app_version="0.1.0-beta.11")
    await current.report(display_mode="Kiosk", view_installed="0.1.0-beta.10")
    check(first, "0.1.0-beta.10")
    assert first.state("push_connected").state == "on"


async def test_reload_repairs_a_missed_registry_write_from_confirmed_metadata(lab, monkeypatch):
    tablet = await lab.register("tablet", version="0.1.0-beta.9")
    registry = dr.async_get(lab.hass)
    device = tablet.device
    original = registry.async_update_device

    def missed_write(device_id, **changes):
        if device_id == device.id and "sw_version" in changes:
            assert changes == {"sw_version": "Android 17 · View 0.1.0-beta.10"}
            return device
        return original(device_id, **changes)

    with monkeypatch.context() as patch:
        patch.setattr(registry, "async_update_device", missed_write)
        await tablet.subscribe(app_version="0.1.0-beta.10")
        assert tablet.row.data["app_version"] == "0.1.0-beta.10"
        assert tablet.device.sw_version == "Android 17 · View 0.1.0-beta.9"
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    await settle(lab.hass)
    check(tablet, "0.1.0-beta.10")
    assert tablet.device.id == device.id and tablet.state("push_connected").state == "off"


async def test_offline_reload_restart_replay_and_wrong_home(release, tmp_path, unused_tcp_port):
    home = tmp_path / "home"
    other = tmp_path / "other"
    home.mkdir()
    other.mkdir()
    async with run_core(release, home, unused_tcp_port) as lab:
        phone = await lab.register("phone", version="0.1.0-internal.3")
        key, row, device = phone.key, phone.row.subentry_id, phone.device.id
        await phone.subscribe(permissions=OFF)
        previous = snapshot("0.1.0-internal.3")
        await phone.report(**previous)
        await phone.report(display_mode="Phone", view_installed="0.1.0-internal.4")
        ids = phone.entities()
        assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
        await settle(lab.hass)
        check(phone, "0.1.0-internal.4")
        await phone.subscribe(permissions=OFF, app_version=phone.row.data["app_version"])
        assert not (await phone.send("report", status=previous))["success"]
        await phone.subscribe(app_version="0.1.0-internal.5")
        check(phone, "0.1.0-internal.5")
    async with run_core(release, home, unused_tcp_port) as lab:
        phone = Client(lab, "ignored", "ignored", "ignored", key)
        check(phone, "0.1.0-internal.5")
        assert phone.device.id == device and phone.row.subentry_id == row
        assert phone.entities() == ids
        assert phone.state("diag_view_installed").state == "unavailable"
        await phone.subscribe(permissions=OFF, app_version=phone.row.data["app_version"])
        assert not (await phone.send("report", status=previous))["success"]
        check(phone, "0.1.0-internal.5")
        assert "find_phone" not in phone.entities()
    async with run_core(release, other, unused_tcp_port) as lab:
        local = await lab.register("other", version="0.2.0")
        visitor = Client(lab, "Office", "Pixel Tablet", "0.1.0-internal.5", key)
        assert (await visitor.open(app_version="0.3.0"))["error"]["code"] == "not_registered"
        assert len(lab.view.subentries) == 1 and not visitor.device
        check(local, "0.2.0")
