# View for Home Assistant

Connect an Android phone or a wall tablet to Home Assistant. Send an alert
to a specific device, see when it last checked in, or adjust a kitchen
tablet’s brightness from its device page. Each device controls what it
shares and which remote actions it allows.

[Install](#install-the-integration) · [Connect a device](#connect-a-device) · [Set up a kiosk](#set-up-a-tablet) · [Troubleshooting](#troubleshooting)

## Choose how to use View

| Your device | What to install | What you can do |
| --- | --- | --- |
| Personal phone | **View for Home Assistant** | Receive home alerts, share selected sensors, and set up Android Auto. |
| Tablet already in use | **View Kiosk for Home Assistant** | Keep a dashboard on screen, protect settings with a PIN, and allow remote controls. |
| New tablet dedicated to a dashboard | [Provision View Kiosk](INSTALL.md#provision-a-tablet) during Android setup | Add Android lockdown, remote reboot, and managed app updates. |

You can use View with a standard Home Assistant dashboard. SmartQasa Suite
is optional.

## Install the integration

Already using provisioned tablets? Update View Kiosk before the integration. Keep the existing registrations and check Device Owner on each tablet’s device page.

Do this once per home with a Home Assistant administrator account.

1. [Open SmartQasa View in Home Assistant Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=smartqasa&repository=view&category=integration).
   If prompted, add `https://github.com/smartqasa/view` under
   **Custom repositories** and choose **Integration**.
2. Select **SmartQasa View → Install**, then restart Home Assistant.
3. Open **Settings → Devices & services → Add integration**. Search for
   **SmartQasa View** and finish setup. If the entry already exists, open it.

[Manual installation](INSTALL.md#manual-installation)

## Connect a device

1. Open **View** on your phone or **View Kiosk** on your tablet.
   The Google Play apps require access to the testing track. For a new
   dedicated tablet, [start with the QR code](#set-up-a-tablet).
2. Tap **Connect to my Home Assistant server**. Select your home or
   **Enter address manually**, check the address, and sign in. A regular
   Home Assistant account works for registration.
3. Name the device, for example *Kitchen Tablet*. Choose **Register and
   share status**, or turn sharing off and choose **Register device**.
   Review location and notification permissions separately.
4. In Home Assistant, open **Settings → Devices & services → SmartQasa View**
   and select the device. If you enabled status sharing, look for a recent
   **Last check-in**.

**Try a notification.** Allow **Home notifications** in View and notifications
in Android. In Home Assistant, open **Developer tools → Actions**, choose
**Notifications → Send message**, select the device’s notification entity,
enter a short message, and run the action. Keep the device connected for
this test.

## Set up a tablet

**Already using the tablet?** Open View Kiosk, swipe left from the right
edge, and set up a PIN and recovery code. Choose the dashboard and turn on
**Kiosk Mode**. Standard mode protects View’s settings and exit. Android
system navigation may still be available.

**Need Android lockdown or remote reboot?** On a second screen, open
**SmartQasa View → Provision Tablet** in Home Assistant. On a new tablet
that supports Android enterprise enrollment, tap the welcome screen six
times in one spot and scan the code. Then [connect the device](#connect-a-device).

> Provisioning makes View Kiosk the Android Device Owner. Removing that
> management can require a factory reset. Read the [provisioning guide](INSTALL.md#provision-a-tablet)
> before you start. An existing tablet can use standard Kiosk Mode without a reset.

## Find the right control

| I want to… | Where to go |
| --- | --- |
| Choose which [sensors](INSTALL.md#phone-sensors) to share | On the phone, open **View settings → Settings → Status and location → Phone sensors**. |
| [Turn face recognition on or off](INSTALL.md#face-recognition) | Select the tablet in **SmartQasa View** and use **Face recognition**. |
| [Manage one tablet](INSTALL.md#control-a-kiosk) | Open its device page under **Settings → Devices & services → SmartQasa View**. |
| [Check the dashboard image](INSTALL.md#screen-capture) | Allow **Screen capture** on the tablet. As an administrator, request a capture on its device page and check the timestamp on **Last dashboard image**. |
| [Send an actionable notification](INSTALL.md#companion-style-notifications) | In the automation editor, search for **Send a notification to** and choose the device’s **via View** action. |

### Customize Android Auto

Open **SmartQasa View** in the sidebar as an administrator. Select a
registered phone, choose a tab, and select **Add control**. Use **Car preview**
to check the layout, then select **Save layout**. Selecting a tile in the preview
opens its settings without operating the device.

![SmartQasa View with a sample phone selected, driving tabs and controls on the left, and Car preview on the right. Provision Tablet is in the upper right.](docs/images/android-auto.png)

[Configure tabs, controls, and confirmations](INSTALL.md#android-auto)

## Troubleshooting

- **The dashboard loads, but my device is missing.** Open **View settings →
  Settings → Connection and diagnostics → Test connection** on the device.
  Check the home and registration, then use **Register device** if prompted.
- **A remote control is unavailable.** Check the permission on that device,
  its connection, and the [requirements for that action](INSTALL.md#control-a-kiosk).
  A local PIN unlocks View settings. It does not grant administrator access in Home Assistant.
- **A notification never arrived.** Check both notification permissions and
  the selected device. View doesn’t queue messages for offline devices.

[Full device guide](INSTALL.md) · [Report an issue](https://github.com/smartqasa/view/issues)

## License

The Home Assistant integration is available under the [MIT License](LICENSE).
Third-party components retain their own license notices. The View and View
Kiosk Android apps are proprietary and licensed separately.
