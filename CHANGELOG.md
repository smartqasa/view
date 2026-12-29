# SmartQasa View releases

## 0.14.6 · Face recognition timing preview

Set the scan intervals, repeat reporting interval and new visit timeout for
the home in the SmartQasa View integration options. Compatible tablets apply
changes on their next sync.

By default, awake tablets on external power monitor motion continuously and
check faces every 2 seconds while someone is present. Battery checks stay at
15 seconds. During a visit, tablets report repeat matches at most once a
minute. A change of person or a return after two empty scans still triggers
an immediate report. The fallback for a new visit is now 30 minutes without
a confirmed match. Portal controls how long the photo stays visible.

## 0.14.5 · Suite Home compatibility preview

View now recognizes Suite Home alongside Suite Pro and older Community
installations. The registered app can display the matching startup mark.
This appearance hint leaves registration and device permissions unchanged.

## 0.14.4 · Home Assistant person enrollment preview

Face enrollment now uses Home Assistant people exclusively. Compatible View
Kiosk tablets show **Register a person** only when someone in the home
still needs to enroll. Each person enrolls once for participating tablets.
Existing linked profiles and tablet switches keep their settings.

If an automation filters the **Person recognized** event by `kind`, remove
that filter. The event now identifies the linked person by `person_entity_id`
when available. The tablet's sensor ID and recognition time are unchanged.

## 0.14.3 · Face recognition preview

Removed the separate command for sharing a saved face. New enrollments on
compatible View tablets already cover all current and future participating
tablets in the home. Existing profiles keep their permissions.

## 0.14.2 · Household recognition preview

Compatible View Kiosk betas add a Face recognition switch and a Last
recognized person sensor for each participating tablet. The switch waits for
the tablet to confirm the change. Pausing recognition clears that tablet's
last match and preserves the existing enrollment permissions.

Existing profiles keep their original tablet list. With the participant's
consent, a tablet on that list can extend sharing to all current and future
enabled kiosks in this home. New enrollments also support that choice.

The sensor records the linked person entity ID or `person` if the entity is
unavailable. Each confirmed match updates `recognized_at` in UTC.
The `smartqasa_view_person_recognized` event fires for a first match, a
different profile, or a return after absence or a minute without a match.
The sensor outlasts Portal's photo timeout. Home Assistant history may retain
earlier readings. Use recognition only for personalization.

## 0.14.1 · Local face personalization preview

Face personalization now works over a direct local HTTP connection on
compatible View Kiosk beta builds. On this route, View authenticates and
encrypts face requests and replies separately. Existing HTTPS connections
continue to work. Keep the integration entry and current registrations.

The extra protection covers only the face messages. The rest of a plain
HTTP connection, including Home Assistant session credentials, remains
unencrypted. Use HTTP only on a trusted local network. Forwarded HTTP and
public HTTP routes are excluded. Keep face personalization off unless each
participant consents.

## 0.14.0 · Face personalization preview

Keep the existing View integration and device registrations. This preview
requires a compatible View Kiosk beta, an active HTTPS connection to Home
Assistant and a registered tablet that reports Kiosk mode. Face
personalization is off by default.

- Unlock View settings with the tablet PIN. With the person's consent, link a
  face to an existing Home Assistant person. The person needs no login.
- The tablet performs recognition locally. View stores encrypted numerical
  templates in Home Assistant. Only tablets enabled at enrollment receive the
  templates. Portal can display the linked person's avatar or an initial.
- Delete an enrollment in View settings to withdraw consent. Removing the
  integration deletes its active records. Home Assistant backups can contain
  both the records and their key. Restoring a backup can restore deleted
  profiles and prior tablet permissions.

Use this feature only for display personalization. Recognition cannot
authenticate a user or grant access.

## 0.13.4

Phone battery power now reports a power measurement in watts. Home Assistant
can resume long-term statistics for this sensor after the update. Keep the
existing device, sensor and statistics. There is no need to pair the phone again.

## 0.13.3

Update provisioned tablets to [View Kiosk 0.1.3](https://github.com/smartqasa/view-android/releases/tag/v0.1.3) or the matching Beta 8 build before upgrading the integration.
Keep the integration entry and device registrations in place. Check Device Owner and remote update permission on the device page after updating.

- Use the current device registration and permission reports for remote controls.
- Keep personal labels and visibility choices when the available controls change.
- Show screen capture only when the tablet can display its dashboard.
- Use Portal to manage its idle screen. View keeps its local display preferences separate.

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
