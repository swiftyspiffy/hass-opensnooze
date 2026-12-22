"""Nightly summaries and expiring live readings."""

from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.util import dt as dt_util

from .entity import OpenSnoozeEntity, setup_devices
from .protocol import LIVE, NIGHT


async def async_setup_entry(hass, entry, async_add_entities):
    fields = {
        **NIGHT,
        **LIVE,
        "date": ("Report date", None),
        "last_update": ("Last update", None),
    }
    setup_devices(
        entry,
        async_add_entities,
        lambda device: [Sensor(device, k, *v) for k, v in fields.items()],
    )


class Sensor(OpenSnoozeEntity, SensorEntity):
    def __init__(self, device, key, name, unit):
        super().__init__(device, key, name)
        self._attr_native_unit_of_measurement = unit
        if key == "date":
            self._attr_device_class = SensorDeviceClass.DATE
        if key == "last_update":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self):
        state = self.device.state
        if self.key == "last_update":
            return (
                dt_util.parse_datetime(state["last_update"])
                if "last_update" in state
                else None
            )
        if self.key in LIVE:
            return self.device.live.get(self.key)
        value = state.get("night", {}).get(self.key)
        return date.fromisoformat(value) if self.key == "date" and value else value
