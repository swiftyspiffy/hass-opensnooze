# OpenSnooze for Home Assistant

See when a CPAP session starts or ends, follow live readings, and display the latest nightly report. [OpenSnooze](https://opensnooze.app/) sends the fields you choose from your iPhone or iPad to Home Assistant over your local network. Your mobile device keeps the connection to the machine. No extra Bluetooth pairing, cloud account, or MQTT broker is required.

Requires **Home Assistant Core 2026.12.0 or later** and an OpenSnooze app with **Smart home**. This community integration receives updates only. It cannot change machine settings. Use it for convenience routines. A phone can miss or delay updates.

<!-- ha-marketplace:exclude-start -->
## Install

[![Open OpenSnooze in your Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=swiftyspiffy&repository=hass-opensnooze&category=integration)

The link opens **Settings → Marketplace** on your instance. If prompted, add `swiftyspiffy/hass-opensnooze` as a custom repository of type **Integration**. Install OpenSnooze and restart Home Assistant.

For manual installation, copy the entire [opensnooze folder](custom_components/opensnooze) into your Home Assistant configuration directory under `custom_components/`. Check that `custom_components/opensnooze/manifest.json` exists, then restart Home Assistant. When updating manually, replace the integration folder and restart. Keep the existing device entry to preserve its pairing.
<!-- ha-marketplace:exclude-end -->

## Connect a phone

1. In Home Assistant, open **Settings → Devices & services → Add integration → OpenSnooze**. Give each phone a distinct name.
2. In OpenSnooze, go to **Settings → Smart home → Home Assistant**. Select **Scan QR code** or paste the full address from Home Assistant. Verify that the host is yours. The QR code and URL are secret.
3. Tap **Save connection** in the app and **Finish setup** in Home Assistant. Automatic sharing starts off.
4. Open the saved destination in the app. Choose **Test events → Connection check → Send test event**. On the OpenSnooze device in Home Assistant, check that **Update** shows a new timestamp with event type `test`. This check sends no readings.

**Other test events can overwrite real readings and trigger automations.** Use a separate OpenSnooze entry and destination to try them. Simulated updates affect the phone device only.

## See each machine separately

Keep the same pairing for all machines on one phone. When the app sends the first update with a machine ID, a new device appears under **Settings → Devices & services → OpenSnooze**. For example, **OpenSnooze AirSense 11** and **OpenSnooze AirMini** each have their own readings and Update event. Two machines of the same model get separate names, such as **AirMini** and **AirMini 2**. You can rename them in Home Assistant.

- The original phone device keeps its entity IDs. It continues to show the latest accepted values across machines, without summing usage or combining reports. For an automation specific to one machine, select that machine’s entities.
- Earlier app versions, reports without a machine ID and test events update only the phone. Previous reports stay on the phone because they cannot be attributed to a machine.
- To forget a machine, stop sharing its updates and delete its device in Home Assistant. A new identified update will add it again. Removing the entire integration entry disconnects the phone and all its machines.

## Choose what to share

The phone and each machine have 17 entities. Enable the corresponding switches on the saved destination. Available readings vary by machine and source. Sensors show `unknown` until the first matching update.

| In OpenSnooze | In Home Assistant |
| --- | --- |
| **Session started** and **Session ended** | **Therapy** turns on at session start and off at session end. Enable both switches. |
| **AirSense connection changes** | **Connected** tracks the machine connection reported by the app. Disconnecting does not turn Therapy off. |
| **Live AirSense readings** and **Live readings** in AirSense | Mask pressure (cmH₂O), current leak (L/min), respiratory rate (breaths/min), tidal volume (mL), and minute ventilation (L/min). |
| Select report fields, then **Review & send latest night** or **Send after each save** | Report date, partial report, usage (minutes), AHI (events/hour), leak or total leak (L/min), score, and mask on/off count. |

**Update** records `test`, `connection`, `session_started`, `session_ended`, and `night_saved`. **Last update** records when Home Assistant accepted one of these events. Live samples change only the live sensors.

- Therapy and Connected expire independently after 16 hours without a corresponding update.
- Live values clear after 100 seconds without a sample, on session end, on disconnect, or on restart.
- Each accepted night replaces the previous report. Omitted fields clear to `unknown`. A partial report cannot replace a completed one for the same date. Older reports are ignored.

## Try an automation

This example creates a Home Assistant notification when the connection check arrives. In a new automation, choose **Edit in YAML** and replace `event.opensnooze_update` with your device’s Update entity ID. Save it and repeat the connection check.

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

For a bedtime routine, use `session_started` as the event type. A session can start even when the previous Therapy state was unknown.

## Privacy and troubleshooting

- **No update after a test?** Check that setup finished, your phone can reach the local address, and both clocks are correct. A successful HTTP response alone cannot confirm delivery. A connection check updates the event entity, not the machine’s Connected sensor.
- **Need the code again?** Under **Settings → Devices & services → OpenSnooze**, select the gear next to the phone, then **Show pairing code**. This displays the existing secret. If it was exposed, follow the [rotation steps](https://github.com/swiftyspiffy/hass-opensnooze/blob/main/SECURITY.md).
- **Missing live readings?** Enable both live switches and keep monitoring active in the app. Live samples are never retried.
- **Who can see the data?** Anyone who can access the entities, history, or backups may see the readings. Prefer HTTPS on a trusted local network. See [security and data retention](https://github.com/swiftyspiffy/hass-opensnooze/blob/main/SECURITY.md) before sharing diagnostics.

[Report a bug](https://github.com/swiftyspiffy/hass-opensnooze/issues/new/choose) using synthetic readings only. For app support, use [OpenSnooze feedback](https://opensnooze.app/feedback).

<!-- ha-marketplace:exclude-start -->
## Development

See [Contributing](CONTRIBUTING.md) for the [machine identity fields](CONTRIBUTING.md#machine-identity), local tests and release checks. This integration is available under the [MIT License](LICENSE).
<!-- ha-marketplace:exclude-end -->
