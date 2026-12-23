# Security and privacy

## Report a security problem

Use [GitHub private reporting](https://github.com/swiftyspiffy/hass-opensnooze/security/advisories/new) if available. Otherwise use the **Email** link on the [OpenSnooze contact page](https://opensnooze.app/about) with the subject “OpenSnooze Home Assistant security”. Keep the details out of public issues.

Include the integration and Home Assistant versions, the impact, and steps using made-up readings. Omit real webhook URLs, QR codes, identifiers, reports, backups, and unredacted logs. Report against the latest available release when possible.

## Protect the pairing code

Each phone gets its own [local Home Assistant webhook](https://www.home-assistant.io/triggers/webhook/#webhook-security). The URL, including the ID at the end, is a credential. The QR code contains the same URL. Anyone who knows it and can reach the webhook from a network Home Assistant considers local can submit readings and trigger automations. A webhook grants no read access to existing reports.

- Use a trusted network and HTTPS where available. Plain HTTP exposes both the URL and readings in transit. Keep the endpoint off the public internet and check how any reverse proxy reports client addresses.
- Avoid sharing setup screenshots and raw Home Assistant or proxy logs. They can include webhook IDs. The integration itself does not log request bodies.
- Keep critical actions independent of these events. Simulated messages, missed sessions and delayed deliveries can all affect automations.

### Tailscale

By default, Home Assistant enforces local-only access. A phone pairing can optionally also accept requests from **one IPv4 address** in the Tailscale range. The integration uses the client address resolved by Home Assistant and the same webhook secret. It rejects Home Assistant Cloud requests and ignores missing or invalid client addresses. It does not read forwarding headers or contact Tailscale.

This range is also used by other networks. An IP address alone cannot verify a device’s identity. Keep the webhook private, use HTTPS, and restrict access to trusted networks. If you use a reverse proxy, configure Home Assistant to trust only the intended proxy and verify that it preserves the actual client address. Never allow a shared proxy address in place of a phone. Clear the setting if you remove or replace the phone.

### If the address leaks

1. Pause affected automations. Remove the affected phone’s OpenSnooze entry in **Settings → Devices & services** to revoke the URL. Viewing the QR code again or forgetting the destination on the phone alone does not revoke it.
2. Add a new entry and update the saved address in OpenSnooze. Treat the new QR code as a new credential.
3. Send a **Connection check**. Verify the entity IDs and recent history before re-enabling automations. Restoring an older full backup can restore the old pairing.

## What stays in Home Assistant

The configuration entry holds the webhook ID. For the phone and each machine, the integration saves the latest accepted nightly report, observed session and connection states, timestamps, and up to 128 delivery identifiers for retry handling. Each pairing can register up to 32 machines. Machine identifiers and model labels are visible in Home Assistant’s device and entity registries. Use opaque IDs unique to this destination and never send a serial number or a Bluetooth address. It keeps live samples in memory and discards fields outside the protocol. It does not save raw requests.

Home Assistant can record entity states separately, including live readings, and include them in backups. Review recorder exclusions, dashboards, voice assistant exposure, log access and backup retention before sharing data. Removing the entry deletes its own saved state. It leaves existing recorder history, backups and copies sent by automations in place.
