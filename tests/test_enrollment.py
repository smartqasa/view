"""Test authorized enrollment in a real Core, using an isolated release key and catalog."""

import json
from base64 import b64encode
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from conftest import Client
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.util import dt as dt_util


@pytest.fixture
def catalog(release, monkeypatch):
    from custom_components.smartqasa_view import enrollment as qr

    key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(qr, "KEY", key.public_key())
    png = (release / "custom_components/smartqasa_view/brand/icon.png").read_bytes()

    def release_row(code, version):
        return {
            "version": version,
            "code": code,
            "size": 100,
            "signer": qr.SIGNER,
            "admin": qr.ADMIN,
            "apk_sha256": "a" * 64,
            "apk_url": f"{qr.DOWNLOAD}/v{version}/View-Android-{version}.apk",
            "qr_sha256": sha256(png).hexdigest(),
            "png": b64encode(png).decode(),
        }

    def sign(payload):
        data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return {
            "payload": deepcopy(payload),
            "signature": b64encode(key.sign(data)).decode(),
        }

    payload = {
        "schema": 1,
        "revision": 1,
        "channels": {
            "stable": release_row(50, "0.1.2"),
            "beta": release_row(53, "0.1.3-beta.3"),
        },
    }
    return qr, payload, sign


@pytest.mark.parametrize(
    "key,value",
    [
        ("signer", "0" * 64),
        ("admin", "other"),
        ("apk_url", "https://example.com/x"),
        ("png", "Zg=="),
        ("qr_sha256", "0" * 64),
        ("version", "0.1.3-beta.3"),
        ("size", -3),
        ("code", True),
        ("siteToken", "unexpected"),
    ],
)
def test_bad_release(catalog, key, value):
    qr, payload, sign = catalog
    payload["channels"]["stable"][key] = value
    with pytest.raises(ValueError):
        qr.verify(sign(payload))


@pytest.mark.asyncio
async def test_admin_enrollment_cache_withdrawal_and_rollback(
    lab, catalog, monkeypatch
):
    qr, payload, sign = catalog
    envelope = sign(payload)
    calls = []

    async def fetch(hass):
        calls.append(hass)
        if envelope is None:
            raise TimeoutError
        return envelope

    monkeypatch.setattr(qr, "_download", fetch)
    await lab.setup()
    operator = Client(lab, "Installer", "Tablet", "Demo")
    await operator.connect()
    user = await lab.hass.auth.async_create_user("Guest", group_ids=[GROUP_ID_USER])
    refresh = await lab.hass.auth.async_create_refresh_token(
        user, client_id="http://127.0.0.1/"
    )
    guest = Client(lab, "Guest", "Tablet", "Demo")
    guest.token = lab.hass.auth.async_create_access_token(refresh)
    await guest.connect()
    command = "provision_tablet"
    assert not (await guest.send(command))["success"]
    assert not (await operator.send(command, channel="custom"))["success"]
    assert not calls
    stable = (await operator.send(command))["result"]
    assert stable["channel"] == "stable" and not stable["cached"]
    assert (
        stable["image"]
        == "data:image/png;base64," + payload["channels"]["stable"]["png"]
    )
    beta = (await operator.send(command, channel="beta"))["result"]
    assert beta["channel"] == "beta" and beta["version"] == "0.1.3-beta.3"
    envelope["payload"]["channels"]["beta"]["png"] = ""
    assert (await operator.send(command))["result"]["cached"]
    envelope = None
    assert await lab.hass.config_entries.async_reload(lab.view.entry_id)
    assert (await operator.send(command, channel="beta"))["result"] == {
        **beta,
        "cached": True,
    }
    payload["revision"] = 2
    old = deepcopy(payload)
    payload["channels"]["stable"] = {"withdrawn": True, "code": 50}
    envelope = sign(payload)
    assert (await operator.send(command))["error"]["code"] == "enrollment_withdrawn"
    for revision, code in [(1, 50), (2, 50), (3, 49), (3, 50)]:
        old["revision"] = revision
        old["channels"]["stable"]["code"] = code
        envelope = sign(old)
        assert (await operator.send(command))["error"]["code"] == "enrollment_withdrawn"
    assert (await operator.send(command, channel="beta"))["result"]["cached"]
    lab.view.runtime_data.enrollment.verified_at = dt_util.utcnow() - timedelta(days=31)
    assert (await operator.send(command, channel="beta"))["error"][
        "code"
    ] == "enrollment_unavailable"


@pytest.mark.asyncio
async def test_offline_without_cache(lab, catalog, monkeypatch):
    qr, _, _ = catalog

    async def offline(_hass):
        raise TimeoutError

    monkeypatch.setattr(qr, "_download", offline)
    await lab.setup()
    client = Client(lab, "Installer", "Tablet", "Demo")
    await client.connect()
    assert (await client.send("provision_tablet"))["error"][
        "code"
    ] == "enrollment_unavailable"


@pytest.mark.asyncio
@pytest.mark.parametrize("edition", ["home", "community", "pro", "unknown", None])
async def test_appearance_hint_is_independent_of_authorization(lab, edition):
    root = Path(lab.hass.config.config_dir)
    if edition:
        for name, text in (
            ("www/smartqasa/portal/edition.txt", edition),
            ("smartqasa/packages/configuration.yaml", ""),
        ):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    await lab.setup()
    client = Client(lab, "Installer", "Tablet", "Demo")
    await client.connect()
    result = (await client.send("challenge"))["result"]
    assert result["suite"] is (edition in ("home", "community", "pro"))


@pytest.mark.asyncio
async def test_home_marker_without_suite_package_is_not_a_suite_home(lab):
    marker = Path(lab.hass.config.config_dir) / "www/smartqasa/portal/edition.txt"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("home")
    await lab.setup()
    client = Client(lab, "Installer", "Tablet", "Demo")
    await client.connect()
    assert (await client.send("challenge"))["result"]["suite"] is False
