# SmartQasa View integration for Suite

Follow the [Suite setup and cutover guide](INSTALL.md) for Community and Pro,
including both betas. View 0.11.0 registers its own devices over Home Assistant’s
authenticated WebSocket API. It works without Mobile App.
Administrators can edit the [Android Auto layout](INSTALL.md#android-auto)
for each personal View phone in the **SmartQasa View** sidebar panel.
[View apps](INSTALL.md#view-apps) handles app management on Managed tablets.
Each compatible client registers explicitly. Personal View, View Kiosk
and View Managed share this integration. Only View Managed uses QR
enrollment. Choose access in **View settings** on each device. Supported
controls appear automatically on its Home Assistant device page.
On eligible tablets the administrator-only **Kiosk Mode**
switch changes protection while keeping the configuration and PIN intact.

## Connection diagnostics and NFC

Open the device in Home Assistant to check [connection reliability and
notification delivery](INSTALL.md#connection-and-diagnostics). The Android app
also supports [Home Assistant NFC tags](INSTALL.md#nfc-tags) on devices with an
NFC reader. Scans use Home Assistant’s standard tag trigger and identify the
registered View device.

## Reading updates

Use **Last sensor update** and **Last update trigger** for new sensor samples.
**Last check-in** also includes device status reports. By default, a retained reading's
`reported_at` now gives the report that introduced its current value. It
does not give the measurement time of a cached Android reading. Withdrawing
a reading removes its restore key. A background handoff cannot resample it
or move its time forward.

If an automation relies on `reported_at` advancing on unchanged values, open
**Settings → Devices & services → SmartQasa View → Configure** and enable
**Update unchanged readings on every report**. This can increase history
activity. Sensor selection remains on each phone.

## Keep the two packages in sync

The [source ledger](../../SOURCES.md) records the independent View revision.
Version 0.5.0 of this integration came from the View project's
`home-assistant/` directory. View 0.6.0 adds zone reporting and timed Live Tracking.
View 0.7.0 adds [Companion-style notifications](INSTALL.md#companion-style-notifications)
for all three products, alongside the standard text notification entity.
View 0.8.0 adds [background sensor updates and Assist area context](INSTALL.md#sensor-updates-and-assist),
connection diagnostics, NFC tags and the per-phone Android Auto editor.
View 0.9.0 adds [notification timers, progress and icons](INSTALL.md#companion-style-notifications),
formatted messages, dismissal events and a command to stop spoken announcements.
View 0.10.0 adds [Android notification commands](INSTALL.md#android-notification-commands)
using the existing per-device action and the corresponding device permissions.
View 0.11.0 adds [Show camera](INSTALL.md#show-camera) for one or more
connected View tablets running Portal.
Use the original `package_view.py` here to
reproduce the separate integration ZIP from exactly the same source.
From this directory run the following with standard Python.

```sh
python3 package_view.py
sha256sum build/smartqasa_view-0.11.0.zip build/smartqasa_view-0.11.0.inventory.json
```

The View 0.11.0 ZIP has SHA-256
`e5f5691f1f2ea416a0d05084f563198eb4bd831dffdeac9dde32aacfee05dc9d`.
Its sorted JSON inventory has SHA-256
`3517ff4f9e1a2b1b075eb515de5bf48351459e6647882a309e88d50b913096fb`.

The View 0.10.0 ZIP has SHA-256
`ad8d6e7e5e93f0e2f51a76490312498d4716214ed5e6d0eb184cb71a96bdb49a`.
Its sorted JSON inventory has SHA-256
`6a2b561bf3eb2ff95429855981af626bd00dbfb8c9223ebcaf36b596ef830760`.

The View 0.9.0 ZIP has SHA-256
`a1fa4a68f05fdf4f19eaa89850769a21a9d6234a62415f8f1585f082af77eff4`.
Its sorted JSON inventory has SHA-256
`d2c46d4ac01a6bf448f0b70b66325691b793e8c2d5917420d32665adfd777b4d`.

The View 0.8.0 ZIP has SHA-256
`553a320d2e0b09ff5bc072fbbdb9e791cccbd9a6eddcccbeef078c6ec21c8750`.
Its sorted JSON inventory has SHA-256
`22bf985593e52c3bce1d0e2ca7155092ad90ca5d9b524db075dfa7a73d6a8c83`.

The Suite 0.7.0 ZIP has SHA-256
`c8a0ff2a9b45332ac80f1099ce1fbb4590cadb17b6669209d5419b881721bb8f`.
Its sorted JSON inventory has SHA-256
`92618a20d45d0b3a54750ea037f110f8441627fb1439b2ec92c14d73170f5401`.

The Suite 0.6.0 ZIP has SHA-256
`81363438d5ffd4a91245c0a4c830309302095da526db254abc23f9c2b6b9280c`.
Its sorted JSON inventory has SHA-256
`79cdd9f00ffdbc4b097e569ef33036a715d639bce79dfa85283a49f6bd43861c`.

The Suite 0.5.1 ZIP has SHA-256
`0b0d27547e7596c7827406b704842581ca6bdcdc9c18caf0b66df4f05043bd86`.
Its sorted JSON inventory has SHA-256
`94f4c190fbc82e41e52263f9f2a93a17e5e7209ebfc630dc7f24bb8cd88bc372`.

The original 0.5.0 ZIP has SHA-256
`5d079fb24d7cbc5db4c83b40d3d5906d365a901704bd802303b8fcbb14bb09d9`.
Its sorted JSON inventory has SHA-256
`6928f71f02519d0b32f9e8a49b93e5a97d3bed1f93676e3e00e7aba5dc02c57a`.

The 0.4.3 ZIP has SHA-256
`a0b544a460ff5304c32bec3650845d346a6c16e9f1a2fcd0d27b64511af199a7`.
Its sorted JSON inventory has SHA-256
`c11e7db6dc95e7dc84175713ab795a18cb22634295421db7872ae69c145057ab`.

The 0.4.2 ZIP has SHA-256
`75e9b2d29c6949c1d19b285690ff4ecdc17b809f6b83971b9e2d3556a7dca534`.
Its sorted JSON inventory has SHA-256
`5477b0c097e7e6eb6fadc9f04146557bde1062247dc1f3a4779d562898d780ba`.

The 0.4.1 ZIP has SHA-256
`5269a84d6bd0f43eff694bf6383af568246e0fee3639abcc5c4052d4052fb174`.
Its sorted JSON inventory has SHA-256
`cf7bfc23714ce8d06c32f92bef5f9f114e7dc4d13550cc714c38352dcb1c18ad`.

The 0.4.0 ZIP has SHA-256
`a4b63696fa5bc48f725f68fd5aabd059c32962b24f9c35efcae050ee7ac95eea`.
Its sorted JSON inventory has SHA-256
`447453add100ef425deffe78a124c82d62b7bcbb94c710d0d430c4dded464bed`.

The 0.3.3 ZIP has SHA-256
`8e90b043c39696980e89b40de3a8c90277c414dad0f0f289d0ee8e1eaddb858b`.
The sorted JSON inventory of configuration-relative paths and SHA-256
values has SHA-256
`a633829b89f314142dada1bc02afd8058e81166816e5ebc44a40a04ec1817624`.

The 0.3.2 ZIP has SHA-256
`c43930a2f7ccb8b8920c2775dee3d965a8d4372f2357de7732bdaf3d4b5ee45a`.
The sorted JSON inventory of configuration-relative paths and SHA-256
values has SHA-256
`b9081579986a8cb62b3d3a2260d162da539c47e8b6a4b071eb95cffd21dc17fd`.

The 0.3.1 ZIP has SHA-256
`b67cac27186384c90839fc1055d78babeb66f0f3ba41bd5ac06de23224966fc6`.
The sorted JSON inventory of configuration-relative paths and SHA-256
values has SHA-256
`a0be85ac8c4261f7d6d7ac40362e35b8ee60d522bba3b99b59cac1b06dbe59a2`.

The 0.3.0 ZIP has SHA-256
`3f49f0248ed74dd50303136831dd182721224c7d648e6b69866bd82ff7e9577c`.
The sorted JSON inventory of configuration-relative paths and SHA-256
values has SHA-256
`e459c3a9f0f7b324abf5dfa30991bcb2ad9f6490d223955b5a73593aff0d1610`.

The 0.2.2 archive with direct device links has SHA-256
`4667f8dd410c9dd05485472e8b24254f59a6732245533edc59e9fcb5d8d62d2a`.
The 0.2.1 archive with Kiosk administration and dashboard capture has SHA-256
`d7b7f6566fe7a185de731de0208ec352fc8b3744bb9aff6d0133fcf9bce07846`.
The 0.1.0 archive with the revised connection guidance has SHA-256
`5af7777be528fbeb31286d83141c08046b636c414386a37e405bf84c9c67f9a3`.
The original 0.1.0 archive had SHA-256
`5717b0605e1b3aa6e87b796f4d0ab58db3b7f7acbda8fbd2158c140d1d57aa59`.
The ZIP contains the configuration-relative component, brand icon and
English translations. Build output is ignored by Git. Keep the ZIP, its
inventory and [setup guide](INSTALL.md) together for local distribution.

For an update, review the upstream component, manifest, packager, test
dependencies and tests together. Import them from one verified commit.
Record the source revision and compare every runtime file with its Git blob.
Rebuild the ZIP here and compare it and its inventory byte for byte with
the upstream artifacts. Neither the test environment nor the client apps
belong in Suite's runtime.

Update [the inventory](../../app/suite/view.py) only after reviewing the
changes. Keep the previous digest and version in `CATALOGS` for recovery.
Review packaging paths and the Docker allowlist when file types change.
Run `./scripts/check.sh` at the Suite root. Both editions compare the
installed component against a fresh archive. Publish Suite only under a
new version when a release is authorized.

## Test View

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

The managed installer in each edition validates the complete inventory.
When upgrading, retain old fingerprints for rollback. The legacy View files
`links.js` and `mobile.py` may be removed only when the preceding installation
managed the matching bytes. Leave edited or unrelated copies untouched.
