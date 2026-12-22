# Changelog

## 0.2.0 (unreleased)

- Added automatic discovery and removal of individual machines under one paired phone. Each machine has its own 17 entities, retry history, report ordering and expiry timers.
- Preserved the existing pairing, device and entity IDs. Older apps and test events continue to update the phone. Individual devices appear when the app first supplies a machine ID.
- Updated the pairing instructions for the app’s Settings screen.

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
