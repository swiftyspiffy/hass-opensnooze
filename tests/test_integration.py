"""Exercise the real config flow, webhook registry, entities, storage and unload."""

import asyncio
import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
import pytest_asyncio
import yaml
from aiohttp import ClientSession
from homeassistant import bootstrap, loader
from homeassistant.components import persistent_notification, webhook
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component
from homeassistant.util.aiohttp import MockRequest


def pairing_address(form):
    """The visible address and the QR code must describe the same destination."""
    assert form["step_id"] == "pair"
    address = form["description_placeholders"]["address"]
    assert form["data_schema"].schema["qr_code"].config["data"] == address
    return address


@pytest_asyncio.fixture
async def hass(tmp_path, monkeypatch, unused_tcp_port):
    # Keep the test instance local and load only the integrations under test.
    monkeypatch.setattr(bootstrap, "DEFAULT_INTEGRATIONS", set())
    shutil.copytree(
        Path(__file__).parents[1] / "custom_components", tmp_path / "custom_components"
    )
    hass = HomeAssistant(str(tmp_path))
    loader.async_setup(hass)
    hass.config.skip_pip = True
    config = {
        "homeassistant": {
            "time_zone": "UTC",
            "country": "US",
            "latitude": 0,
            "longitude": 0,
            "elevation": 0,
            "unit_system": "metric",
            "internal_url": "http://homeassistant.local:8123",
        },
        "http": {"server_host": "127.0.0.1", "server_port": unused_tcp_port},
        "webhook": {},
    }
    try:
        assert await bootstrap.async_from_config_dict(config, hass)
        yield hass
    finally:
        await hass.async_stop(force=True)


async def add_phone(hass, name="Bedside"):
    flow = hass.config_entries.flow
    start = await flow.async_init("opensnooze", context={"source": "user"})
    pair = await flow.async_configure(start["flow_id"], {"name": name})
    address = pairing_address(pair)
    entry = (await flow.async_configure(pair["flow_id"], {}))["result"]
    await hass.async_block_till_done()
    assert entry.state.value == "loaded"
    assert (
        address
        == "http://homeassistant.local:8123/api/webhook/" + entry.data["webhook_id"]
    )
    return entry


async def post(
    hass,
    entry,
    kind,
    remote="192.168.1.2",
    method="POST",
    request_source="test",
    hook=None,
    **fields,
):
    data = {
        "version": 1,
        "event_type": kind,
        "time": datetime.now(UTC).isoformat(),
        **fields,
    }
    request = MockRequest(
        json.dumps(data).encode(),
        request_source,
        method=method,
        remote=remote,
        headers={"Content-Type": "application/json"},
    )
    response = await webhook.async_handle_webhook(
        hass, hook or entry.data["webhook_id"], request
    )
    await hass.async_block_till_done()
    return response


async def send(*args, **kwargs):
    return (await post(*args, **kwargs)).status


async def options_form(hass, entry, *steps):
    flow = hass.config_entries.options
    form = await flow.async_init(entry.entry_id)
    for step in steps:
        assert step in form["menu_options"]
        form = await flow.async_configure(form["flow_id"], {"next_step_id": step})
    return form


