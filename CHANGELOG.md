# SmartQasa View releases

## 0.13.0 · Unreleased

- Use the current app protocol for registration, live status and notifications.
  Remote commands require explicit permissions on the device.
- Report Kiosk Mode, Android lockdown and Device Owner separately. An incomplete
  ownership report leaves remote kiosk changes, reboot and updates unavailable.
- Use the standard Home Assistant device and entity settings. The integration
  no longer interprets historical permission forms or screensaver commands.

For a managed tablet rollout, update the Android apps before the integration.
Confirm that a pilot tablet reports both Kiosk Mode and Device Owner, then
review its remote permissions on the tablet. Keep the existing integration
entry and registrations.

## 0.12.0

- Install the standalone Home Assistant integration. Preserve the existing domain, registration keys, device IDs, actions and protocol.
- Open **SmartQasa View → Provision Tablet** as an administrator. The signed installer catalog provides Stable and Beta codes. Existing tablet update settings stay unchanged.
- Use Kiosk Mode on compatible standard and provisioned clients. Android lockdown and device ownership have separate diagnostics. Earlier clients retain their supported controls.
- Use Screen capture for a single authorized image. Existing entity identifiers remain valid.
- Compatible clients can match their home’s appearance without relying on any dashboard PIN.

Tested with Home Assistant Core 2026.12.3. See the [installation guide](INSTALL.md) for update and recovery instructions.
