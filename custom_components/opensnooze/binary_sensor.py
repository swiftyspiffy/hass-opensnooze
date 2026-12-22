"""A lost connection is not evidence that therapy stopped."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

from .entity import OpenSnoozeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            Flag(entry, "therapy", "Therapy"),
            Flag(entry, "connected", "Connected"),
            Flag(entry, "partial", "Partial report"),
        ]
    )


class Flag(OpenSnoozeEntity, BinarySensorEntity):
    def __init__(self, entry, key, name):
        super().__init__(entry, key, name)
        if key == "connected":
            self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        state = self.receiver.state
        if self.key == "partial":
            return state.get("night", {}).get("partial")
        return state.get(self.key)