@pytest.mark.asyncio
async def test_tailscale_is_opt_in_per_pairing(hass, monkeypatch):
    entry = await add_phone(hass)
    other = await add_phone(hass, "Travel")
    hook = entry.data["webhook_id"]
    phone_ip = "100.101.102.103"
    options = hass.config_entries.options

    assert await send(hass, entry, "session_started", remote=phone_ip) == 200
    form = await options_form(hass, entry, "tailscale", "manual")
    for invalid in (
        "100.0.0.1",
        "100.128.0.0",
        "100.64.0.0/10",
        "phone.ts.net",
        "8.8.8.8",
        "::1",
    ):
        result = await options.async_configure(form["flow_id"], {"address": invalid})
        assert result["errors"] == {"address": "invalid_tailscale_ip"}
        assert not entry.options

    result = await options.async_configure(
        form["flow_id"], {"address": f" {phone_ip} "}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.options == {"tailscale_devices": {phone_ip: "Bedside"}}
    assert entry.data == {"webhook_id": hook}
    assert await send(hass, other, "session_started", remote=phone_ip) == 200
    assert hass.states.get("binary_sensor.travel_therapy").state == "unknown"
    for invalid in ("100.101.102.104", "8.8.8.8", "not-an-ip", None):
        assert await send(hass, entry, "session_started", remote=invalid) == 200
    with monkeypatch.context() as patch:
        patch.setattr(
            "custom_components.opensnooze.is_cloud_connection", lambda hass: True
        )
        for remote in (phone_ip, "192.168.1.2"):
            assert await send(hass, entry, "session_started", remote=remote) == 200
    assert hass.states.get("binary_sensor.bedside_therapy").state == "unknown"
    assert await send(hass, entry, "session_started", remote=phone_ip) == 204
    assert hass.states.get("binary_sensor.bedside_therapy").state == "on"
    assert await send(hass, entry, "test") == 204
    assert await send(hass, entry, "test", remote="fd00::2") == 204

    menu = await options.async_init(entry.entry_id)
    pair = await options.async_configure(menu["flow_id"], {"next_step_id": "pair"})
    assert pairing_address(pair).endswith("/" + hook)
    await options.async_configure(pair["flow_id"], {})
    assert entry.options == {"tailscale_devices": {phone_ip: "Bedside"}}
    form = await options_form(hass, entry, "tailscale", "manage")
    await options.async_configure(form["flow_id"], {"remove": [phone_ip]})
    await hass.async_block_till_done()
    assert not entry.options
    assert await send(hass, entry, "session_ended", remote=phone_ip) == 200
    assert hass.states.get("binary_sensor.bedside_therapy").state == "on"
    assert await send(hass, entry, "session_ended") == 204
    assert hass.states.get("binary_sensor.bedside_therapy").state == "off"


@pytest.mark.asyncio
async def test_local_webhook(hass, tmp_path):
    entry = await add_phone(hass)
    hook = entry.data["webhook_id"]
    for category in ("config", "options"):
        labels = await async_get_translations(hass, "en", category, ["opensnooze"])
        assert (
            "{address}"
            in labels[f"component.opensnooze.{category}.step.pair.description"]
        )
    address = "http://homeassistant.local:8123/api/webhook/" + hook
    receiver = entry.runtime_data
    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    assert menu["type"] == "menu"
    assert menu["menu_options"] == ["pair", "tailscale", "replay"]
    assert hook not in str(menu)
    reveal = await options.async_configure(menu["flow_id"], {"next_step_id": "pair"})
    assert pairing_address(reveal) == address
    result = await options.async_configure(reveal["flow_id"], {"qr_code": "ignored"})
    assert result["type"] == "create_entry"
    assert entry.options == {}
    assert entry.data == {"webhook_id": hook}
    assert entry.runtime_data is receiver
    assert hook not in str(hass.states.async_all())

    state = hass.states.get
    assert state("binary_sensor.bedside_therapy").state == "unknown"
    assert await send(hass, entry, "session_started", remote="8.8.8.8") == 200
    assert state("binary_sensor.bedside_therapy").state == "unknown"
    assert await send(hass, entry, "test", method="GET") == 405
    assert await send(hass, entry, "connection", connected=True) == 204
    assert state("binary_sensor.bedside_connected").state == "on"
    assert await send(hass, entry, "test") == 204
    assert state("event.bedside_update").attributes["event_type"] == "test"
    token = str(uuid4())
    assert await send(hass, entry, "session_started", event_id=token) == 204
    assert state("binary_sensor.bedside_therapy").state == "on"
    first = state("event.bedside_update").state
    assert await send(hass, entry, "session_started", event_id=token) == 204
    assert state("event.bedside_update").state == first
    assert await send(hass, entry, "live", pressure_cm_h2o=9.2) == 204
    assert state("sensor.bedside_mask_pressure").state == "9.2"
    assert await send(hass, entry, "connection", connected=False) == 204
    assert state("binary_sensor.bedside_therapy").state == "on"
    assert state("sensor.bedside_mask_pressure").state == "unknown"
    assert await send(hass, entry, "session_ended") == 204
    assert (
        await send(
            hass,
            entry,
            "night_saved",
            date="2026-12-01",
            partial=True,
            usage_minutes=399,
            ahi=0,
        )
        == 204
    )
    assert state("sensor.bedside_ahi").state == "0"
    assert (
        await send(
            hass,
            entry,
            "night_saved",
            date="2026-12-01",
            partial=False,
            usage_minutes=430,
            total_leak_l_min=12,
        )
        == 204
    )
    assert state("sensor.bedside_ahi").state == "unknown"
    assert state("sensor.bedside_leak").state == "unknown"
    assert state("sensor.bedside_total_leak").state == "12"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state("sensor.bedside_usage").state == "430"
    assert state("binary_sensor.bedside_therapy").state == "off"
    assert state("binary_sensor.bedside_connected").state == "off"
    assert await send(hass, entry, "session_started", event_id=token) == 204
    assert state("binary_sensor.bedside_therapy").state == "off"
    assert (
        await send(
            hass,
            entry,
            "night_saved",
            date="2026-11-30",
            partial=False,
            usage_minutes=13,
        )
        == 204
    )
    assert state("sensor.bedside_usage").state == "430"
    assert await send(hass, entry, "live", respiratory_rate=False) == 400
    assert await send(hass, entry, "connection", connected=1) == 400
    assert await send(hass, entry, "session_ended", time="2020-01-01T00:00:00Z") == 400
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert await send(hass, entry, "test") == 200
    assert not (tmp_path / ".storage" / f"opensnooze.{entry.entry_id}").exists()


@pytest.mark.asyncio
async def test_webhook_body_limit(hass):
    """The limit counts bytes, includes split requests and stops reading early."""
    entry = await add_phone(hass)
    hook = entry.data["webhook_id"]

    class SplitRequest(MockRequest):
        @property
        def content(self):
            return self

        async def read(self, size):
            chunk = self.remaining[: min(size, 67)]
            self.remaining = self.remaining[len(chunk) :]
            return chunk

    request = SplitRequest(
        b"",
        "test",
        method="POST",
        remote="192.168.1.2",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )

    async def post(body):
        request.remaining = body
        return (await webhook.async_handle_webhook(hass, hook, request)).status

    body = (
        json.dumps(
            {
                "version": 1,
                "event_type": "test",
                "time": datetime.now(UTC).isoformat(),
                "ignored": "é" * 100,
            },
            ensure_ascii=False,
        )
        .encode()
        .ljust(4096)
    )
    assert await post(body + b" ") == 413
    assert await post(body + b" " * 2048) == 413
    assert len(request.remaining) == 2047
    assert await post(b"\xff") == 400
    assert await post(b"{") == 400
    assert await post(b"[]") == 400
    assert not entry.runtime_data.phone.state
    assert await post(body) == 204
    assert "é" not in str(entry.runtime_data.phone.state)
    request.headers["Content-Type"] = "text/plain"
    assert await post(body) == 415


@pytest.mark.asyncio
async def test_report_order_and_phone_isolation(hass):
    first = await add_phone(hass)
    second = await add_phone(hass, "Other")
    assert first.data["webhook_id"] != second.data["webhook_id"]
    now = datetime.now(UTC)
    earlier = (now - timedelta(minutes=1)).isoformat()
    report = {"date": "2026-03-02", "partial": False, "usage_minutes": 300}
    assert await send(hass, first, "night_saved", **report, time=now.isoformat()) == 204
    last_event = hass.states.get("event.bedside_update").state
    for change in ({"partial": True}, {"time": earlier}):
        assert (
            await send(hass, first, "night_saved", **(report | change), score=88) == 204
        )
        assert hass.states.get("sensor.bedside_score").state == "unknown"
        assert hass.states.get("event.bedside_update").state == last_event
    assert hass.states.get("sensor.other_usage").state == "unknown"
    assert await send(hass, second, "session_started", time=now.isoformat()) == 204
    assert await send(hass, second, "session_ended", time=earlier) == 204
    assert hass.states.get("binary_sensor.other_therapy").state == "on"
    assert hass.states.get("binary_sensor.bedside_therapy").state == "unknown"


@pytest.mark.asyncio
async def test_live_readings_are_transient(hass, tmp_path):
    entry = await add_phone(hass)
    assert await send(hass, entry, "session_started") == 204
    last_event = hass.states.get("event.bedside_update").state
    path = tmp_path / ".storage" / f"opensnooze.{entry.entry_id}"
    stored = path.read_bytes()
    assert (
        await send(
            hass,
            entry,
            "live",
            pressure_cm_h2o=8.5,
            live_leak_l_min=4,
            respiratory_rate=13,
            tidal_volume_ml=500,
            minute_ventilation_l_min=6.5,
        )
        == 204
    )
    readings = {
        "mask_pressure": "8.5",
        "current_leak": "4",
        "respiratory_rate": "13",
        "tidal_volume": "500",
        "minute_ventilation": "6.5",
    }
    for key, value in readings.items():
        assert hass.states.get(f"sensor.bedside_{key}").state == value
    assert path.read_bytes() == stored
    assert hass.states.get("event.bedside_update").state == last_event
    assert await send(hass, entry, "session_ended") == 204
    for key in readings:
        assert hass.states.get(f"sensor.bedside_{key}").state == "unknown"


@pytest.mark.asyncio
async def test_readme_connection_check(hass):
    """Run the documented automation against a real Update event."""
    entry = await add_phone(hass, "OpenSnooze")
    readme = (Path(__file__).parents[1] / "README.md").read_text()
    example = yaml.safe_load(readme.split("```yaml\n", 1)[1].split("```", 1)[0])
    assert await async_setup_component(hass, "automation", {"automation": [example]})
    await hass.async_start()
    await hass.async_block_till_done()

    received = []
    unsubscribe = persistent_notification.async_register_callback(
        hass, lambda _, notifications: received.extend(notifications)
    )
    try:
        assert await send(hass, entry, "connection", connected=True) == 204
        assert "opensnooze_check" not in received
        url = f"http://127.0.0.1:{hass.http.server_port}" + webhook.async_generate_path(
            entry.data["webhook_id"]
        )
        payload = {
            "version": 1,
            "event_type": "test",
            "time": datetime.now(UTC).isoformat(),
            "simulated": True,
            "event_id": str(uuid4()),
        }
        async with (
            ClientSession() as client,
            client.post(url, json=payload) as response,
        ):
            assert response.status == 204
        await hass.async_block_till_done()
        assert "opensnooze_check" in received
    finally:
        unsubscribe()


def devices(hass, entry):
    return {
        d.name: d
        for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    }


def machine(model="airsense_11"):
    return {"machine_id": str(uuid4()), "machine_type": model}


@pytest.mark.asyncio
async def test_same_night_and_retries_are_independent(hass):
    """A report cannot suppress a different machine's same-day or older report."""
    entry = await add_phone(hass)
    phone_id = devices(hass, entry)["Bedside"].id
    original = er.async_get(hass).async_get("sensor.bedside_usage")
    first, second, third = machine(), machine("airmini"), machine("transcend_micro")
    report = {"date": "2026-03-02", "partial": False, "event_id": str(uuid4())}
    state = hass.states.get
    assert (
        await send(hass, entry, "night_saved", **first, **report, usage_minutes=330)
        == 204
    )
    assert (
        state("event.bedside_airsense_11_update").attributes["event_type"]
        == "night_saved"
    )
    assert state("sensor.bedside_usage").state == "330"
    first_event = state("event.bedside_airsense_11_update").state
    assert (
        await send(hass, entry, "night_saved", **second, **report, usage_minutes=42)
        == 204
    )
    assert state("sensor.bedside_usage").state == "42"
    assert (
        await send(
            hass,
            entry,
            "night_saved",
            **third,
            date="2026-03-01",
            partial=True,
            usage_minutes=60,
        )
        == 204
    )
    assert state("sensor.bedside_transcend_micro_usage").state == "60"
    assert state("sensor.bedside_usage").state == "42"
    assert state("sensor.bedside_airsense_11_usage").state == "330"
    assert state("sensor.bedside_airmini_usage").state == "42"
    assert (
        await send(
            hass,
            entry,
            "night_saved",
            **first,
            date=report["date"],
            partial=True,
            usage_minutes=1,
        )
        == 204
    )
    assert state("event.bedside_airsense_11_update").state == first_event
    registered = devices(hass, entry)
    assert set(registered) == {
        "Bedside",
        "Bedside AirSense 11",
        "Bedside AirMini",
        "Bedside Transcend Micro",
    }
    assert registered["Bedside"].id == phone_id
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    for name, device in registered.items():
        if name != "Bedside":
            assert device.via_device_id == phone_id
        assert sum(e.device_id == device.id for e in entities) == (
            18 if name == "Bedside" else 17
        )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert {n: d.id for n, d in devices(hass, entry).items()} == {
        n: d.id for n, d in registered.items()
    }
    assert er.async_get(hass).async_get("sensor.bedside_usage").id == original.id
    assert (
        await send(hass, entry, "night_saved", **first, **report, usage_minutes=999)
        == 204
    )
    assert state("sensor.bedside_airsense_11_usage").state == "330"
    assert state("sensor.bedside_airmini_usage").state == "42"
    assert state("sensor.bedside_usage").state == "42"


@pytest.mark.asyncio
async def test_same_model_first_live_and_disconnect(hass, tmp_path):
    entry = await add_phone(hass)
    first, second = machine(), machine()
    state = hass.states.get
    assert await send(hass, entry, "live", **first, pressure_cm_h2o=9.5) == 204
    path = tmp_path / ".storage" / f"opensnooze.{entry.entry_id}"
    stored = path.read_bytes()
    assert b"pressure_cm_h2o" not in stored
    assert await send(hass, entry, "live", **first, pressure_cm_h2o=10) == 204
    assert path.read_bytes() == stored
    assert state("sensor.bedside_airsense_11_mask_pressure").state == "10"
    assert await send(hass, entry, "session_started", **second) == 204
    assert (
        state("event.bedside_airsense_11_2_update").attributes["event_type"]
        == "session_started"
    )
    assert await send(hass, entry, "live", **second, pressure_cm_h2o=8) == 204
    first["machine_id"] = first["machine_id"].upper().replace("-", "")
    assert await send(hass, entry, "connection", **first, connected=False) == 204
    assert state("sensor.bedside_airsense_11_mask_pressure").state == "unknown"
    assert state("sensor.bedside_airsense_11_2_mask_pressure").state == "8"
    assert state("binary_sensor.bedside_airsense_11_connected").state == "off"
    assert state("binary_sensor.bedside_airsense_11_2_connected").state == "unknown"
    assert state("binary_sensor.bedside_airsense_11_therapy").state == "unknown"
    assert state("binary_sensor.bedside_airsense_11_2_therapy").state == "on"
    assert len(devices(hass, entry)) == 3
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state("sensor.bedside_airsense_11_2_mask_pressure").state == "unknown"
    assert state("binary_sensor.bedside_airsense_11_2_therapy").state == "on"
    assert await send(hass, entry, "session_ended") == 204
    assert state("binary_sensor.bedside_therapy").state == "off"
    assert state("binary_sensor.bedside_airsense_11_2_therapy").state == "on"


@pytest.mark.asyncio
async def test_machine_validation_and_privacy(hass, monkeypatch, tmp_path):
    entry = await add_phone(hass)
    tag = machine("hms_cpap")
    for bad in (
        {"machine_type": "airmini"},
        {"machine_id": str(uuid4())},
        {**tag, "machine_type": "private model"},
        {**tag, "machine_id": "raw serial"},
        {**tag, "machine_id": 123},
        {**tag, "simulated": "false"},
    ):
        assert await send(hass, entry, "session_started", **bad) == 400
    assert await send(hass, entry, "test", **tag) == 204
    assert await send(hass, entry, "session_started", simulated=True, **tag) == 204
    assert len(devices(hass, entry)) == 1
    assert (
        await send(hass, entry, "session_started", **tag, machine_name="private label")
        == 204
    )
    assert "Bedside HMS-CPAP" in devices(hass, entry)
    assert (
        "private label"
        not in (tmp_path / ".storage" / f"opensnooze.{entry.entry_id}").read_text()
    )
    assert (
        await send(hass, entry, "session_ended", **{**tag, "machine_type": "other"})
        == 409
    )
    monkeypatch.setattr("custom_components.opensnooze.MAX_MACHINES", 1)
    assert await send(hass, entry, "session_ended", **machine("other")) == 409
    assert hass.states.get("binary_sensor.bedside_therapy").state == "on"
    assert await send(hass, entry, "session_ended", **tag) == 204
    assert hass.states.get("binary_sensor.bedside_hms_cpap_therapy").state == "off"
    assert len(devices(hass, entry)) == 2


@pytest.mark.asyncio
async def test_machine_removal_and_rediscovery(hass):
    from custom_components.opensnooze import async_remove_config_entry_device

    entry = await add_phone(hass)
    first, second = machine("airmini"), machine("airmini")
    assert await send(hass, entry, "session_started", **first) == 204
    assert await send(hass, entry, "session_ended", **second) == 204
    registered = devices(hass, entry)
    assert not await async_remove_config_entry_device(
        hass, entry, registered["Bedside"]
    )
    removed = registered["Bedside AirMini"]
    assert await async_remove_config_entry_device(hass, entry, removed)
    dr.async_get(hass).async_remove_device(removed.id)
    await hass.async_block_till_done()
    assert not hass.states.get("binary_sensor.bedside_airmini_therapy")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert set(devices(hass, entry)) == {"Bedside", "Bedside AirMini 2"}
    assert await send(hass, entry, "connection", **first, connected=True) == 204
    assert hass.states.get("binary_sensor.bedside_airmini_therapy").state == "unknown"
    assert hass.states.get("binary_sensor.bedside_airmini_connected").state == "on"
    assert hass.states.get("binary_sensor.bedside_airmini_2_therapy").state == "off"


@pytest.mark.asyncio
async def test_upgrade_preserves_phone_and_accepts_an_older_machine_night(hass):
    """Load the flat store used before machine support and post real HTTP JSON."""
    entry = await add_phone(hass)
    phone = devices(hass, entry)["Bedside"]
    hook = entry.data["webhook_id"]
    old = er.async_get(hass).async_get("sensor.bedside_usage")
    store = entry.runtime_data.store
    assert await hass.config_entries.async_unload(entry.entry_id)
    timestamp = datetime.now(UTC).isoformat()
    await store.async_save(
        {
            "night": {"date": "2026-03-05", "partial": False, "usage_minutes": 126},
            "night_at": timestamp,
            "last_update": timestamp,
            "connected": True,
            "connected_at": timestamp,
            "ids": [str(uuid4())],
        }
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_start()
    await hass.async_block_till_done()
    assert entry.data["webhook_id"] == hook
    assert devices(hass, entry)["Bedside"].id == phone.id
    assert er.async_get(hass).async_get("sensor.bedside_usage").id == old.id
    assert hass.states.get("binary_sensor.bedside_connected").state == "on"
    url = f"http://127.0.0.1:{hass.http.server_port}" + webhook.async_generate_path(
        hook
    )
    payload = {
        "version": 1,
        "event_type": "night_saved",
        "time": timestamp,
        "event_id": str(uuid4()),
        "date": "2026-03-01",
        "partial": False,
        "usage_minutes": 88,
        **machine("airmini"),
    }
    async with ClientSession() as client, client.post(url, json=payload) as response:
        assert response.status == 204
    await hass.async_block_till_done()
    assert hass.states.get("sensor.bedside_usage").state == "126"
    assert hass.states.get("sensor.bedside_airmini_usage").state == "88"
    assert (
        hass.states.get("event.bedside_airmini_update").attributes["event_type"]
        == "night_saved"
    )


@pytest.mark.asyncio
async def test_failed_save_can_be_retried_without_ghost_devices(hass, monkeypatch):
    entry = await add_phone(hass)
    tag = {**machine("other"), "event_id": str(uuid4())}

    async def fail(_):
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(entry.runtime_data.store, "async_save", fail)
        assert await send(hass, entry, "session_started", **tag) == 503
    assert len(devices(hass, entry)) == 1
    assert hass.states.get("binary_sensor.bedside_therapy").state == "unknown"
    assert await send(hass, entry, "session_started", **tag) == 204
    assert hass.states.get("binary_sensor.bedside_cpap_therapy").state == "on"


@pytest.mark.asyncio
async def test_discovery_requires_check_and_confirmation(hass):
    entry = await add_phone(hass)
    flow = hass.config_entries.options
    phone = "100.101.102.103"
    tablet = "fd7a:115c:a1e0::4"
    for remote in [phone, tablet]:
        assert await send(hass, entry, "test", remote=remote, simulated=True) == 200
        form = await options_form(hass, entry, "tailscale", "discover")
        assert await send(hass, entry, "session_started", remote=remote) == 200
        assert await send(hass, entry, "test", remote=remote) == 200
        assert await send(hass, entry, "test", remote="8.8.8.8", simulated=True) == 200
        check = await post(hass, entry, "test", remote=remote, simulated=True)
        assert check.status == 202
        code = check.headers["X-OpenSnooze-Pairing-Code"]
        assert len(code) == 6 and code.isdecimal()
        assert (
            await send(hass, entry, "test", remote="100.99.88.77", simulated=True)
            == 200
        )
        wrong = await flow.async_configure(form["flow_id"], {"code": "wrong"})
        assert wrong["errors"] == {"code": "wrong_code"}
        assert await send(hass, entry, "session_started", remote=remote) == 200
        assert hass.states.get("binary_sensor.bedside_therapy").state == "unknown"
        assert hass.states.get("event.bedside_update").state == "unknown"
        saved = await flow.async_configure(
            form["flow_id"], {"code": code, "name": "Test"}
        )
        assert saved["type"] == "create_entry"
        await hass.async_block_till_done()
    assert set(entry.options["tailscale_devices"]) == {phone, tablet}
    assert await hass.config_entries.async_reload(entry.entry_id)
    for remote in [phone, tablet, "::ffff:100.101.102.103"]:
        assert await send(hass, entry, "test", remote=remote) == 204
    assert await send(hass, entry, "test", remote="fd7a:115c:a1e0::5") == 200
    form = await options_form(hass, entry, "tailscale", "manage")
    await flow.async_configure(form["flow_id"], {"remove": [phone]})
    await hass.async_block_till_done()
    assert await send(hass, entry, "test", remote=phone) == 200
    assert await send(hass, entry, "test", remote=tablet) == 204


@pytest.mark.asyncio
async def test_discovery_cancel_timeout_and_isolation(hass, monkeypatch):
    entry = await add_phone(hass)
    other = await add_phone(hass, "Other")
    flow = hass.config_entries.options
    remote = "100.96.0.45"
    form = await options_form(hass, entry, "tailscale", "discover")
    assert await send(hass, other, "test", remote=remote, simulated=True) == 200
    flow.async_abort(form["flow_id"])
    assert entry.runtime_data.window is None
    assert await send(hass, entry, "test", remote=remote, simulated=True) == 200
    monkeypatch.setattr("custom_components.opensnooze.access.PAIRING_SECONDS", 0)
    form = await options_form(hass, entry, "tailscale", "discover")
    await asyncio.sleep(0.01)
    assert entry.runtime_data.window is None
    result = await flow.async_configure(form["flow_id"], {"code": "123456"})
    assert result["reason"] == "expired"
    assert not entry.options
    assert await send(hass, entry, "test") == 204


@pytest.mark.asyncio
async def test_known_tailscale_devices(hass):
    entry = await add_phone(hass)
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("tailscale", "test-id")},
        name="Travel iPad",
    )
    entity = er.async_get(hass).async_get_or_create(
        "sensor", "tailscale", "test-id_ip", device_id=device.id, translation_key="ip"
    )
    hass.states.async_set(entity.entity_id, "100.101.102.103")
    form = await options_form(hass, entry, "tailscale", "choose")
    flow = hass.config_entries.options
    hass.states.async_set(entity.entity_id, "unavailable")
    result = await flow.async_configure(form["flow_id"], {"device": "100.101.102.103"})
    assert result["reason"] == "unavailable"
    hass.states.async_set(entity.entity_id, "100.101.102.103")
    form = await options_form(hass, entry, "tailscale", "choose")
    await flow.async_configure(form["flow_id"], {"device": "100.101.102.103"})
    await hass.async_block_till_done()
    assert entry.options["tailscale_devices"] == {"100.101.102.103": "Travel iPad"}
    assert await send(hass, entry, "test", remote="100.101.102.103") == 204


