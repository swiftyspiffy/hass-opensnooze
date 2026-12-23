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

Home Assistant’s local-only webhook is the default. While pairing or when you have approved devices, OpenSnooze checks the client address resolved by Home Assistant. It continues accepting local addresses and checks Tailscale’s IPv4 and IPv6 ranges separately. Each approved address needs the existing webhook secret. During the three-minute pairing window, only a simulated connection check can propose a new address. The first candidate receives a six-digit code, held in memory until approval, cancellation or expiry. Pending requests cannot change sensors or trigger routines. Approved device names and addresses are saved in integration options.

Tailscale’s IPv4 range is shared with other networks. An address cannot prove device identity. Use HTTPS and restrict network access. Verify that your trusted reverse proxy preserves the actual client address. Never approve a shared proxy address. Remove addresses when a device changes address or leaves your network.

### Home Assistant Link

The optional cloud URL is a separate credential. Anyone with it can submit events through the relay. Enable this only if you want the selected updates to pass through Nabu Casa. Cloud delivery uses Home Assistant’s own relay handling. Direct requests to the underlying cloud webhook are ignored. Disable the cloud option to retire its receiver, even if the relay is unavailable. Enabling it again creates a separate receiver and requires a new cloud pairing code.

### If the address leaks

1. Pause affected automations. Remove the affected phone’s OpenSnooze entry in **Settings → Devices & services** to revoke the URL. Viewing the QR code again or forgetting the destination on the phone alone does not revoke it.
2. Add a new entry and update the saved address in OpenSnooze. Treat the new QR code as a new credential.
3. Send a **Connection check**. Verify the entity IDs and recent history before re-enabling automations. Restoring an older full backup can restore the old pairing.

## What stays in Home Assistant

Manually imported sessions add up to 1,000 intervals per pairing, including times, source, optional opaque machine ID and any live replay reservation. These appear in the pairing’s read-only calendar. Review who can see calendars. Replaying a session live also exposes its original times on the therapy and update entities. The permission is off by default and applies to all approved routes for that pairing. It controls replay requests only. Anyone able to send ordinary events could already trigger routines through them.

The configuration entry holds the webhook ID. For the phone and each machine, the integration saves the latest accepted nightly report, observed session and connection states, timestamps, and up to 128 delivery identifiers for retry handling. Each pairing can register up to 32 machines. Machine identifiers and model labels are visible in Home Assistant’s device and entity registries. Use opaque IDs unique to this destination and never send a serial number or a Bluetooth address. It keeps live samples in memory and discards fields outside the protocol. It does not save raw requests.

Home Assistant can record entity states separately, including live readings, and include them in backups. Review recorder exclusions, dashboards, voice assistant exposure, log access and backup retention before sharing data. Removing the entry deletes its own saved state. It leaves existing recorder history, backups and copies sent by automations in place.
