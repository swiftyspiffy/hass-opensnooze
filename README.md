# OpenSnooze for Home Assistant

Local push integration for OpenSnooze on iPhone and iPad. Your phone keeps the Bluetooth connection to the machine. No extra CPAP pairing, account, broker or cloud service is required.

## Setup

1. Copy the entire folder [custom_components/opensnooze](custom_components/opensnooze) into your Home Assistant configuration directory under **custom_components**. Restart Home Assistant. Tested on Home Assistant Core 2026.12.3.
2. Open **Settings → Devices & services → Add integration → OpenSnooze**. Name the phone, copy the private address or scan the QR code and copy the link, then finish setup. Check the host matches the address you normally use on your home network.
3. On the same local network, open **OpenSnooze → Library → Smart home → Home Assistant**. Paste the URL and save. Tap the new destination and **Send a test**. Look for a test on the Update event entity. A successful HTTP response alone does not confirm delivery.
4. Turn on both session switches for the Therapy sensor and AirSense connection changes for Connected. For nightly sensors select the fields and enable **Send after each save**. Live measurements require **Live readings** in AirSense and **Live AirSense readings** in the destination.

To see the code again, open **Settings → Devices & services → OpenSnooze**, select the gear next to your phone, and choose **Show pairing code**. Home Assistant displays the current local address and generates the QR code in your browser. Viewing it leaves the existing pairing and sensors unchanged.

Give each phone a separate entry. Requests are local POSTs only. Keep the address and QR code private, including in screenshots and logs. Anyone able to reach the address on your network can send events. Prefer HTTPS. To rotate the URL, remove the entry and set up a new one. This does not erase Home Assistant recorder history or backups.

## Automations

Use the device's Update event entity or a state change on Therapy. This example acts only on an observed transition to on. Adjust the entity name to your installation.

~~~yaml
alias: OpenSnooze bedtime
triggers:
  - trigger: state
    entity_id: binary_sensor.opensnooze_therapy
    from: "off"
    to: "on"
actions:
  - action: persistent_notification.create
    data:
      message: Therapy started
~~~

The Update entity emits session_started, session_ended, connection, night_saved and test. Live samples only change the sensors. A disconnect never sets Therapy to off. Therapy and Connected are last observed values and expire to unknown after 16 hours without a corresponding update. A new installation starts unknown until the first relevant change. Live values expire after 100 seconds, on session end, on disconnect or on restart. Missed Bluetooth events, phone suspension and network loss can delay or prevent updates. Use for convenience only.

Nightly sensor fields are report date, partial status, usage minutes, AHI, leak, total leak, score and mask count. A new report clears omitted fields. A partial update cannot replace a finalized report on the same date. Live fields are mask pressure, leak, respiratory rate, tidal volume and minute ventilation. Choosing to share these can put health information in Home Assistant history.

The private local store contains the latest nightly fields, last observed states, timestamps and up to 128 delivery IDs to suppress retries. Removing the entry removes this store. The integration never changes therapy settings.

## Tests

With Python 3.14 and a fresh virtual environment, install homeassistant==2026.12.3, pytest and pytest-asyncio, then run **python -m pytest**. The integration test uses a temporary local configuration, synthetic data, Core's real config flow, registered webhook handler, entities, storage and entry reload.
