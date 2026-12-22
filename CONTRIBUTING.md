# Contributing

Check [existing issues](https://github.com/swiftyspiffy/hass-opensnooze/issues) before reporting a problem. Use made-up examples and describe the app version, integration version, Home Assistant Core version, and steps to reproduce. Follow [the security policy](SECURITY.md) for anything sensitive.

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
