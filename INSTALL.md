# View device guide

[Quick start](README.md) · [Tablet setup](#provision-a-tablet) · [Permissions](#review-permissions-on-the-device) · [Sensors](#phone-sensors) · [Notifications](#tracking-and-notifications) · [Kiosk](#control-a-kiosk) · [Android Auto](#android-auto) · [Screen capture](#screen-capture)

## Choose the Android app

| Device | Install | Result |
| --- | --- | --- |
| Personal phone | View for Home Assistant from Google Play | Personal controls, sensors, notifications and optional tracking |
| Tablet already in use | View Kiosk for Home Assistant from Google Play | Standard Kiosk Mode, local PIN and supported remote controls |
| New or deliberately reset tablet | Scan the Provision Tablet code during Android setup | View Kiosk with Android Device Owner protection, reboot and managed updates |

The phone and standard tablet apps require access to their Google Play
listings. A provisioned tablet uses its own updater. Keep the installation
in place when updating it.

## Install the integration

**Updating provisioned tablets** — Update View Kiosk first. Confirm the tablet reports Device Owner and allows remote updates. Keep the existing installation, integration entry and registration. A new enrollment QR is only for initial setup.

Choose one method for your home. The integration works independently of
SmartQasa Suite.

- **Marketplace** — [Open SmartQasa View](https://my.home-assistant.io/redirect/marketplace_repository/?owner=smartqasa&repository=view&category=integration).
  If necessary, add `https://github.com/smartqasa/view` under **Custom repositories**,
  choose **Integration**, and install **SmartQasa View**.
- **Manual** — Follow the [file installation instructions](#manual-installation).

Restart Home Assistant. For a new installation, sign in as an administrator,
open **Settings → Devices & services → Add integration**, and choose
**SmartQasa View**. Use one entry for the home. Register additional devices
from the app. Multiple devices can use the same Home Assistant account.

## Provision a tablet

Use this option only for a dedicated tablet that supports Android enterprise
QR enrollment. Removing Device Owner management can require erasing the
tablet. For a tablet already in use, consider standard View Kiosk first.

1. Use a second screen signed in as a Home Assistant administrator. Open **SmartQasa View → Provision Tablet**. In Portal, the same code is available under **More → Administration → Provision Tablet**. A local PIN alone cannot authorize enrollment.
2. Check the version and channel. Stable is selected first. Choose Beta explicitly if you participate in testing. Use Retry to recheck the catalog. An offline screen can show its most recent verified code for up to 30 days. The new tablet still needs internet access to download the APK.
3. On a new or intentionally factory-reset supported Android tablet, tap the welcome screen six times, connect to Wi-Fi when prompted and scan the code. Completing setup makes View Kiosk the Android Device Owner. The code contains an installer address and digest, without home credentials.
4. Sign in to Home Assistant on that tablet, register it and configure the PIN and recovery method. Check ownership and the lockdown indicator separately before relying on enhanced controls.

If the code is withdrawn or unavailable, check connectivity and use
**Retry**. Do not reset an existing tablet to update its app.

**Privacy.** View fetches a signed catalog of public installer codes from
GitHub during setup, every six hours, and on enrollment requests. The
request body contains no home credentials, address, or device list.
Choosing a channel here does not change how existing tablets update.

## Connect the device

On the Android device, tap **Connect to my Home Assistant server**.
Select a discovered server or enter its address manually. Verify the home
before signing in. Name the device and choose **Register and share status**
or turn sharing off and choose **Register device**. A regular Home Assistant
account can register a device.

### Open View settings

Swipe left from the right edge of the dashboard or select **View settings**
in the Home Assistant sidebar. On a tablet, enter the local PIN when prompted.
Choose **Settings** to review the connection and permissions.

### Review permissions on the device

Choose which features to enable for this home. Location, notifications,
status reporting and remote controls have separate settings. Some also
require Android permissions. Check **Settings → Devices & services →
SmartQasa View** in Home Assistant and select your device to verify the
result.

If a control is missing, look under **Settings → Devices & services →
Entities**, include disabled entities, and filter by device. Enabling an
entity in Home Assistant alone cannot grant a permission on the device.

For **Restart View**, **Clear View cache and reload**, **Reboot Android
device**, **Find my phone**, and **Stop ringing**, target the button entity
directly. Area, device, group and label targets cannot trigger these actions.
**Screen capture** and **Kiosk Mode** require a direct administrator action
on a single device.

### Installed View version

On the device page, **Device info → Firmware** shows the Android version
at registration and the installed View build last confirmed by the device.
A reconnect can update this information even when status sharing is off.
Check **Last check-in** and the status timestamps for recent readings.

### Phone sensors

Open **Settings → Devices & services → SmartQasa View** and select your
phone. Expand the disabled entities in **Sensors** and **Diagnostic**.
Only turn on the readings you want this phone to share.

In personal View, open **View settings → Settings → Status and location →
Phone sensors**. Select the readings for this home and turn on **Share
with this home**. New readings start off. View keeps existing choices.
Enabling a row in Home Assistant alone cannot start collection. If you
manually disabled an entity in Home Assistant, enable it there as well.

**Geocoded location** shows an address when available. The GPS device
tracker has a separate location setting. Other readings can depend on
Android permissions, hardware, a connected car or Health Connect data.

Open View to refresh all available readings. Check **Reported at** on each sensor.
A value can remain visible while View is in the background. Turning off
sharing clears the shared readings when the home receives the change.
Home Assistant history follows its retention policy.

### Sensor updates and Assist

In each View app, open **View settings → Settings → Status and location**.
Enable **Share with this home** and select **Background sensor updates** to
share eligible readings while the dashboard is closed. This is a separate
choice on the device. Select any optional phone sensors there too.

Open the registered device in Home Assistant and wait for a report.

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
on for View Kiosk and off for personal View. A tap starts the microphone.

### Connection and diagnostics

In either app, open **View settings → Settings → Connection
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
Check **Reported at** on the sensor. A battery reading can remain visible
while the device is offline.

- Partial background reports preserve readings they did not sample.
- Turning off sharing clears the readings when Home Assistant receives the
  withdrawal. This can take until the device reconnects.
- Live status and related permissions still expire after seven minutes.
  A retained battery reading never authorizes a control.

## Tracking and notifications

Location is optional and separate from device status.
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
View Kiosk omits automatic triggers. **Device Recovery** on a provisioned
tablet allows remote location requests and timed tracking even when
routine sharing is off. It requires a separate choice on that device.

Send text with **Notifications → Send message** (`notify.send_message`).
Choose the device’s own `notify` entity. Enable home notifications and
the system notification permission on the device. The connected client
must be reachable. Offline messages are not queued. This text action never executes commands.

Both apps support **Find my phone**. Allow it in **View settings** and
grant Android notification permission. The device needs a delivery connection.
Ringing sets alarm volume to maximum and leaves it there. **Stop ringing**
ends the alert.

### Companion-style notifications

In the automation editor, search for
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

#### Display options

Use the options supported by the receiving device. Home Assistant checks
support before sending a display option or `command_stop_tts`.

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

Use a View Kiosk tablet on the Portal dashboard with remote display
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
chime volume unchanged. **Talk** requires microphone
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

Choose remote permissions on the tablet. Check for a current reading
on its device page before relying on a setting.

### Kiosk Mode

Set a local PIN, check recovery and enable remote Kiosk Mode access on the tablet. With the dashboard open and status sharing enabled, a Home Assistant administrator can use the Kiosk Mode switch directly on one tablet’s device page. The switch waits for a fresh acknowledgement. It cannot be used by an automation to bypass local consent.

Standard protects the app’s drawer and exit. Android system navigation may remain available. On a provisioned device, Android lockdown confirms actual lock task enforcement. Device Owner is a separate diagnostic. Owner-only features remain unavailable on an unprovisioned device even if the APK supports enrollment.

### Face recognition

On each participating View Kiosk, allow camera access and **Wake on motion**. Connect it to this home and allow status reports. In Home Assistant, open **Settings → Devices & services → SmartQasa View**, select the tablet and use **Face recognition**. The switch waits for that tablet to confirm. If the switch is unavailable, check the connection, camera permission and motion wake. Both the app and the integration need to support this switch.

Unlock View settings with the View PIN and open **Display and sound**. Turn on **Face recognition** to use the faces already registered in this home. To enroll someone, open **Manage faces → Register a person** and choose their Home Assistant person. This option appears only when someone still needs to enroll. If the home has no people, add a person in Home Assistant first.

With the person's consent, register once for all current and future participating tablets in this home. Existing enrollments keep their original permissions.

Each tablet matches locally. Only the tablet that made a match shows its Portal picture or initial. The switch exposes the tablet setting without identifying anyone. Turning it off stops matching on that tablet and keeps the profiles. **Delete a face** removes the enrollment across all tablets. A match grants no access.

#### Recognition timing

In Home Assistant, go to **Settings → Devices & services → SmartQasa View**. Open the integration options for **Phones and tablets**. Changes apply to all participating tablets in this home. Compatible tablets pick up new intervals on their next sync. You do not need to restart Home Assistant.

| Option | Default | Range | Effect |
| --- | --- | --- | --- |
| Scan interval on external power | 2 seconds | 2–30 seconds | While awake, monitor motion continuously and check faces at this interval while someone is present. |
| Scan interval on battery | 15 seconds | 5–45 seconds | Check for motion and faces together while awake. |
| Repeat report interval | 60 seconds | 5–300 seconds | Wait this long before reporting another confirmed match for the same person during a visit. |
| New visit after no match | 30 minutes | 1–120 minutes | Start a new visit after this long without a match, even when the tablet did not see the person leave. |

These intervals do not turn on the camera or face recognition. Enable **Wake on motion**, **Check for activity while awake** and **Face recognition** in View to use the awake recognition checks.

#### Automations and recognition history

Look for **Last recognized person** on the tablet's device page. The sensor state is the linked Home Assistant person entity ID or `person` if the linked entity is unavailable. The attribute `recognized_at` gives the UTC time of the latest match reported to Home Assistant. This records a past match. It cannot establish current presence or authenticate a user.

For a new arrival, choose an **Event** trigger in Home Assistant. Set the event type to `smartqasa_view_person_recognized` and filter by the actual sensor entity ID and person entity ID. For example, this trigger runs for a specific person at one tablet.

```yaml
triggers:
  - trigger: event
    event_type: smartqasa_view_person_recognized
    event_data:
      entity_id: sensor.hall_tablet_last_recognized_person
      person_entity_id: person.alex
```

Compatible tablets report the first confirmed match immediately. During the same visit, the next confirmed match after the repeat interval updates the timestamp without repeating the event. A different person or a return after two empty scans starts a new visit immediately. The fallback timer counts from the last confirmed match on the tablet, including matches between reports. Temporary camera interruptions and missed matches can affect visit detection. **Test a match** never publishes a recognition.

Portal's profile photo timeout controls only the picture. Home Assistant may record sensor and event history. If you do not want this history, exclude the tablet sensors and the event type from [Recorder](https://www.home-assistant.io/integrations/recorder/). Restrict access to entities and automations as appropriate. Turning recognition off or deleting an enrollment clears the current match, without removing existing history.

### Display and updates

Use View Kiosk’s own screensaver on ordinary Home Assistant dashboards. When Portal supplies the idle timer, its settings take priority, including Never. The tablet preserves local preferences for when it returns to another dashboard.

**Restart View** reopens the app. **Reboot Android** restarts the tablet and requires ownership. Both require the appropriate permission. On provisioned tablets enable **Remote updates** to check for and apply approved updates through the tablet’s selected channel. Standard installations update through Google Play.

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

Use a provisioned View Kiosk tablet with Android Device Owner enabled.
Keep the dashboard open. The tablet can use a regular account with status sharing off.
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

## Manual installation

1. [Download the integration source ZIP](https://github.com/smartqasa/view/archive/refs/heads/main.zip)
   and extract it on your computer.
2. Locate your Home Assistant configuration directory, the folder containing
   `configuration.yaml`. Create `custom_components` there if needed.
3. Copy only the extracted `custom_components/smartqasa_view` folder into
   that directory’s `custom_components` folder. The resulting path should be
   `custom_components/smartqasa_view/manifest.json`, with the other files
   beside it.
4. Restart Home Assistant and [finish setup](#install-the-integration).
   When updating, replace only the integration folder and keep your existing
   entry and registrations.
