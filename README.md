# View for Home Assistant

SmartQasa View connects personal phones and kiosk tablets to Home Assistant. Register a device once, choose the permissions on it, then manage the supported controls from its Home Assistant device page. The integration runs independently of SmartQasa Suite.

[Installation and device guide](INSTALL.md) · [Tablet setup](INSTALL.md#provision-a-tablet) · [Report an issue](https://github.com/smartqasa/view/issues)

## Install the integration

[Open SmartQasa View in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=smartqasa&repository=view&category=integration)
or follow the [manual installation guide](INSTALL.md#manual-installation-of-the-integration-zip).
On older systems use HACS. Restart Home Assistant after installing.
For a new home, add **SmartQasa View** in **Settings → Devices & services** once,
then register each device from its app.

If an earlier Suite release manages View, [check who updates the integration](INSTALL.md#select-one-integration-updater)
before installing. Keep the existing entry and all device registrations.

## Compatibility

| Component | Support |
| --- | --- |
| Home Assistant | Tested with Core 2026.12.3 and Python 3.14 |
| Personal View | Registration, opt-in sensors, tracking, notifications and Android Auto |
| View Kiosk, Standard | Google Play tablet app, local Kiosk Mode and permitted remote controls with compatible clients |
| View Kiosk, Provisioned | Device Owner enrollment, verified lockdown, owner-only device management and signed updates |
| Older View clients | Existing version 1 registration and control protocol, with capabilities negotiated per session |

The two tablet installations share one experience. Actual Android ownership determines the additional protections. Existing managed builds update in place. Keep the same account, signing identity and installation data.

## Privacy and authorization

Registration uses the signed-in Home Assistant account. Remote actions require the corresponding device permission. Screen capture, Kiosk Mode changes and provisioning require a Home Assistant administrator. A local PIN protects device access and never elevates the Home Assistant user.

The integration retrieves a small signed catalog of public installer codes from GitHub after setup, every six hours and on enrollment requests. It sends no site token, device inventory or address in the request body. If the service is unreachable, an administrator can display a verified cached code for up to 30 days. A new tablet still needs access to the APK. The enrollment channel does not change the update preferences of any existing device.

## Build and verify


Use the separate View test environment in this directory on Linux with
Python 3.14.2 or later in the 3.14 series, libturbojpeg and a C++ toolchain
with Python development headers. These dependencies belong to the test
environment only.

```sh
uv venv --python 3.14 .venv
source .venv/bin/activate
uv pip install -r requirements-test.txt
python -m pytest -q
ruff check custom_components tests package_view.py
```

For browser coverage, install Playwright for Python and its Chromium browser
in the test environment, or set `VIEW_TEST_CHROMIUM` to an existing Chromium
executable with Playwright installed.

The tests unpack a fresh ZIP into disposable Home Assistant Core 2026.12.3
homes on loopback. They exercise native device rows, signed registration
and revocation, restart, status, notifications, optional location, Kiosk
permissions, managed protection, on-demand capture, explicit button targets
and saved opt-outs. [Device version tests](tests/test_device_version.py) cover
accepted status, version-only reconnects, delayed and invalid reports, and
persistence across restarts. [Battery tests](tests/test_battery.py) cover
retention, withdrawal, sensor settings and expiry of live permissions.
[Android Auto tests](tests/test_android_auto.py) cover per-phone layouts,
permission changes, disabled controls, stale state and signed one-time requests.
[Local management tests](tests/test_managed_lan.py) cover signed requests,
administrator access, revocation and app operations on trusted local HTTP.
The coexistence test loads Mobile App to check that
official Companion and earlier View registrations survive the transition.
Run with Chromium for the native navigation test.
