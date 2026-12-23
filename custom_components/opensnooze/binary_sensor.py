"""A lost connection is not evidence that therapy stopped."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

from .entity import OpenSnoozeEntity, setup_devices


async def async_setup_entry(hass, entry, async_add_entities):
    setup_devices(
        entry,
        async_add_entities,
        lambda device: [
            Flag(device, "therapy", "Therapy"),
            Flag(device, "connected", "Connected"),
            Flag(device, "partial", "Partial report"),
        ],
    )


class Flag(OpenSnoozeEntity, BinarySensorEntity):
    def __init__(self, device, key, name):
        super().__init__(device, key, name)
        if key == "connected":
            self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def extra_state_attributes(self):
        return self.device.replay if self.key == "therapy" else None

    @property
    def is_on(self):
        state = self.device.state
        if self.key == "therapy" and self.device.replay:
            return self.device.replay["started"]
        if self.key == "partial":
            return state.get("night", {}).get("partial")
        return state.get(self.key)