@pytest.mark.asyncio
async def test_cloud_has_separate_relay_only_credential_and_revocation(
    hass, monkeypatch
):
    entry = await add_phone(hass)
    local = entry.data["webhook_id"]
    flow = hass.config_entries.options
    api = Mock()
    url = "https://hooks.nabu.casa/synthetic-code"
    api.async_get_or_create_cloudhook = AsyncMock(return_value=url)
    api.async_delete_cloudhook = AsyncMock()
    monkeypatch.setattr(
        "custom_components.opensnooze.config_flow.cloud_api", lambda hass: api
    )
    monkeypatch.setattr(
        "custom_components.opensnooze.access.cloud_api", lambda hass: api
    )
    form = await options_form(hass, entry, "cloud")
    assert form["data_schema"]({}) == {"enabled": False}
    await flow.async_configure(form["flow_id"], {"enabled": True})
    await hass.async_block_till_done()
    hook = entry.options["cloud_hook"]
    assert hook != local and url not in str(entry.options)
    api.async_is_connected.return_value = False
    form = await options_form(hass, entry, "cloud_pair")
    assert form["reason"] == "cloud_unavailable"
    api.async_is_connected.return_value = True
    form = await options_form(hass, entry, "cloud_pair")
    assert form["description_placeholders"]["address"] == url
    assert form["data_schema"].schema["qr_code"].config["data"] == url
    await flow.async_configure(form["flow_id"], {})
    api.async_get_or_create_cloudhook.assert_awaited_once_with(hass, hook)
    for remote in (None, "8.8.8.8", "192.168.1.20"):
        assert (
            await send(hass, entry, "session_started", hook=hook, remote=remote) == 200
        )
    assert await send(hass, entry, "test", remote=None, request_source="cloud") == 200
    assert hass.states.get("binary_sensor.bedside_therapy").state == "unknown"
    assert (
        await send(hass, entry, "test", hook=hook, remote=None, request_source="cloud")
        == 204
    )
    assert await send(hass, entry, "test") == 204
    api.async_delete_cloudhook.side_effect = TimeoutError
    form = await options_form(hass, entry, "cloud")
    await flow.async_configure(form["flow_id"], {"enabled": False})
    await hass.async_block_till_done()
    api.async_delete_cloudhook.assert_awaited_once_with(hass, hook)
    assert (
        await send(hass, entry, "test", hook=hook, remote=None, request_source="cloud")
        == 200
    )
    assert not entry.options and entry.data["webhook_id"] == local
    assert await send(hass, entry, "test") == 204


