"""Shared local-push entity behavior."""

from homeassistant.core import callback
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import async_get_current_platform


def setup_devices(entry, async_add_entities, build):
    """Set up restored devices and bind this platform for future discoveries."""
    receiver = entry.runtime_data
    platform = async_get_current_platform()

    async def add_machine(machine):
        await platform.async_add_entities(build(machine))

    receiver.platforms.append(add_machine)
    for device in (receiver.phone, *receiver.machines.values()):
        async_add_entities(build(device))


class OpenSnoozeEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, device, key, name):
        self.device = device
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{device.identifier}_{key}"
        self._attr_device_info = device.info

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.device.listeners.add(self.updated)
        self.async_on_remove(lambda: self.device.listeners.discard(self.updated))

    @callback
    def updated(self, kind):
        self.async_write_ha_state()
