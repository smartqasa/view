# SmartQasa View for Home Assistant 0.11.0

Each installation needs a View client with direct registration v1. Before
upgrading from **0.3.0** or **0.3.1**, [review saved controls and automation
targets](#upgrading-direct-registrations).
Android beta.9 supports direct registration but predates the separate apps
and remote Kiosk protection. Android beta.8 and earlier use Mobile App.
If your home still relies on those clients, see [Switching from an earlier
version](#switching-from-an-earlier-version) before upgrading.

## Choose the Android app

- **View** is the personal app on Google Play.
- **View Kiosk** is the dedicated dashboard on Google Play. It protects
  settings with a PIN and needs no QR enrollment or device management.
- **View Managed** uses QR enrollment during initial Android setup on a
  supported, unconfigured device. The app becomes Android Device Owner.
  Suite Pro includes the code under **More → Administration → Provision Tablet**.
  Update existing devices in place through their original channels.
  Starting with beta.20, the same enrollment code works on supported tablets
  running Android 10 or later. Android 10 and 11 use their built-in setup flow.
  They support remote and automatic View updates and reboot after Device Owner
  enrollment. If already running beta.19 or earlier on Android 10 or 11, install
  the signed beta.21 APK over the existing app once. Keep the registration.
  Protected app launch requires Android 11 or later. Managing third-party apps
  requires Android 12 or later.
  On a new tablet, beta.19 starts View on boot and preselects remote controls
  and updates during setup. Review these choices before saving. Kiosk protection
  stays off until enabled. Updating an enrolled tablet keeps its saved choices.
  View Managed beta.18 adds local phase brightness and volume controls
  under **More → This Device**. On a trusted connection, Portal timers and
  alarms use Android’s Alarms volume while the dashboard stays open.
  View Managed beta.17 keeps the tablet’s current settings when you sign
  back in to the same home. Review any settings reset by an earlier build.
  It keeps the sign-in address introduced in beta.15. When upgrading from
  beta.14 or earlier, sign in again and review permissions. Keep the
  existing registration.

Update Suite before installing **View Managed 0.1.0-beta.21** or
**View Kiosk internal.4** if you use the Portal screensaver. Configure the timer,
display and motion sensitivity in the [Portal editor](../../app/CONFIGURATION.md#portal-screensaver).
These clients report motion when enabled and leave the timer to Portal.

New installs have a fixed configuration. Both Play apps can coexist. Personal
View and View Managed share a package ID with different signing keys, so
they cannot coexist or update one another.

## Install through SmartQasa Suite

Both Suite editions and their beta builds use the same integration.
Use a build that includes **View 0.11.0**. Suite supplies the files. It
does not install a client, enroll devices or grant remote permissions.

1. Back up Home Assistant and Suite, install or update Suite and start it.
   Wait for any Core restart and for Suite to report `installed` or
   `current`. Check `view_setup` in the Suite log. Refresh the browser.
2. As an administrator, open **Settings → Devices & services**. Keep the
   **SmartQasa View** tile if present. Otherwise select **Add integration →
   SmartQasa View** once for this home. Mobile App is optional.
3. In the compatible View app, sign in to this home, name the device and
   explicitly register it. A regular account works. Two devices can use
   the same account. Each installation keeps its own key for this home.
4. Under **SmartQasa View → Phones and tablets**, expand the registration
   if necessary. Tap the row showing the name, model and entity count to
   open the Home Assistant device page. Supported actions appear automatically
   under **Controls** and **Configuration**. Choose permissions in
   [View settings](#open-view-settings) on that device. **Add View device**
   explains where to start registration.

Use HTTPS or explicitly approve local HTTP for this home network in View.
HTTP carries login traffic, commands, location and images unencrypted.
App downloads still require HTTPS.

### Open View settings

In all three apps, open the Home Assistant sidebar and
choose **View settings**. If Home Assistant shows its standard labels, use
**App settings** as a regular user or **Settings → Companion app** as an
administrator. When Suite Pro hides the sidebar on a live dashboard, use
**More → View settings** if the site permits More. Both kiosk apps check the
local PIN. In the new drawer choose **Settings** for grouped controls
including **Android Settings** where available. **Reload Dashboard** and
**Exit View** are on the first screen. Settings remain available offline.

### Review permissions on the device

Review the selected permissions at registration. They vary by app, version
and Android management status. Revisit **View settings → Settings** to
change them. An upgrade preserves your choices. Remote Kiosk protection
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
  reconnect. For capture, check both **Capture screen shot** and **Last dashboard
  image**. For the finder, check **Find my phone** and **Stop ringing**.
  Hiding an entity only changes visibility.
- Before updating, check automations that call `button.press` for **Restart
  View**, **Clear View cache and reload**, **Reboot Android device**,
  **Find my phone** or **Stop ringing**. Specify the button entity ID or
  an explicit list of button entity IDs. Targeting only an area, device,
  group, label or all buttons cannot trigger these actions. **Capture screen shot**
  and **Kiosk Mode** still require a direct administrator action on one device.

### Installed View version

On the device page, **Device info → Firmware** shows the Android version at
registration and the last installed View build confirmed by this device.
For example, when beta.10 is installed and beta.11 is available, Firmware
stays on beta.10 until the device confirms beta.11 is installed.

- Compatible clients report the installed version when they reconnect, even
  with **Share with this home** off. This requires no additional permissions
  and shares no battery, location or other status data.
- View Managed beta.11, View internal.4 and View Kiosk internal.1 update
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

In personal View, View Kiosk or View Managed, open **View settings → Connection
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
2. Update Suite or follow the [standalone procedure](#manual-installation-of-the-integration-zip)
   if you manage the files yourself. Keep the existing View integration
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

Use personal View internal.13, View Kiosk internal.8 or View Managed beta.21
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
Volume and display commands require an available control on View Kiosk or
View Managed.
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

Volume, display, maintenance, cache clearing, reboot, updates and capture
require **View Kiosk** or **View Managed**. Enable status sharing and grant each
permission locally. Keep the dashboard in the foreground with dialogs closed.
Reboot and managed updates also require View Managed as Android Device Owner.
On beta.10 and earlier compatible managed clients, reboot requires **Remote
maintenance**. Remote updates can be off. On beta.11, finder and reboot have separate
permissions. Their grants expire after seven minutes without a new report.

Wait for a fresh Kiosk report after a restart. Keep **Last check-in**,
**Display mode** and the relevant diagnostics enabled. Withdrawing status,
disconnecting, receiving a Phone report or letting status expire cancels
pending administration and clears the saved image. Previously available
controls can remain listed as unavailable. Check the result after any action.

### Kiosk Mode

On eligible **View Managed** tablets, the **Kiosk Mode** switch under **Controls**
changes the tablet's **Kiosk protection**. Turning it on locks Android to the
dashboard. Turning it off releases that restriction. The app, configuration
and PIN stay unchanged. Google Play installs have no protection switch.

1. On a compatible Android Device Owner installation, set a PIN. Verify
   local recovery with that PIN while offline. Enable status sharing and
   explicitly allow remote changes to Kiosk protection on the tablet.
2. Return to the foreground dashboard. As a Home Assistant administrator
   with control access, open the tablet's device page. Use **Kiosk Mode**
   directly on one tablet. The tablet account may be a regular user.
   Automations and area, group or device targets cannot change protection.
3. Check **Kiosk protection** under **Diagnostic** for the reported result.
   **Remote Kiosk protection** shows permission. If the device does not
   confirm within 20 seconds, check the tablet before trying again.
   Commands do not queue for reconnection.

Older clients without these diagnostics have no switch. A fresh report
shows actual protection even if remote changes are disabled. An offline
tablet or stale report makes the switch unavailable.

### Display and updates

On a compatible tablet **View display** and **Display state** report
**Screensaver** when the Portal screensaver is visible. Select **Dashboard**
to return to Portal. Only Portal starts the screensaver on these clients.
Older clients can retain their own timer. View Managed beta.12 can remove
its blank cover but cannot dismiss the Portal screensaver remotely.

With **Remote updates** enabled on View Managed, **Automatic updates**
changes the overnight schedule. Wait for the tablet to report the change.
Google Play manages updates for the two Play apps.

After an explicit report, Home Assistant may disable unused Finder or GPS
entities and obsolete timer or volume controls. A temporary disconnect
does not trigger this change. User names, hidden entities and earlier
opt-outs carry over. Re-enabling a feature can trigger a brief integration
reload while its automatically disabled entities return.

## Android Auto

Sign in to Home Assistant as an administrator and open **SmartQasa View**
(`/smartqasa-view`) in the sidebar. Choose a personal Android phone under
**View phone**. Each registration has its own layout. You can edit a phone’s
layout while it is offline. If it is missing, open View on the phone and
connect to this home. View Kiosk and View Managed are excluded.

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

In either edition, sign in as a Home Assistant administrator and open
**More → Administration → View apps** in Portal. When the integration has
registered its panel, this opens the same page as **View apps** in the Home
Assistant sidebar (`/smartqasa-view-apps`). A Portal PIN alone cannot open it.

Use **View Managed beta.12** or a compatible later build on an Android
Device Owner tablet. The Play apps and View Managed through beta.11 lack
this feature. Keep the dashboard open. The tablet can use a regular account with status sharing off.
Kiosk protection can stay on and settings can stay locked during installation.

**Set up once.** Enable **Remote app management** in the **Apps** section of View settings for
this home. To use local HTTP, first select the trusted home network and turn
on **Local HTTP access** under **Remote administration**. If app management
was already enabled for HTTPS, turn it off and back on to include local access.

**Trusted local HTTP.** Use a View Managed build with signed local app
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

## Capture the dashboard once

Check **Capture screen shot** in **View settings** on the kiosk. The tablet
account can be a regular user. Granting permission never requests a capture.

An administrator presses **Capture screen shot** on one device page. Under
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

Use this procedure only where Suite does not manage the View files.

1. Back up Home Assistant and the existing component folder. Extract
   `smartqasa_view-0.11.0.zip` to a temporary folder. Replace only
   `/config/custom_components/smartqasa_view/` with the extracted
   `custom_components/smartqasa_view/` folder, leaving other integrations
   alone. This removes the obsolete `mobile.py` and `links.js` files.
2. Verify `/config/custom_components/smartqasa_view/manifest.json` shows
   0.11.0. Restart Core, refresh the browser and follow steps 2–4 above.
3. To uninstall a manually managed copy, remove the View integration entry,
   then delete only its component folder and restart Core.

Use one updater per home. Suite can adopt matching files. It backs up
and replaces differing files at paths it ships. Preserve customizations
elsewhere. Suite retires unchanged files from the previous managed inventory
and leaves unrelated files and edited retired copies alone.