def history_request(**fields):
    return {
        "event_id": str(uuid4()),
        "historical": True,
        "replay_live": False,
        "source": "machine",
        "sessions": [
            {"start": "2025-03-01T23:00:00-08:00", "end": "2025-03-02T02:00:00-08:00"},
            {"start": "2025-03-02T02:10:00-08:00", "end": "2025-03-02T06:30:00-08:00"},
        ],
        **fields,
    }


async def set_replay(hass, entry, enabled):
    form = await options_form(hass, entry, "replay")
    await hass.config_entries.options.async_configure(
        form["flow_id"], {"enabled": enabled}
    )
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_history_is_quiet_and_live_replay_is_one_pair(hass):
    entry = await add_phone(hass)
    state = hass.states.get
    assert await send(hass, entry, "connection", connected=True) == 204
    update = state("event.bedside_update")
    payload = history_request()
    assert await send(hass, entry, "session_history", **payload) == 204
    assert await send(hass, entry, "session_history", **history_request()) == 204
    assert state("binary_sensor.bedside_therapy").state == "unknown"
    assert state("event.bedside_update") == update
    live = history_request(replay_live=True)
    assert await send(hass, entry, "session_history", **live) == 403
    assert state("event.bedside_update") == update
    await set_replay(hass, entry, True)
    calendar = "calendar.bedside_therapy_history"
    events = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar,
            "start_date_time": "2025-03-02T07:30:00+00:00",
            "end_date_time": "2025-03-02T10:10:00+00:00",
        },
        blocking=True,
        return_response=True,
    )
    assert len(events[calendar]["events"]) == 1
    assert events[calendar]["events"][0]["start"] == "2025-03-02T07:00:00+00:00"
    assert await send(hass, entry, "session_started") == 204
    assert await send(hass, entry, "session_history", **live) == 409
    assert state("binary_sensor.bedside_therapy").state == "on"
    assert await send(hass, entry, "session_ended") == 204
    transitions = []

    def track(event):
        current = event.data["new_state"]
        if current and event.data["entity_id"] in (
            "binary_sensor.bedside_therapy",
            "event.bedside_update",
        ):
            transitions.append(
                (
                    current.attributes.get("event_type", current.state),
                    current.attributes.get("original_time"),
                )
            )

    unsubscribe = hass.bus.async_listen("state_changed", callback(track))
    assert await send(hass, entry, "session_history", **live) == 204
    assert await send(hass, entry, "session_history", **live) == 208
    unsubscribe()
    for start, stop in (("on", "off"), ("session_started", "session_ended")):
        assert [(s, t) for s, t in transitions if s in (start, stop)] == [
            (start, "2025-03-02T07:00:00+00:00"),
            (stop, "2025-03-02T14:30:00+00:00"),
        ]
    assert state("event.bedside_update").attributes["replayed"] is True
    assert state("binary_sensor.bedside_connected").state == "on"
    assert await send(hass, entry, "session_history", **history_request()) == 204
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (
        await send(hass, entry, "session_history", **history_request(replay_live=True))
        == 208
    )
    assert await send(hass, entry, "session_started") == 204
    assert "replayed" not in state("event.bedside_update").attributes
    await set_replay(hass, entry, False)
    assert await send(hass, entry, "session_history", **live) == 403


