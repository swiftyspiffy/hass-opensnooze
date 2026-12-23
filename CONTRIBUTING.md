# Contributing

Check [existing issues](https://github.com/swiftyspiffy/hass-opensnooze/issues) before reporting a problem. Use made-up examples and describe the app version, integration version, Home Assistant Core version, and steps to reproduce. Follow [the security policy](SECURITY.md) for anything sensitive.

## Machine identity

Version 1 accepts two optional top-level fields together on `night_saved`, `connection`, `live`, `session_started` and `session_ended`.

- `machine_id` is a stable opaque identifier per machine and destination. Send 32 hex digits or a standard hyphenated UUID. Case and hyphens are normalized. Generate it independently of hardware identifiers, names, addresses and credentials. A retry uses the original machine ID and event ID.
- `machine_type` is one of `airsense_11`, `airmini`, `transcend_micro`, `hms_cpap` or `other`. Use the same value for that ID on every update. Machine type is a label and cannot identify a particular machine.

This example uses synthetic values for a temporary test instance.

```json
{
  "version": 1,
  "event_type": "night_saved",
  "time": "2026-03-02T09:00:00Z",
  "event_id": "4dd210b1-224c-4d17-a52e-c1b1fc14aae6",
  "machine_id": "3b9bfa5f-6ca6-4fac-a24c-053e4b6a29b6",
  "machine_type": "airmini",
  "date": "2026-03-01",
  "partial": false,
  "usage_minutes": 340
}
```

Omit both fields when the source is ambiguous or combined. Untagged updates, `test` and `simulated: true` go only to the paired phone. Identified updates apply to the machine and the phone subject to each device’s own ordering and retry checks. Test against a disposable pairing with ordinary version 1 payloads. The receiver returns HTTP 204 for accepted or duplicate updates, 400 for malformed identity fields, and 409 for a changed model or an attempt to exceed 32 machines per pairing.

## Webhook delivery

Treat HTTP 204 as an acknowledgement. Home Assistant may return HTTP 200 for an unknown or blocked webhook. Clients should report an unconfirmed delivery without replaying an ambiguous response. Verify receipt using the phone’s Update entity.

Default pairings use Home Assistant’s local-only webhook registration. During discovery or after approving a Tailscale device, the receiver checks Home Assistant’s resolved client address. An explicit simulated `test` from a candidate during discovery receives HTTP 202 and a six-digit `X-OpenSnooze-Pairing-Code` header. Only show this in the check UI. Never log the code or treat the challenge as delivery. Other messages from unapproved devices must not update state. The cloud receiver uses its own ID and accepts only Home Assistant’s cloud relay.

## Completed sessions

Use a fresh v1 envelope with `event_type` set to `session_history`, a UUID `event_id`, current `time`, `historical: true`, an explicit boolean `replay_live` and `source` set to `machine` or `delivery_log`. The `sessions` array contains 1–32 ordered, non-overlapping objects with timezone-aware ISO 8601 `start` and `end` times in the past, spanning at most 36 hours. Use the same optional machine fields as ordinary events. Send no readings. The 4 KiB request limit still applies.

Calendar-only requests emit no session events. Live requests reserve the intervals before emitting a single start and end with `replayed: true`, `original_time` and `source`. Treat 204 as accepted, 208 as already reserved (check traces), 403 as disabled and 409 as active therapy or a machine conflict. Never automatically retry an ambiguous live request.

## Local checks

Use Python 3.14 from the repository root. These tests create temporary Home Assistant instances and use synthetic data. You need no phone, machine, live instance, or credentials.

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
ruff check .
ruff format --check .
python -m pytest -q
```

Keep the integration self-contained in `custom_components/opensnooze/`. Add regression coverage for changes to accepted fields, storage, event ordering, and entity behavior. Keep entity unique IDs stable across upgrades. For UI text, update `translations/en.json`. The integration test also runs the first YAML example in the README.

## Release checklist for maintainers

1. Run the local checks and test the oldest Core version in [hacs.json](hacs.json). Confirm new files contain no personal reports, pairing URLs, or local configuration. Before first publication, review commit authors, email addresses, issues, and workflow logs.
2. Set the version in the [integration manifest](custom_components/opensnooze/manifest.json). Update the README and [release notes](CHANGELOG.md). Check the repository description, topics, and issue tracker.
3. Once the repository is public, enable private vulnerability reporting and run **Actions → Validate → Run workflow** on the default branch. Check tests, hassfest, and the HACS action with no ignored checks. The HACS job is skipped on private repositories and pull requests.
4. Publish a full GitHub release with a tag matching the manifest version. Check the release validation run and try a clean install from the README’s Marketplace link. Verify pairing, a connection check, a reload, and removal with a disposable entry.
5. For the first searchable listing, follow the [Marketplace catalog submission guide](https://contributors.home-assistant.io/marketplace/guides/catalog/). Add `swiftyspiffy/hass-opensnooze` alphabetically to the `integration` list in `hacs/default`. Include links to the release and passing HACS and hassfest jobs. Users can install from the README link while review is pending.

The [Marketplace](https://contributors.home-assistant.io/marketplace/reference/repository-structure/) displays this repository’s README. Keep the installation badge and developer notes inside the Marketplace exclusion markers so the in-app listing opens with setup instructions.
