# Changelog

## 0.4.0

- **Using Tailscale?** Approve each iPhone or iPad in **Settings → Devices & services → OpenSnooze → gear → Allow Tailscale devices**. [Pair with a connection check](https://github.com/swiftyspiffy/hass-opensnooze#using-tailscale) without looking up an IP address.
- Recover past sessions in the **Therapy history** calendar with an app build that supports **Replay previous night**. Existing pairings, approvals and entity IDs stay in place.
- Optional live replay can run real bedtime and morning routines now. It starts off and requires a separate choice in the app. Repeated requests and active therapy are guarded against.

## 0.3.0

- Keep your existing local pairing, entities and automations. Both remote options start off.
- Approve individual iPhones and iPads over Tailscale with a six-digit connection check. You can also choose a device by name with Home Assistant’s Tailscale integration or enter its address for older app versions. Revoke each device separately.
- Home Assistant Link subscribers can opt in to a separate HTTPS cloud pairing code. Turn it off without changing local access.
- Open **Settings → Devices & services → OpenSnooze** and choose the gear next to your device to get started.

## 0.2.1

This maintenance release updates the version number to verify Marketplace upgrades from 0.2.0. Integration behavior, phone pairings and entity IDs are unchanged.

## 0.2.0

First public release. Requires Home Assistant Core 2026.12.0 or later. Existing OpenSnooze pairings continue to work.

- Added automatic discovery and removal of individual machines under one paired phone. Each machine has its own 17 entities, retry history, report ordering and expiry timers.
- Preserved the existing pairing, device and entity IDs. Older apps and test events continue to update the phone. Individual devices appear when the app first supplies a machine ID.
- Added Marketplace installation steps, iPhone screenshots and examples for bedtime lighting, morning shades and a nightly dashboard.

## 0.1.2

- Added the OpenSnooze icon, Marketplace category, local network filter, and issue tracker.
- Updated pairing instructions to use the app’s QR scanner.
- Enforced the 4 KiB request limit in bytes while reading the webhook. The receiver now normalizes accepted timestamps before saving them.
- Added a tested connection-check automation and guidance for protecting pairing codes and keeping simulated data separate.

Existing entries keep their pairing URLs and entity IDs.

## 0.1.1

- Added a QR code to setup and a **Show pairing code** option for existing connections.

## 0.1.0

- Added local delivery of OpenSnooze session events, connection state, live samples, and nightly reports. Each phone has its own webhook and device.