@pytest.mark.asyncio
async def test_recovery_replaced_by_machine_and_no_replay_on_failed_save(
    hass, monkeypatch
):
    entry = await add_phone(hass)
    await set_replay(hass, entry, True)
    recovery = history_request(source="delivery_log", replay_live=True)
    receiver = entry.runtime_data
    with monkeypatch.context() as patch:
        patch.setattr(receiver, "save", AsyncMock(side_effect=OSError))
        assert await send(hass, entry, "session_history", **recovery) == 503
        assert hass.states.get("binary_sensor.bedside_therapy").state == "unknown"
        assert "history" not in receiver.phone.state
    assert await send(hass, entry, "session_history", **recovery) == 204
    machine = history_request(machine_id=str(uuid4()), machine_type="airsense_11")
    machine["sessions"][0]["start"] = "2025-03-01T23:00:24-08:00"
    assert await send(hass, entry, "session_history", **machine) == 204
    history = receiver.phone.state["history"]
    assert len(history) == 2 and all(row["source"] == "machine" for row in history)
    assert (
        await send(hass, entry, "session_history", **{**machine, "replay_live": True})
        == 208
    )


@pytest.mark.asyncio
async def test_history_rejects_malformed_or_stale(hass):
    entry = await add_phone(hass)
    for bad in (
        {"simulated": True},
        {"historical": False},
        {"replay_live": 1},
        {"sessions": []},
        {"sessions": history_request()["sessions"] * 2},
        {"time": "2025-03-01T00:00:00Z"},
        {"sessions": [{"start": "2025-03-01", "end": "2025-03-02"}]},
        {
            "sessions": [
                {"start": "2025-03-01T00:00:00Z", "end": "2100-03-01T00:00:00Z"}
            ]
        },
    ):
        assert (
            await send(hass, entry, "session_history", **history_request(**bad)) == 400
        )
    assert await send(hass, entry, "session_ended", historical=True) == 400
    assert "history" not in entry.runtime_data.phone.state


@pytest.mark.asyncio
async def test_tagged_replay_concurrent_delivery_and_real_events(hass):
    entry = await add_phone(hass)
    await set_replay(hass, entry, True)
    machine = {"machine_id": str(uuid4()), "machine_type": "airsense_11"}
    payload = history_request(**machine, replay_live=True)
    results = await asyncio.gather(
        *(send(hass, entry, "session_history", **payload) for _ in range(2))
    )
    assert sorted(results) == [204, 208]
    for prefix in ("bedside", "bedside_airsense_11"):
        assert (
            hass.states.get(f"event.{prefix}_update").attributes["event_type"]
            == "session_ended"
        )
        assert hass.states.get(f"binary_sensor.{prefix}_therapy").state == "off"
    assert await send(hass, entry, "session_started", **machine) == 204
    assert hass.states.get("binary_sensor.bedside_airsense_11_therapy").state == "on"
    assert "replayed" not in hass.states.get("binary_sensor.bedside_therapy").attributes
    assert (
        await send(hass, entry, "session_history", **history_request(**machine)) == 204
    )
    assert hass.states.get("binary_sensor.bedside_therapy").state == "on"
