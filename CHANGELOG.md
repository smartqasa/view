# SmartQasa View releases

## 0.13.2 · Preview

**Update all provisioned tablets to View Kiosk 0.1.3-beta.5 or later first.**
Keep your existing View integration and registrations.

- Hide duplicate readings when their controls are already visible. Keep
  custom names and deliberate visibility choices.
- Show optional tablet diagnostics when they have something to report.
  Location, notification and screen capture permissions stay unchanged.
- Show **Screen capture** when the tablet is displaying its dashboard and
  allows capture. The button returns when you leave the screensaver.
- Distinguish a past service outage from a disconnected device in
  **Connection · Last error**.

## 0.13.0 · Preview

**Update every provisioned tablet to View Kiosk 0.1.3-beta.5 or later before installing this preview.**
Earlier builds cannot report Device Owner status. Their remote update and reboot
controls will be unavailable with this integration. Keep the existing View
integration entry and device registrations.

- Group volume, display, update and maintenance settings on the device page.
  Existing entity IDs and custom names are preserved.
- Show Assistant volume as a reading. Show Finder and tracking controls only
  when the device shares the corresponding features. Portal handles its own
  screensaver delay.

- Use the current app protocol for registration, live status and notifications.
  Remote commands require explicit permissions on the device.
- Report Kiosk Mode, Android lockdown and Device Owner separately. An incomplete
  ownership report leaves remote kiosk changes, reboot and updates unavailable.
- Use the standard Home Assistant device and entity settings. The integration
  no longer interprets historical permission forms or screensaver commands.

After the app update, check Kiosk Mode and Device Owner on the tablet’s device
page. To allow remote Kiosk Mode changes, review that permission on the
tablet. The local kiosk lock and PIN stay in place.

## 0.12.0

- Install the standalone Home Assistant integration. Preserve the existing domain, registration keys, device IDs, actions and protocol.
- Open **SmartQasa View → Provision Tablet** as an administrator. The signed installer catalog provides Stable and Beta codes. Existing tablet update settings stay unchanged.
- Use Kiosk Mode on compatible standard and provisioned clients. Android lockdown and device ownership have separate diagnostics. Earlier clients retain their supported controls.
- Use Screen capture for a single authorized image. Existing entity identifiers remain valid.
- Compatible clients can match their home’s appearance without relying on any dashboard PIN.

Tested with Home Assistant Core 2026.12.3. See the [installation guide](INSTALL.md) for update and recovery instructions.
