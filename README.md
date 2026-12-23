<!-- ha-marketplace:exclude-start -->
<p align="center">
  <a href="https://opensnooze.app/"><img src="custom_components/opensnooze/brand/icon.png" width="88" height="88" alt="OpenSnooze"></a>
</p>

<h1 align="center">OpenSnooze for Home&nbsp;Assistant</h1>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#pair-your-phone">Pair</a> ·
  <a href="#try-a-bedtime-routine">Automate</a> ·
  <a href="#build-a-morning-dashboard">Dashboard</a> ·
  <a href="#troubleshooting">Help</a>
</p>
<!-- ha-marketplace:exclude-end -->

[OpenSnooze](https://opensnooze.app/) sends CPAP updates from your iPhone or iPad to Home Assistant over your home network, Tailscale or Home Assistant Link. You can run routines using just session starts and stops, without sharing any readings.

> [!IMPORTANT]
> **Using Tailscale?** Your phone can open Home Assistant while its OpenSnooze updates are still blocked, even on home Wi-Fi. After pairing, open **Settings → Devices & services → OpenSnooze → ⚙️ next to your device → Allow Tailscale devices**. Choose **Pair with a connection check** to approve your iPhone or iPad without looking up its IP address. [See the steps and alternatives for older apps](#using-tailscale).

- **At bedtime**, dim the bedroom lights or start a white noise machine when therapy starts.
- **In the morning**, open the shades when therapy ends, but only after 6 AM.
- **On your dashboard**, show live AirSense pressure and leak, or check last night’s usage, AHI and score.
- **With a travel CPAP**, track each machine separately and let only your home machine trigger the lights.

This read-only integration needs no extra Bluetooth pairing or MQTT broker. It can’t change CPAP settings. Phone updates can be delayed or missed, so use them for convenience routines only.

<!-- ha-marketplace:exclude-start -->
## Install

- Administrator access to **Home Assistant Core 2026.12.0 or later**.
- [OpenSnooze](https://opensnooze.app/) on an iPhone or iPad with **Settings → Smart home**.
- A trusted **HTTPS** address for Home Assistant, or an active Home Assistant Link subscription for cloud delivery.

### Home Assistant Marketplace

[![Open OpenSnooze in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=swiftyspiffy&repository=hass-opensnooze&category=integration)

1. Use the button above or open **Settings → Marketplace** and search for **OpenSnooze**.
2. If it’s missing, select **Add from link** in the [Marketplace](https://www.home-assistant.io/integrations/marketplace/#custom-repositories). Enter `swiftyspiffy/hass-opensnooze` under **GitHub link** and select **Add**. Connect GitHub and choose **Integration** if prompted.
3. On the OpenSnooze page, select **Install**, review the version and confirm **Install**.
4. Restart Home Assistant if prompted, then [pair your phone](#pair-your-phone).

**Already installed through Marketplace?** Open **Settings → Updates**, select **OpenSnooze** and install the update. Restart Home Assistant to load the new version. Keep your existing phone entry. You don’t need to pair again.

<details>
<summary>Manual installation without the Marketplace</summary>

1. [Download the repository ZIP](https://github.com/swiftyspiffy/hass-opensnooze/archive/refs/heads/main.zip) and extract it.
2. In your Home Assistant configuration folder (the one containing `configuration.yaml`), create `custom_components` if it doesn’t exist.
3. Copy the entire [opensnooze folder](custom_components/opensnooze) from the extracted `custom_components` into yours. Check that the resulting path is `custom_components/opensnooze/manifest.json`.
4. Restart Home Assistant and [pair your phone](#pair-your-phone).

To update manually, replace the `opensnooze` folder and restart. Keep the existing integration entry to preserve your pairing.

</details>
<!-- ha-marketplace:exclude-end -->

## Pair your phone

1. **In Home Assistant**, go to **Settings → Devices & services → Add integration → OpenSnooze** if setup didn’t open automatically.
2. Enter a **Device name** and continue. Use a distinct name for each iPhone or iPad. For cloud delivery, choose **Finish setup** and [get a cloud pairing code](#using-home-assistant-link) first. Leave the QR code on screen and **keep the code and address private**.
3. **In OpenSnooze**, open **Settings → Smart home** (or **Help & feedback → Smart home** on the welcome screen). Under **Add a destination**, tap **Home Assistant**.
4. Tap **Scan QR code** or paste the full HTTPS pairing address. Check that **Send to** shows your Home Assistant host, then tap **Save connection**.
5. **In Home Assistant**, select **Finish setup**. Automatic sharing starts off.

**Does the code use `http://`?** Check the local Home Assistant URL under [Settings → System → Network](https://www.home-assistant.io/docs/configuration/network/). Use a working HTTPS address for the same server with a certificate your phone trusts. Keep the original private `/api/webhook/…` path. Simply changing `http` to `https` won’t enable HTTPS.

### Using Tailscale

Keep your existing HTTPS address and private pairing code. You can approve several iPhones and iPads for a pairing. Each one must be able to reach your Home Assistant server over Tailscale.

1. In **Home Assistant → Settings → Devices & services → OpenSnooze**, tap the gear next to your device. Choose **Allow Tailscale devices → Pair with a connection check**. Leave that page open.
2. In **OpenSnooze → Settings → Smart home**, choose your saved connection, then **Test events → Connection check → Send test event**.
3. Enter the six digits from OpenSnooze into Home Assistant within three minutes. Choose **Approve device**. Then [check the connection](#check-the-connection) again.

**No digits?** Older app versions don’t display a code. If you have the [Home Assistant Tailscale integration](https://www.home-assistant.io/integrations/tailscale/), use **Choose a device by name**. Otherwise, use **Enter an address manually (advanced)** and copy your iPhone or iPad’s own IP address from Tailscale. Never enter a shared proxy or server address. See [network requirements](SECURITY.md#tailscale).

To stop access, choose **Review or remove approved devices**. Select the devices to remove and confirm. Repeat pairing if your address changes.

### Using Home Assistant Link

Cloud delivery is optional. It sends your chosen events through Home Assistant Link (formerly Home Assistant Cloud), which requires an active subscription.

1. Finish adding your device in Home Assistant. Open the gear next to it, choose **Home Assistant Cloud (Link)**, turn on **Allow Home Assistant Cloud** and save.
2. Open the gear again and choose **Show cloud pairing code**. Keep this separate HTTPS address private.
3. In OpenSnooze, add Home Assistant or edit your saved destination. Scan the cloud code, save, and [check the connection](#check-the-connection). Avoid sending the same events to both addresses for one pairing.

Turn off the cloud option to stop accepting its code. Local and approved Tailscale access continue to work.

### Check the connection

1. In **OpenSnooze → Settings → Smart home**, tap your saved connection under **Your destinations**.
2. Choose **Test events → Connection check → Send test event**. This sends no readings.
3. In **Home Assistant → Settings → Devices & services → OpenSnooze**, open the phone device. **Update** should show a new timestamp and event type `test`. **Connected** tracks the AirSense link separately.

Tests can trigger real automations. Other test events can also replace readings on the phone device. Use a separate pairing for those, or try **Smart home → Automation simulator** to preview a saved night without sending anything.

<!-- ha-marketplace:exclude-start -->
<p align="center">
  <img src="docs/images/smart-home.png" width="288" alt="OpenSnooze Smart home screen with Home Assistant under Add a destination">
  &nbsp;
  <img src="docs/images/session-events.png" width="288" alt="Home Assistant destination with Session started and Session ended enabled and all readings turned off">
</p>
<!-- ha-marketplace:exclude-end -->

## Recover a missed night

Requires integration **0.4.0** and an app build with **Replay previous night**. Your existing pairing works.

1. In OpenSnooze, go to **Settings → Smart home**, open your Home Assistant destination and choose **Replay previous night**.
2. Pick the machine and night. Review the start and end times. Leave **Run live routines now** off and tap **Save to calendar**.
3. In Home Assistant, open **Calendar** and select your device’s **Therapy history**. Each recorded interval appears on its original date. Sending the same intervals again updates the calendar. It leaves sensor history, latest readings and routines alone.

**To run your routines now**, open the gear next to your device in Home Assistant and enable **Allow live replay**. In OpenSnooze, enable **Session started** and **Session ended** for this destination and allow both for the selected machine. Choose the night again, turn on **Run live routines now** and confirm. You can turn permission off again afterward.

**Real lights, shades and other devices may move immediately.** Home Assistant receives one start followed about a second later by one end, even if you took a break. Current time checks, delays and other automation conditions still apply. Check **Traces** to see what ran. Replay is blocked during detected therapy and a previously replayed session can’t run again while retained. The calendar keeps the original times. Home Assistant records the new actions at the time you requested them.

## Try a bedtime routine

To dim a bedside lamp without sharing readings, clear any selections under **Nightly results** on your saved destination. Under **Live events**, turn on **Session started** and **Session ended**.

For AirSense 11, enable **Keep connected**. For HMS-CPAP, keep **Watch this session** open. Imported reports alone can’t trigger a session routine.

1. In Home Assistant, go to **Settings → Automations & scenes → Create automation → Create new automation**.
2. Under **When**, choose **Add trigger → By target** and select the phone’s **Update** entity. Choose [Event received](https://www.home-assistant.io/triggers/event.received/) and set **Event type** to `test`.
3. Under **Then do**, select **Add action → [Turn on light](https://www.home-assistant.io/actions/light.turn_on/)**. Choose your bedside lamp, set **Brightness** to **10%** and save.
4. In OpenSnooze, open **Connection check** and tap **Send again**. Once the lamp responds, replace `test` with `session_started` in the automation and save.

**For morning shades**, use `session_ended`, add a **Time** condition under **And if** (6 AM to noon, for example) and choose [Open cover](https://www.home-assistant.io/actions/cover.open_cover/) for the bedroom shades.

<details>
<summary>YAML example — test with a Home Assistant notification instead</summary>

In a new automation, choose **Edit in YAML**. Replace `event.opensnooze_update` with the phone’s **Update** entity ID. Save and send a **Connection check**.

```yaml
alias: OpenSnooze connection check
triggers:
  - trigger: event.received
    target:
      entity_id: event.opensnooze_update
    options:
      event_type:
        - test
actions:
  - action: persistent_notification.create
    data:
      notification_id: opensnooze_check
      message: OpenSnooze reached Home Assistant.
mode: single
```

</details>

## Build a morning dashboard

1. In the saved destination, choose the **Nightly results** to share, such as **Usage time** and **AHI**. Tap **Review & send latest night** and confirm. This requires a saved report. Sample nights stay on your phone.
2. On a Home Assistant dashboard, add an [Entities card](https://www.home-assistant.io/dashboards/entities/). Choose **Report date**, **Usage**, **AHI** and **Partial report** from the same OpenSnooze device.
3. To refresh the card automatically, turn on **Send after each save** in OpenSnooze.

## Choose what to share

Each phone and each identified machine has 17 sensor and event entities. Each phone also has a read-only **Therapy history** calendar for recovered sessions. Available readings depend on the machine and data source.

| In OpenSnooze | In Home Assistant |
| --- | --- |
| Enable **Session started** and **Session ended**. | **Therapy** turns on at the start and off at the end. |
| Enable **AirSense connection changes**. | **Connected** tracks the link between the app and the machine. A disconnect leaves **Therapy** unchanged. |
| Enable **Live AirSense readings** on the destination and **Live readings** in AirSense. | Mask pressure (cmH₂O), current leak (L/min), respiratory rate (breaths/min), tidal volume (mL) and minute ventilation (L/min). |
| Choose fields under **Nightly results** and send a report. | Report date, partial report, usage (minutes), AHI (events/hour), leak or total leak (L/min), score and mask on/off count. |

**Update** records `test`, `connection`, `session_started`, `session_ended` and `night_saved`. **Last update** shows when Home Assistant accepted the event. Live samples change only the live sensors.

### Keep machines separate

Pair your phone once. The default **All machines** setting updates only the phone device. For separate devices, open **Machines** on the saved destination and enable **Only selected machines**. Choose the machines and events to share, then tap **Save**. Enable the same events on the destination too.

- Each machine appears after its first real, identified update. Two machines of the same model get distinct names, such as **OpenSnooze AirMini** and **OpenSnooze AirMini 2**.
- The phone keeps its existing entity IDs and shows the latest accepted values across machines. It never adds usage together. Tests and reports without a machine ID update only the phone.
- For a machine-specific routine, target that machine’s **Update** entity. To remove a machine, stop sharing it and delete its device in Home Assistant. Another identified update will add it again. Removing the phone entry disconnects all its machines.

## Troubleshooting

- **No test event?** Confirm you selected **Finish setup**, check both clocks and verify that the phone can reach the local HTTPS address. Check **Smart home → Automation history** and the phone’s **Update** entity. A successful HTTP response alone doesn’t confirm delivery.
- **A sensor shows `unknown`?** It needs a matching update. **Therapy** and **Connected** each expire after 16 hours without one. A wake-up filter that suppresses session ends can leave **Therapy** on. Use a time condition in Home Assistant if you need every stop.
- **Live readings disappeared?** Check both live switches and keep monitoring active. Values clear after 100 seconds without a sample, on session end, on disconnect or on restart. Live samples are never retried.
- **A report looks incomplete?** Each accepted night replaces the previous report. Omitted fields clear to `unknown`. Home Assistant ignores older nights and won’t replace a completed report with a partial one for the same date.
- **Need the code again?** Under **Settings → Devices & services → OpenSnooze**, select the gear next to the phone, then **Show pairing code**. This reveals the existing secret. If it leaked, [replace the pairing](https://github.com/swiftyspiffy/hass-opensnooze/blob/main/SECURITY.md#if-the-address-leaks).

Anyone with access to Home Assistant entities, history or backups may see shared readings. Review [security and data retention](https://github.com/swiftyspiffy/hass-opensnooze/blob/main/SECURITY.md) before sharing diagnostics. [Report integration issues](https://github.com/swiftyspiffy/hass-opensnooze/issues/new/choose) with made-up readings and no pairing codes. For app support, use [OpenSnooze feedback](https://opensnooze.app/feedback).

<!-- ha-marketplace:exclude-start -->
## Development

See [Contributing](CONTRIBUTING.md) for [machine identity fields](CONTRIBUTING.md#machine-identity), local tests and release checks. This integration is available under the [MIT License](LICENSE).
<!-- ha-marketplace:exclude-end -->
