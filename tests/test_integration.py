"""Exercise the real config flow, webhook registry, entities, storage and unload."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from homeassistant import bootstrap, loader
from homeassistant.components import webhook
from homeassistant.core import HomeAssistant
from homeassistant.util.aiohttp import MockRequest


def pairing_address(form):
    """The visible address and the QR code must describe the same destination."""
    assert form["step_id"] == "pair"
    address = form["description_placeholders"]["address"]
    assert form["data_schema"].schema["qr_code"].config["data"] == address
    return address


@pytest.mark.asyncio
async def test_local_webhook(tmp_path):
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
        "http": {"server_host": "127.0.0.1", "server_port": 18125},
        "webhook": {},
    }
    try:
        assert await bootstrap.async_from_config_dict(config, hass)
        flow = hass.config_entries.flow
        start = await flow.async_init("opensnooze", context={"source": "user"})
        pair = await flow.async_configure(start["flow_id"], {"name": "Bedside"})
        address = pairing_address(pair)
        entry = (await flow.async_configure(pair["flow_id"], {}))["result"]
        await hass.async_block_till_done()
        assert entry.state.value == "loaded"
        hook = entry.data["webhook_id"]
        assert address == "http://homeassistant.local:8123/api/webhook/" + hook
        receiver = entry.runtime_data
        options = hass.config_entries.options
        menu = await options.async_init(entry.entry_id)
        assert menu["type"] == "menu"
        assert menu["menu_options"] == ["pair"]
        assert hook not in str(menu)
        reveal = await options.async_configure(
            menu["flow_id"], {"next_step_id": "pair"}
        )
        assert pairing_address(reveal) == address
        result = await options.async_configure(
            reveal["flow_id"], {"qr_code": "ignored"}
        )
        assert result["type"] == "create_entry"
        assert entry.options == {}
        assert entry.data == {"webhook_id": hook}
        assert entry.runtime_data is receiver
        assert hook not in str(hass.states.async_all())

        async def send(kind, remote="192.168.1.2", method="POST", **fields):
            data = {
                "version": 1,
                "event_type": kind,
                "time": datetime.now(UTC).isoformat(),
                **fields,
            }
            request = MockRequest(
                json.dumps(data).encode(),
                "test",
                method=method,
                remote=remote,
                headers={"Content-Type": "application/json"},
            )
            response = await webhook.async_handle_webhook(hass, hook, request)
            await hass.async_block_till_done()
            return response.status

        state = hass.states.get
        assert state("binary_sensor.bedside_therapy").state == "unknown"
        assert await send("session_started", remote="8.8.8.8") == 200
        assert state("binary_sensor.bedside_therapy").state == "unknown"
        assert await send("test", method="GET") == 405
        assert await send("connection", connected=True) == 204
        assert state("binary_sensor.bedside_connected").state == "on"
        assert await send("test") == 204
        assert state("event.bedside_update").attributes["event_type"] == "test"
        token = str(uuid4())
        assert await send("session_started", event_id=token) == 204
        assert state("binary_sensor.bedside_therapy").state == "on"
        first = state("event.bedside_update").state
        assert await send("session_started", event_id=token) == 204
        assert state("event.bedside_update").state == first
        assert await send("live", pressure_cm_h2o=9.2) == 204
        assert state("sensor.bedside_mask_pressure").state == "9.2"
        assert await send("connection", connected=False) == 204
        assert state("binary_sensor.bedside_therapy").state == "on"
        assert state("sensor.bedside_mask_pressure").state == "unknown"
        assert await send("session_ended") == 204
        assert (
            await send(
                "night_saved", date="2026-12-01", partial=True, usage_minutes=399, ahi=0
            )
            == 204
        )
        assert state("sensor.bedside_ahi").state == "0"
        assert (
            await send(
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
        assert await send("session_started", event_id=token) == 204
        assert state("binary_sensor.bedside_therapy").state == "off"
        assert (
            await send(
                "night_saved", date="2026-11-30", partial=False, usage_minutes=13
            )
            == 204
        )
        assert state("sensor.bedside_usage").state == "430"
        assert await send("live", respiratory_rate=False) == 400
        assert await send("connection", connected=1) == 400
        assert await send("session_ended", time="2020-01-01T00:00:00Z") == 400
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        assert await send("test") == 200
        assert not (tmp_path / ".storage" / f"opensnooze.{entry.entry_id}").exists()
    finally:
        await hass.async_stop(force=True)
