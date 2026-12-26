# Installing View for Home Assistant

## Choose the Android app

| Device | Install | Result |
| --- | --- | --- |
| Personal phone | View for Home Assistant from Google Play | Personal controls, sensors, notifications and optional tracking |
| Tablet already in use | View Kiosk for Home Assistant from Google Play | Standard Kiosk Mode, local PIN and supported remote controls |
| New or deliberately reset tablet | Scan the Provision Tablet code during Android setup | View Kiosk with Android Device Owner protection, reboot and managed updates |

An existing managed tablet keeps its package, signing identity, permissions, registration and update channel.
Use its installed updater. The Play apps cannot replace an enrolled installation in place.

## Select one integration updater

If Suite installed View, first check whether your Suite version still manages
the integration. Finish upgrading to a version that leaves View independent
before switching updaters. The change preserves the existing files and device
registrations. Keep your Home Assistant integration entry. If Marketplace
already manages View, continue using it.

- **Marketplace** — [Open SmartQasa View](https://my.home-assistant.io/redirect/marketplace_repository/?owner=smartqasa&repository=view&category=integration).
  If prompted, connect GitHub and add the repository as an integration.
  On older systems, add https://github.com/smartqasa/view as an integration
  in HACS under **Custom repositories**. Install SmartQasa View and restart
  Home Assistant.
- **Manual** — Follow the [ZIP installation instructions](#manual-installation-of-the-integration-zip).

On first installation, open **Settings → Devices & services → Add integration → SmartQasa View** as an administrator. Set up one entry for the home. Register each phone or tablet from the app after signing in. An ordinary Home Assistant account can register a device. Only grant the controls that device needs. Standalone operation needs no Suite, Portal, HA Utilities or Companion app.

## Provision a tablet

1. Use a second screen signed in as a Home Assistant administrator. Open **SmartQasa View → Provision Tablet**. A compatible View Kiosk drawer or Portal’s Administration menu can display the same code. A local PIN alone cannot authorize enrollment.
2. Check the version and channel. Stable is selected first. Choose Beta explicitly if you participate in testing. Use Retry to recheck the catalog. An offline screen can show its most recent verified code for up to 30 days. The new tablet still needs internet access to download the APK.
3. On a new or intentionally factory-reset supported Android tablet, tap the welcome screen six times, connect to Wi-Fi when prompted and scan the code. Completing setup makes View Kiosk the Android Device Owner. The code contains an installer address and digest, without home credentials.
4. Sign in to Home Assistant on that tablet, register it and configure the PIN and recovery method. Check ownership and the lockdown indicator separately before relying on enhanced controls.

If the code is withdrawn or unavailable, check connectivity and use Retry. Do not reset an existing tablet to update its app.

## Connect the device

### Open View settings

In all three apps, open the Home Assistant sidebar and
choose **View settings**. If Home Assistant shows its standard labels, use
**App settings** as a regular user or **Settings → Companion app** as an
administrator. When Suite Pro hides the sidebar on a live dashboard, use
**More → View settings** if the site permits More. Both Kiosk variants check the
local PIN. In the new drawer choose **Settings** for grouped controls
including **Android Settings** where available. **Reload Dashboard** and
**Exit View** are on the first screen. Settings remain available offline.

### Review permissions on the device

Review the selected permissions at registration. They vary by app, version
and Android management status. Revisit **View settings → Settings** to
change them. An upgrade preserves your choices. Remote Kiosk Mode
requires permission on the tablet and a working local PIN.

## Upgrading direct registrations

Keep existing 0.3.x through 0.4.3 registrations. Areas, device IDs, entity IDs,
custom names and native entity settings carry over. Home Assistant no longer
asks for a second set of permissions.

- If you never submitted the previous form, supported actions appear
  automatically. A previously enabled action still requires permission on
  the device.
- A saved form recorded every visible unchecked choice, including untouched
  boxes. Those actions stay disabled. To restore one, go to **Settings →
  Devices & services → Entities**, include disabled entities in the filter,
  open the entity settings, turn on **Enabled** and save. Allow the device to
  reconnect. For capture, check both **Screen capture** and **Last dashboard
  image**. For the finder, check **Find my phone** and **Stop ringing**.
  Hiding an entity only changes visibility.
- Before updating, check automations that call `button.press` for **Restart
  View**, **Clear View cache and reload**, **Reboot Android device**,
  **Find my phone** or **Stop ringing**. Specify the button entity ID or
  an explicit list of button entity IDs. Targeting only an area, device,
  group, label or all buttons cannot trigger these actions. **Screen capture**
  and **Kiosk Mode** still require a direct administrator action on one device.

### Installed View version

On the device page, **Device info → Firmware** shows the Android version at
registration and the last installed View build confirmed by this device.
For example, when beta.10 is installed and beta.11 is available, Firmware
stays on beta.10 until the device confirms beta.11 is installed.

- Compatible clients report the installed version when they reconnect, even
  with **Share with this home** off. This requires no additional permissions
  and shares no battery, location or other status data.
- The earlier Managed beta.11, View internal.4 and View Kiosk internal.1 update
  Firmware through a shared status report containing
  the installed version. If sharing is already on, open View in the foreground
  to let it report. The **View installed version** sensor can stay disabled.
- Until a valid version arrives, Home Assistant keeps the last confirmed
  version across restarts. Keep the existing registration.

### Phone sensors

Open **Settings → Devices & services → SmartQasa View** and select your
phone. Expand the disabled entities in **Sensors** and **Diagnostic**.
View lists 32 optional sensors and 113 optional diagnostics on an
identified personal Android phone, even when sharing is off. The page
also includes the existing View diagnostics and device tracker.
Keep your existing registration. Older clients must have reported Phone
mode at least once. Tablets keep their own controls.

In personal View, open **View settings → Settings → Status and location →
Phone sensors**. Select the readings for this home and turn on **Share
with this home**. New readings start off. View keeps existing choices.
Enabling a row in Home Assistant alone cannot start collection. If you
manually disabled an entity in Home Assistant, enable it there as well.

**Geocoded location** shows an address when available. The GPS device
tracker has a separate location setting. Other readings can depend on
Android permissions, hardware, a connected car or Health Connect data.
Older apps can send only the readings they support.

Open View to refresh all available readings. Check **Reported at** on each sensor.
A value can remain visible while View is in the background. Turning off
sharing clears the shared readings when the home receives the change.
Home Assistant history follows its retention policy.

On upgrade, the original tablet-only capture and maintenance indicators
on a phone move to the disabled list if they still have default settings.
You can re-enable them on the entity page.

### Sensor updates and Assist

In each View app, open **View settings → Settings → Status and location**.
Enable **Share with this home** and select **Background sensor updates** to
share eligible readings while the dashboard is closed. This is a separate
choice on the device. Select any optional phone sensors there too.

In Home Assistant, open the registered SmartQasa View device. An updated
client must report before its new entities appear.

- **Sensor update frequency** selects **Normal** (15 minutes, phone default),
  **Fast While Charging** (1 minute on power, 15 otherwise, tablet default)
  or **Fast Always** (1 minute). Power, screen and selected network changes
  can trigger an earlier report.
- **Update sensors now** requests a fresh sample when a live connection is
  available. The button and selector require status sharing and a foreground
  session or local background approval. Neither can turn sharing on.
- **Last sensor update** and **Last update trigger** describe the last
  accepted sample. A permissions heartbeat does not advance them. A reading
  may be older than the batch or unavailable due to Android permissions.

The live connection uses a status notification. When disconnected, Android
can delay scheduled checks beyond 15 minutes. Background readings cannot
authorize remote administration or turn on location tracking.

For Assist, assign the registered device to its Home Assistant area. Under
**View settings → Settings → Assist**, select an assistant, choose keyboard
or tap-to-talk input, and choose whether to play voice replies. **Use this
device’s area** passes the connected View device ID to Assist. It defaults
on for Kiosk and Managed, off on personal View. A tap starts the microphone.

### Connection and diagnostics

In View or View Kiosk, open **View settings → Connection
and diagnostics**. **Test connection** checks the route, sign-in and device
registration. **Persistent connection** controls background connectivity.
**Automatic** connects when an enabled feature needs it. **Always** can use
more battery and data. **Home Wi-Fi only** requires the saved trusted network
and permission for Android to identify it. Choose sharing permissions separately.

With **Share with this home** enabled, open the View device in Home Assistant.
The diagnostics section shows the following information.

- **Connection method** identifies the current route as internal, external or
  Home Assistant Link. View omits the server address and Wi-Fi network name.
- **Connection reliability** shows the percentage of successful connection
  attempts among the last 20 completed attempts, or fewer on a new device.
  Open the entity to see the attempts and successes. Without any attempts
  the percentage is unavailable.
- **Background operation restricted** reports whether Android restricts View
  in the background. **Last connection error** shows the most recent category
  of failure, which may predate the current connection.
- **Test notification** sends a fixed message to this device. Enable home
  notifications and Android notification permission first. The button requires
  an active connection and access to the device’s notification entity.
- **Last successful notification** gives the time Home Assistant received an
  Android `posted` result during the current session. The app’s initial receipt,
  a blocked delivery or a speech request cannot advance it. It gives no
  indication of whether someone read the message.

Disconnecting, withdrawing sharing or missing seven minutes of reports makes
these diagnostics unavailable. Android supplies fresh values on reconnect.
The notification timestamp starts again with the next confirmed post.
Home Assistant may keep previous readings in history.

### Battery level and charging

With **Share with this home** on, the device page keeps the last reported
battery percentage and charging state during inactivity and across restarts.
Check **Reported at** on the sensor. The device may be offline. After an
upgrade from 0.3.2, wait for a fresh shared reading. A version-only reconnect
supplies no battery data.

- Partial background reports preserve readings they did not sample.
- Turning off sharing clears the readings when Home Assistant receives the
  withdrawal. This can take until the device reconnects. Older clients that
  withdraw status in the background clear the readings too.
- Live status and related permissions still expire after seven minutes.
  A retained battery reading never authorizes a control.

## Switching from an earlier version

The following steps only apply to a home still using legacy View
registrations under Mobile App, such as Suite Pro Beta 0.1.22 with View 0.2.2.

1. Have compatible clients and matching backups ready. Record old areas,
   permissions, device IDs, entity IDs, notification targets, people,
   dashboards, scripts and automations that reference the old devices.
2. Update the integration using your [chosen updater](#select-one-integration-updater). Keep the existing View integration
   entry. On first load, 0.5.0 clears the old View shortcuts and controls.
   All original Mobile App registrations and their devices remain in place.
3. In the updated app, [open View settings](#open-view-settings).
   Choose **Register device**, review the name and status
   sharing choice, then confirm. Verify a new **Last check-in** if sharing
   status. Assign the area and review permissions in **View settings**.
   Each new device and its entities have new IDs. Home Assistant may
   append suffixes. History remains with the previous entities.
4. Update each reference, including the tracker assigned to a person, and
   use the new notification entity. For supported Companion options choose
   the new [per-device action](#companion-style-notifications). Existing
   Mobile App actions keep targeting their original registrations.
5. Retiring a previous View record in Mobile App is optional and manual.
   Stop the old client and check its dependencies and the app ID
   `com.smartqasa.view` before removing that record. Keep official Companion
   and all unrelated registrations. Restoring the previous configuration
   requires the matching backup and earlier versions.

## Tracking and notifications

Use personal View internal.13, View Kiosk internal.8 or the earlier Managed beta.21
with View 0.6.0. Location is optional and separate from device status.
Under **Status and location**, allow location access on the device. Choose
precise location and all-time access for background operation.

Personal View uses balanced updates, Home Assistant geofences and a fresh
fix when needed. It follows the experimental improved zone detection
setting in Home Assistant. **Zone Name Only** sends membership without
coordinates or a street address. The tracker becomes unavailable without
a valid report. Disabling sharing clears its current position.
Home Assistant history can persist.

Automatic high accuracy starts off. Select a zone or Bluetooth trigger on the
phone. With a positive range the trigger runs just outside a zone and stops
inside it. With zero range it runs inside. Android may delay crossings.

Allow **Remote location controls** to use **Request location**, the
**Live Tracking** switch and the **Live Tracking duration** number from the
device page. Choose 5–360 minutes in five-minute steps. The default is 30.
Ending the session leaves independently active automatic triggers in effect.
Kiosk and Managed omit automatic triggers. **Device Recovery** on an enrolled
Managed tablet allows remote location requests and timed tracking even when
routine sharing is off. It requires a separate choice on that device.

Send text with **Notifications → Send message** (`notify.send_message`).
Choose the device’s own `notify` entity. Enable home notifications and
the system notification permission on the device. The connected client
must be reachable. Offline messages are not queued. This text action never executes commands.

All three apps support **Find my phone**. Allow it in **View settings** and
grant Android notification permission. The device needs a delivery connection.
Ringing sets alarm volume to maximum and leaves it there. **Stop ringing**
ends the alert. Older direct clients, including beta.10, check finder permission
locally. Their buttons can remain available while connected even when the
device will refuse to ring.

### Companion-style notifications

All three Android products support the same per-device notification action
with a current app and integration. In the automation editor search for
**Send a notification to** and the device name. Select the **via View**
action. Its name starts with `notify.view_`, for example
`notify.view_office_tablet`. Check the name again after renaming a device.
Each action targets just that registration. Disabling the device’s
`notify` entity removes its action. Existing Companion registrations
and the standard `notify.send_message` text path remain independent.
In View settings, **Notification actions** and **Notification images**
start enabled with home notifications. Turn on **Spoken announcements**
separately for speech. Anyone nearby may hear it while the device is locked.

For a garage reminder, replace both the action and camera with your own.

```yaml
- action: notify.view_office_tablet
  data:
    title: Garage
    message: The garage door is still open.
    data:
      tag: garage_door
      channel: Garage
      importance: high
      image: /api/camera_proxy/camera.garage
      clickAction: /lovelace/garage
      timeout: 900
      confirmation: true
      actions:
        - action: REMIND_LATER
          title: Remind me later
          authenticationRequired: true
        - action: URI
          title: View camera
          uri: /lovelace/garage
```

Send another message to the same device with the same `tag` to replace it.
When the door closes, use the same action to clear the reminder.

```yaml
- action: notify.view_office_tablet
  data:
    message: clear_notification
    data:
      tag: garage_door
```

The inner `data` mapping accepts these [Companion options](https://companion.home-assistant.io/docs/notifications/notifications-basic/).

- Use `group` to group alerts. A `persistent` notification needs a `tag`.
  Use `sticky`, `alert_once`, `subject`, `color` or `visibility` as needed.
  Private visibility is the default.
- Configure a custom `channel` with `importance`, `ledColor` or
  `vibrationPattern`. Android and the user control an existing channel.
  Send `message: remove_channel` with `data.channel` to remove a custom channel.
- `timeout` controls display time and positive `ttl` discards stale deliveries.
  Both use seconds. A zero TTL uses the live connection. `priority` accepts
  `normal` or `high`. View sends directly over the authenticated subscription.
  There is no cloud queue.
- Set `clickAction` or `url` to a relative Home Assistant dashboard path.
  Use `/smartqasa-portal` to open Portal.
  A `URI` button uses `uri` and opens the page locally. View restricts
  `image` to its active Home Assistant origin and camera or image proxy,
  `/local/` or `/media/` paths.
- Send `message: TTS` with `data.tts_text` to request speech and optionally
  choose `media_stream: music_stream` or `alarm_stream`. Android volume and
  the device's speech settings still apply. To stop this home's notification
  speech, send `message: command_stop_tts` through the same `notify.view_*`
  action. This leaves Assist, music and other apps alone.

#### Display options in View 0.9.0

Update the integration and Android app, then let the device reconnect.
Older apps retain their existing options. Home Assistant rejects new
options and `command_stop_tts` if the app has not advertised support.

- For a countdown, set `chronometer: true` and `when` to the target time
  in Unix seconds. Set `when_relative: true` to use an offset in seconds
  instead. Negative offsets start a count up. View accepts relative times
  up to 28 days in either direction. Set `timeout` separately if the
  notification should disappear when the timer ends.
- Set `progress` between zero and `progress_max` (default 1), or set
  `progress_indeterminate: true` while the total is unknown. Update the
  same `tag` to advance the bar. Send `progress: -1` to remove the bar.
- Use `notification_icon: mdi:cellphone` for a status bar icon. For a
  larger picture use `icon_url` with a relative path under `/local/`,
  `/media/` or the Home Assistant camera or image proxy. Omit credentials
  and access tokens. View uses the connected home and the device's
  **Notification images** setting.
- Write formatting directly in `message`, such as `<b>Ready</b><br>At the gate`.
  View supports emphasis, underlining, strikethrough, paragraphs, line
  breaks and simple text color spans. Unsupported markup appears as text.
  `notify.send_message` always treats the message as plain text.

```yaml
- action: notify.view_office_tablet
  data:
    message: "<b>Transfer</b> in progress"
    data:
      tag: file_transfer
      progress: 6
      progress_max: 32
      notification_icon: mdi:file-download
      alert_once: true
```

#### Actions and events

Supply up to three [buttons](https://companion.home-assistant.io/docs/notifications/actionable-notifications/)
in `actions`. A named button fires `mobile_app_notification_action` with
`device_id`, `action` and any `tag` and `channel`. Use `action: REPLY`
or `behavior: textInput` for an inline response in `reply_text`.
Match the device ID and action in an automation and check that its condition
still holds. A button does not execute a Home Assistant service by itself.
Use unique action IDs for concurrent requests. The first accepted response
consumes all buttons on that message. Replacement, clearing, removal of the
registration, an integration reload, timeout or 24 hours invalidates them.

When someone swipes away a posted `notify.view_*` alert or uses **Clear all**,
`mobile_app_notification_cleared` identifies the device by `device_id` and
includes the original `tag` and `channel` if supplied. One event can fire per
dismissed alert. Home Assistant accepts only the first dismissal or button
response for each confirmed receipt. Remote clears, replacement, timeout
and blocked notifications never generate dismissal events. Both the app
and the integration must support this feature.

With `confirmation: true`, `mobile_app_notification_received` confirms receipt
by the app. Separately, `smartqasa_view_notification_status` reports
`posted`, `blocked`, `cleared`, `speech_requested`, `speech_stopped`, `failed`
or `channel_removed`
when the device responds. These two events include the registered device ID
and optional tag and channel. They omit message contents. Android accepting
an alert does not prove that someone saw it or heard speech. Home Assistant
may retain automation traces and reply text. Avoid sending secrets.

#### Show camera

In a Home Assistant automation, choose a person sensor changing from Off
to On. Add **SmartQasa View → Show camera**. Choose the destination
tablets, the live camera and, optionally, a single lock. For example,

```yaml
actions:
  - action: smartqasa_view.show_camera
    data:
      device_id:
        - REPLACE_WITH_VIEW_TABLET_DEVICE_ID
      camera: camera.doorbell
      lock: lock.entry
      duration: 30
      wake: true
      fullscreen: false
```

Use a compatible View tablet on the Portal dashboard with remote display
access and an active connection. Both the caller and the tablet must have
access to the chosen entities. Unavailable devices are skipped. If a selected
lock is unavailable the request cannot be delivered. No alert is queued for
a disconnected tablet. Wake dismisses the Portal screensaver. It does not
power on a locked or sleeping Android device.

The tablet plays one short chime when the popup opens, subject to Android
notification volume and Do Not Disturb. Camera audio starts muted.
The popup closes after 5–300 seconds of inactivity (default 30). Touching the video or using the controls restarts that countdown on that tablet.
Another detection on the same camera refreshes the countdown without a second chime.
Tap **Listen** to hear the visitor. **Mute** silences only the camera.
The slider below the video adjusts Android Media volume for this tablet, including
other media. Moving it leaves the camera's mute setting and the notification
chime volume unchanged. **Talk** requires a compatible View build, microphone
permission, WebRTC and two-way audio on the Home Assistant camera. If needed
enable **Two-way audio** in Home Assistant Labs. Tap again to stop talking.
Closing the popup stops the stream and microphone. The automation never
operates the lock. During live video tap **Unlock**, check the door name and confirm
with **Confirm**. Tap **Cancel** to leave the lock unchanged. Existing
access restrictions apply. Groups and locks requiring a code are excluded.

## Android notification commands

For a supported [Companion command](https://companion.home-assistant.io/docs/notifications/notification-commands/),
change the action to your device’s `notify.view_*` action. Keep the same
`message` and nested `data`. For example, the first action requests a sensor
refresh. The second sets a tablet’s media volume to Android step 6.

```yaml
- action: notify.view_office_tablet
  data:
    message: command_update_sensors

- action: notify.view_office_tablet
  data:
    message: command_volume_level
    data:
      media_stream: music_stream
      command: 6
```

| Message | Fields inside the nested `data` |
| --- | --- |
| `command_update_sensors` | None. Requires remote sensor controls. |
| `request_location_update` | None. Requires remote location controls. |
| `command_high_accuracy_mode` | Set `command` to `turn_on`, `turn_off`, `force_on` or `force_off`. For the sampling interval use `command: high_accuracy_set_update_interval` and `high_accuracy_update_interval` in seconds from 5 to 86400. Requires Live Tracking access. |
| `command_volume_level` | Set `command` to an Android volume step and `media_stream` to `music_stream`, `alarm_stream`, `call_stream`, `dtmf_stream`, `notification_stream`, `ring_stream` or `system_stream`. The device limits the range. |
| `command_screen_brightness_level` | Set `command` to an integer. The range is 0–255. |
| `command_screen_on` | No fields to restore a blanked View dashboard. Android stays locked if the device is locked. Optional `command: keep_screen_on` also requires access to Keep awake. |
| `command_persistent_connection` | Set `persistent` to `always`, `home_wifi`, `screen_on` or `never`. Requires an administrator or a system automation and permission on the device. |

Update the integration to 0.11.0 and install a matching app, then reconnect.
Volume and display commands require an available control on View Kiosk.
The same device permissions and Home Assistant entity permissions apply
as when using the corresponding controls directly. Commands also accept
`ttl`, `priority` and `confirmation`. Unsupported commands or invalid fields
produce an action error before delivery.

For these commands, `smartqasa_view_notification_status` can report
`command_accepted`, `blocked`, `unsupported` or `failed`. Acceptance means
the app accepted the request. Check the resulting sensor or device state
to verify completion.

Manual high accuracy uses the device's Live Tracking timer (30 minutes by
default, six hours maximum). Configured Personal zone or Bluetooth triggers
can take over. Brightness applies to the View window. To allow connection
commands, enable **Allow connection commands** in **Connection and diagnostics**.
Selecting `never` can prevent further commands until View is open again.

## NFC tags

On an NFC-equipped Android device, enable NFC in Android settings and open
**View settings → NFC tags**.

- Choose **Write a tag** to use a generated ID or one from Home Assistant.
  Hold the device against a writable tag. Replacing or formatting a tag erases
  its contents. Writing alone leaves automations idle.
- Choose **Scan a tag** to send one scan to this home. Home Assistant’s
  standard tag trigger can filter on the tag ID and the registered View device.
  A scan can immediately run automations. Use only tags you trust.

Use 1–128 characters with no leading or trailing whitespace, control characters,
URL separators or percent signs. A single dot and two dots are reserved.
Anyone with a reader can copy a tag ID. Keep credentials off the tag.

Each scan requires a fresh authenticated connection. View never queues scans.
If the result is unconfirmed, check Home Assistant before scanning again.
The automation may already have run.

## Control a kiosk

Both View Kiosk variants can share status and accept authorized remote actions. Choose permissions on the tablet. Older app versions advertise fewer controls. Unavailable readings never confirm a successful change.

### Kiosk Mode

Set a local PIN, check recovery and enable remote Kiosk Mode access on the tablet. With the dashboard open and status sharing enabled, a Home Assistant administrator can use the Kiosk Mode switch directly on one tablet’s device page. The switch waits for a fresh acknowledgement. It cannot be used by an automation to bypass local consent.

Standard protects the app’s drawer and exit. Android system navigation may remain available. On a provisioned device, Android lockdown confirms actual lock task enforcement. Device Owner is a separate diagnostic. Owner-only features remain unavailable on an unprovisioned device even if the APK supports enrollment. A previously enrolled app may still report only Kiosk protection.

### Display and updates

Use View Kiosk’s own screensaver on ordinary Home Assistant dashboards. When Portal supplies the idle timer, its settings take priority, including Never. The tablet preserves local preferences for when it returns to another dashboard.

**Restart View** reopens the app. **Reboot Android** restarts the tablet and requires ownership. Both require the appropriate permission. On provisioned tablets enable **Remote updates** to check for and apply approved updates through the tablet’s selected channel. Keep the existing signing identity and installation. Standard installations update through Google Play.

## Android Auto

Sign in to Home Assistant as an administrator and open **SmartQasa View**
(`/smartqasa-view`) in the sidebar. Choose a personal Android phone under
**View phone**. Each registration has its own layout. You can edit a phone’s
layout while it is offline. If it is missing, open View on the phone and
connect to this home. Tablet installations are excluded.

1. Under **Driving tabs**, create two to four tabs. Give each a short title
   of up to 14 characters, an icon and a grid or list layout.
2. Choose **Add control**. Select up to six entities per tab. Choose a label
   of up to 24 characters, an icon and what happens when you tap it. Drag
   controls to reorder them or use the arrow keys.
3. Check **Car preview** in wide and compact layouts, by day and by night.
   The preview uses Home Assistant states. Selecting a control in the
   preview opens its settings and leaves the device untouched. Android Auto
   determines the final appearance and how many items fit on the car display.
4. Choose **Save layout**. If someone else saved changes first, refresh
   the editor and review the latest layout before saving again.

| Entity | Available actions |
| --- | --- |
| Cover | Open, close or switch between open and closed |
| Light or switch | Turn on, turn off or toggle |
| Scene or script | Run |
| Lock, alarm control panel, sensor or binary sensor | Show status only |

Every control supports **Show status only**. Choose **Require confirmation**
to ask before sending a command. Review any scripts and scenes you expose,
since they can operate several devices.

If you use **App lock** on the phone, Android Auto is blocked unless you
choose **Allow Android Auto with app lock** for this home. Anyone using
the connected car screen can then see and use the saved controls without
unlocking View.

The car needs a connection to Home Assistant. A request uses the signed-in
phone user’s permissions. The editor does not grant that user additional
access. A phone cannot choose its own target or service. Home Assistant
checks the saved layout and the displayed state again before acting. If
either changed, refresh the display before trying again. Moving covers and
running scripts cannot be triggered again from the car.

## View apps

Sign in as a Home Assistant administrator and open **View apps** in the sidebar. In Portal, **More → Administration → View apps** opens the same panel.

Use a compatible provisioned View Kiosk build on an Android
Device Owner tablet. The Play apps and earlier Managed builds through beta.11 lack
this feature. Keep the dashboard open. The tablet can use a regular account with status sharing off.
Kiosk protection can stay on and settings can stay locked during installation.

**Set up once.** Enable **Remote app management** in the **Apps** section of View settings for
this home. To use local HTTP, first select the trusted home network and turn
on **Local HTTP access** under **Remote administration**. If app management
was already enabled for HTTPS, turn it off and back on to include local access.

**Trusted local HTTP.** Use a provisioned View Kiosk build with signed local app
management. Connect directly using a private address or `.local` name.
The HTTP panel only shows tablets using signed local connections. Use
verified HTTPS for other tablets, reverse proxies or access outside the
trusted network.

The tablet remembers the home’s signing key on first local use. If that key
changes, check the server before restoring the original key from a trusted
backup or registering again. HTTP leaves logins, browser requests and app
details unencrypted. Someone intercepting traffic could read sessions or
alter an administrator’s request.

### Install, update or remove an app

- **Install or update.** Select one tablet, paste a direct public HTTPS link
  to a signed `.apk` from a trusted publisher and press **Install**. Use a
  single APK up to 200 MiB without credentials, query or fragment. Wait for
  Android to confirm the installed version.
- **Remove.** Select one tablet and press **Show eligible apps**. Check the
  app and version in the temporary list. **Uninstall from tablet** immediately
  requests removal, including deletion of that app’s local data.

The panel keeps no catalog and cannot launch apps or update View itself.
Portal app shortcuts still open apps only on the device where someone taps.

## Screen capture

Check **Screen capture** in **View settings** on the kiosk. The tablet
account can be a regular user. Granting permission never requests a capture.

An administrator presses **Screen capture** on one device page. Under
**Sensors**, open **Last dashboard image** and check the timestamp. Allow
up to 30 seconds. An unsuccessful request can leave an earlier image visible.
Opening the image never requests another capture. Only the latest validated
image is held in memory. Anyone with image access or the current image URL
may see the dashboard. Keep the link private.

## Removal and reconnection

Use **Remove device** on the device page or **Delete** on the registration
menu to revoke one installation and remove its View entities. Reconnecting
cannot restore it. Registering again with a new key creates a new device.
Removing the integration removes all its View registrations. Neither action
changes devices in Mobile App.

A normal restart, reconnect or update that preserves the key and Home
Assistant user keeps device identity and settings. Losing the installation
key or clearing app storage requires explicit registration again.

## Manual installation of the integration ZIP

For a standalone manual install, download the release archive named `smartqasa_view-<version>.zip`. It contains a config-root-relative `custom_components/smartqasa_view/` directory. Replace only that directory. Keep Home Assistant’s registry, config entries and storage intact. Restart Home Assistant and confirm the expected integration version. If the entry already exists, use it.

When upgrading an existing home, confirm the registered device names and their entity IDs, then verify permissions and reconnection before changing anything else. If a file has a local edit, resolve its ownership before installing. Never run two updaters for the same directory.
